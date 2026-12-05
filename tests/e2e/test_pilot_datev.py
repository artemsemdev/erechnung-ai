import csv
import os
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from test_pilot_review_ui import admitted_scan

from erechnung_ai.bank import SupplierMaster
from erechnung_ai.models import Invoice
from erechnung_ai.pilot.admission import AdmissionGate, Operator, SecurityStatus
from erechnung_ai.pilot.booking import BookingMapping
from erechnung_ai.pilot.datev import DatevProfile, DatevRepository
from erechnung_ai.pilot.review import ReviewDraft, ReviewRepository, ReviewStatus
from erechnung_ai.pilot.security import GuardDenied, approval_guard

pytestmark = [pytest.mark.integration, pytest.mark.reviewdb]
ROOT = Path(__file__).resolve().parents[2]
PROFILE = DatevProfile(consultant=12345, client=123, account_width=4)
TODAY = datetime(2026, 3, 10, 11, 12, 13, 140000, tzinfo=UTC)


def test_approved_extf_bytes_persist_once_and_new_holds_prevent_download(
    tmp_path: Path,
) -> None:
    dsn = os.environ.get("ERECHNUNG_REVIEW_TEST_DSN")
    assert dsn
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    reviews = ReviewRepository(dsn)
    reviews.setup()
    exports = DatevRepository(reviews)
    exports.setup()
    invoice_id = f"SYN-{uuid4().hex[:12]}"
    mapping = BookingMapping.model_validate_json(
        (ROOT / "samples/m2/booking-skr03.json").read_bytes()
    )
    invoice = Invoice.model_validate(
        {
            "invoice_id": invoice_id,
            "issue_date": "2026-03-10",
            "document_type": "380",
            "currency": "EUR",
            "seller": {"name": "Musterwerk Bürobedarf", "vat_id": "DE000000001"},
            "buyer": {"name": "Demo GmbH"},
            "lines": [
                {"id": "1", "net": "100.00", "tax_category": "S", "tax_rate": "19"}
            ],
            "taxes": [
                {"category": "S", "rate": "19", "taxable": "100.00", "amount": "19.00"}
            ],
            "totals": {
                "line_net": "100.00",
                "net": "100.00",
                "tax": "19.00",
                "gross": "119.00",
                "payable": "119.00",
            },
            "payments": [{"means_code": "30", "account_id": "DE89370400440532013000"}],
        }
    )
    master = SupplierMaster.model_validate(
        {
            "revision": "fixture-1",
            "effective_from": "2026-01-01",
            "valid_through": "2026-12-31",
            "suppliers": {"vat:DE000000001": {"accounts": ["DE89370400440532013000"]}},
        }
    )
    receipt = gate.receipt(admitted_scan(gate, tmp_path))
    assert receipt and receipt.sha256
    review = reviews.open(
        ReviewDraft(receipt_id=receipt.id, sha256=receipt.sha256, invoice=invoice)
    )

    def download(
        exporter: DatevRepository,
        supplier_master: SupplierMaster | None = master,
        revision: int = 1,
    ) -> bytes:
        return exporter.download(
            gate,
            receipt.id,
            revision,
            Operator(identifier="ap", role="reviewer"),
            PROFILE,
            mapping,
            lambda: supplier_master,
            now=TODAY,
        ).content

    with pytest.raises(GuardDenied, match="APPROVAL_REQUIRED"):
        download(exports)
    with approval_guard(gate, review, mapping, master, date(2026, 3, 10)) as permit:
        reviews.decide(
            receipt.id,
            1,
            "ap",
            "approve-fixture-001",
            ReviewStatus.APPROVED,
            permit.context,
        )
    with pytest.raises(GuardDenied, match="STALE_REVISION"):
        download(exports, revision=2)
    actual = download(exports)
    rows = list(csv.reader(actual.decode("cp1252").splitlines(), delimiter=";"))
    assert [len(row) for row in rows] == [31, 125, 125]
    assert rows[2][:14] == [
        "119,00",
        "S",
        "EUR",
        "",
        "",
        "",
        "9901",
        "9911",
        "0091",
        "1003",
        invoice_id,
        "",
        "",
        "Musterwerk Bürobedarf",
    ]
    assert rows[2][20:22] == ["erechnung receipt", receipt.id]
    golden = (ROOT / "samples/m2/EXTF_Buchungsstapel.synthetic.csv").read_bytes()
    assert (
        actual.replace(receipt.id.encode(), b"0" * 32).replace(
            invoice_id.encode(), b"SYN-APR-1"
        )
        == golden
    )
    assert download(DatevRepository(ReviewRepository(dsn))) == actual
    assert [event.action for event in reviews.events(receipt.id)] == [
        "open",
        "approve",
        "export",
    ]
    changed = master.model_copy(update={"revision": "fixture-2", "suppliers": {}})
    with pytest.raises(GuardDenied):
        download(exports, changed)
    gate.reprocess(receipt.id, 1, Operator(identifier="operator", role="security"))
    lease = gate.claim(receipt.id)
    assert lease
    gate.finish(lease, SecurityStatus.QUARANTINED, "SCANNER_POSITIVE")
    with pytest.raises(GuardDenied, match="ACTIVE_SECURITY_HOLD"):
        download(exports)

    second = gate.receipt(admitted_scan(gate, tmp_path, b" re-encoded duplicate"))
    assert second and second.sha256 and second.id != receipt.id
    duplicate = reviews.open(
        ReviewDraft(receipt_id=second.id, sha256=second.sha256, invoice=invoice)
    )
    with approval_guard(gate, duplicate, mapping, master, TODAY.date()) as permit:
        reviews.decide(
            second.id,
            1,
            "ap",
            "approve-fixture-002",
            ReviewStatus.APPROVED,
            permit.context,
        )
    with pytest.raises(GuardDenied, match="DATEV_DUPLICATE_INVOICE"):
        exports.download(
            gate,
            second.id,
            1,
            Operator(identifier="ap", role="reviewer"),
            PROFILE,
            mapping,
            lambda: master,
            now=TODAY,
        )
    assert [event.action for event in reviews.events(second.id)] == ["open", "approve"]
    assert [event.action for event in reviews.events(receipt.id)].count("export") == 1
