import base64
import os
import re
from io import BytesIO
from pathlib import Path
from secrets import token_bytes

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from erechnung_ai.models import DocumentFormat
from erechnung_ai.pilot.admission import AdmissionGate, Operator, SecurityStatus
from erechnung_ai.pilot.booking import BookingMapping
from erechnung_ai.pilot.datev import DatevProfile
from erechnung_ai.pilot.inference import InferenceRequest, ModelReply, model_for_receipt
from erechnung_ai.pilot.review import ReviewRepository, ReviewStatus, ReviewWorkflow
from erechnung_ai.pilot.review_ui import ReviewConfig, ReviewUser, create_app
from erechnung_ai.pilot.worker import VisualPage, WorkerReport

pytestmark = [pytest.mark.integration, pytest.mark.reviewdb]
ROOT = Path(__file__).resolve().parents[2]
AP = ("reviewer", "local-fixture-password")
SECURITY = ("operator", "local-operator-password")


def csrf(html: str, action: str) -> str:
    form = re.search(
        rf'<form[^>]*action="{re.escape(action)}"[^>]*>(.*?)</form>', html, re.DOTALL
    )
    assert form is not None, action
    found = re.search(r'name="csrf" value="([A-Za-z0-9._-]+)"', form[1])
    assert found is not None
    return found[1]


def admitted_scan(gate: AdmissionGate, spool: Path, marker: bytes = b"") -> str:
    (spool / "invoice.pdf").write_bytes(b"%PDF-1.7 synthetic" + marker)
    receipt = gate.submit(spool, "invoice.pdf")
    claim = gate.claim(receipt.id)
    assert claim is not None and receipt.sha256 is not None
    raster = BytesIO()
    Image.new("L", (10, 10), 255).save(raster, format="PNG")
    result = WorkerReport(
        sha256=receipt.sha256,
        status=SecurityStatus.ADMITTED,
        reason="VISUAL_READY",
        scanner_revision="fixture",
        document_format=DocumentFormat.SCAN,
        pages=(
            VisualPage(
                number=1,
                width=10,
                height=10,
                text="",
                text_origin="ocr",
                raster_base64=base64.b64encode(raster.getvalue()).decode(),
            ),
        ),
    )
    gate.finish(claim, result.status, result.reason, result.model_dump_json().encode())
    return receipt.id


def test_german_review_entry_point_applies_role_revision_and_safe_preview(
    tmp_path: Path,
) -> None:
    dsn = os.environ.get("ERECHNUNG_REVIEW_TEST_DSN")
    assert dsn
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    repository, graph = ReviewRepository(dsn), ReviewWorkflow(dsn)
    repository.setup()
    graph.setup()
    mapping = BookingMapping.model_validate_json(
        (ROOT / "samples/m2/booking-skr03.json").read_bytes()
    )
    config = ReviewConfig(
        users={
            AP[0]: ReviewUser.from_password(AP[1], "reviewer"),
            SECURITY[0]: ReviewUser.from_password(SECURITY[1], "security"),
        },
        request_key=token_bytes(32),
        mapping=mapping,
        supplier_master=lambda: None,
        datev=DatevProfile(consultant=12345, client=123, account_width=4),
    )
    case = admitted_scan(gate, tmp_path)
    client = TestClient(
        create_app(gate, repository, graph, config), base_url="http://127.0.0.1"
    )
    assert client.get("/").status_code == 401
    queue = client.get("/", auth=AP)
    assert (
        queue.status_code == 200
        and 'lang="de"' in queue.text
        and "Belegprüfung" in queue.text
    )
    start = f"/belege/{case}/start"
    assert (
        client.post(
            start, auth=AP, data={"generation": "1", "csrf": "fake"}
        ).status_code
        == 403
    )
    response = client.post(
        start,
        auth=AP,
        data={"generation": "1", "csrf": csrf(queue.text, start)},
        follow_redirects=False,
    )
    assert response.status_code == 303
    detail = client.get(f"/belege/{case}", auth=AP)
    assert "Sichere Vorschau" in detail.text and "Zum Inhalt" in detail.text
    preview = client.get(f"/belege/{case}/vorschau/1.png", auth=AP)
    assert preview.headers[
        "content-type"
    ] == "image/png" and preview.content.startswith(b"\x89PNG")
    assert "default-src 'none'" in preview.headers["content-security-policy"]
    save = f"/belege/{case}/speichern"
    fields = {
        "revision": "1",
        "csrf": csrf(detail.text, save),
        "invoice_id": f"SYN-{case[:12]}",
        "issue_date": "2026-03-10",
        "seller_name": "Musterwerk Bürobedarf",
        "seller_vat": "DE000000001",
        "buyer_name": "Synthetischer Empfänger",
        "net": "100.00",
        "tax": "19.00",
        "gross": "119.00",
        "rate": "19",
        "payment": "10",
        "iban": "",
        "single_line": "yes",
        "reason": "Werte mit Bildbeleg geprüft",
    }
    assert (
        client.post(save, data=fields, auth=AP, follow_redirects=False).status_code
        == 303
    )
    approve = f"/belege/{case}/freigeben"
    revised = client.get(f"/belege/{case}", auth=AP)
    token = csrf(revised.text, approve)
    assert (
        client.post(
            approve, auth=SECURITY, data={"revision": "2", "csrf": token}
        ).status_code
        == 403
    )
    assert (
        client.post(
            approve,
            auth=AP,
            data={"revision": "2", "csrf": token},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert repository.get(case).status == ReviewStatus.APPROVED
    assert [event.action for event in repository.events(case)] == [
        "open",
        "edit",
        "approve",
    ]
    export = f"/belege/{case}/datev"
    approved = client.get(f"/belege/{case}", auth=AP)
    assert "DATEV-Stapel herunterladen" in approved.text
    fields = {"revision": "2", "csrf": csrf(approved.text, export)}
    assert client.post(export, auth=SECURITY, data=fields).status_code == 403
    attachment = client.post(export, auth=AP, data=fields)
    assert attachment.status_code == 200 and attachment.content.startswith(
        b'"EXTF";700;21;'
    )
    assert attachment.headers["content-disposition"].startswith("attachment;")
    assert client.post(export, auth=AP, data=fields).content == attachment.content

    gate.reprocess(case, 1, Operator(identifier="operator", role="security"))
    claim = gate.claim(case)
    assert claim
    gate.finish(claim, SecurityStatus.QUARANTINED, "SCREENING_HIT")

    def forbidden_model(request: InferenceRequest) -> ModelReply:
        raise AssertionError("A quarantined receipt reached the model")

    assert model_for_receipt(gate, case, forbidden_model) is None
    held = client.get(f"/belege/{case}", auth=AP)
    assert "SCREENING_HIT" in held.text and "Sichere Vorschau" not in held.text
    assert client.get(f"/belege/{case}/vorschau/1.png", auth=AP).status_code == 409
    assert (
        client.post(
            approve,
            auth=AP,
            data={"revision": "2", "csrf": token},
        ).status_code
        == 409
    )
    assert client.post(export, auth=AP, data=fields).status_code == 409
    events = ReviewRepository(dsn).events(case)
    assert [event.action for event in events] == ["open", "edit", "approve", "export"]
