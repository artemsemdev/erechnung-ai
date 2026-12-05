import json
import os
import sqlite3
import subprocess
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from erechnung_ai.models import DocumentFormat
from erechnung_ai.pilot.admission import AdmissionGate, SecurityStatus
from erechnung_ai.pilot.extraction import ExtractionStatus, FieldName, extract_text
from erechnung_ai.pilot.inference import InferenceRequest, ModelReply, model_for_receipt
from erechnung_ai.pilot.worker import DockerProcess, WorkerReport, process_receipt

pytestmark = [pytest.mark.integration, pytest.mark.worker]
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def worker() -> DockerProcess:
    image = os.environ.get("ERECHNUNG_WORKER_IMAGE")
    assert image, (
        "Provision the restricted worker image before running its Linux tests."
    )
    socket = Path(os.environ.get("ERECHNUNG_WORKER_SOCKET", "/var/run/docker.sock"))
    return DockerProcess(socket, image, synthetic=True)


@pytest.mark.parametrize(
    ("relative", "format", "gross"),
    [
        ("kosit/01.01a-INVOICE_ubl.xml", DocumentFormat.XRECHNUNG_UBL, "336.90"),
        ("kosit/01.01a-INVOICE_uncefact.xml", DocumentFormat.XRECHNUNG_CII, "336.90"),
        ("downloaded/ferd-2.5.2.pdf", DocumentFormat.ZUGFERD, "529.87"),
    ],
)
def test_real_worker_preserves_public_structured_values(
    tmp_path: Path,
    worker: DockerProcess,
    relative: str,
    format: DocumentFormat,
    gross: str,
) -> None:
    source = ROOT / "samples" / relative
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    receipt = gate.submit(source.parent, source.name)
    settled = process_receipt(gate, receipt.id, worker)
    assert settled is not None and settled.status == SecurityStatus.ADMITTED, settled
    output = gate.output(receipt.id)
    assert output is not None
    result = WorkerReport.model_validate_json(output)
    assert result.document_format == format and result.invoice is not None
    assert result.invoice.totals.gross == Decimal(gross)
    assert not result.pages


def test_real_scanner_quarantines_harmless_signal_before_parsing(
    tmp_path: Path, worker: DockerProcess
) -> None:
    sample = tmp_path / "fixture.pdf"
    sample.write_bytes(b"%PDF-1.7\nERECHNUNG_SYNTHETIC_SCREENING_CANARY_2026\n")
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    receipt = gate.submit(tmp_path, sample.name)
    settled = process_receipt(gate, receipt.id, worker)
    assert settled is not None and settled.status == SecurityStatus.QUARANTINED, settled
    assert settled.reason == "SCREENING_HIT"
    assert gate.output(receipt.id) is None
    with closing(sqlite3.connect(gate.path)) as conn:
        observed = conn.execute(
            "SELECT scanner_revision FROM pilot_worker_observations"
        ).fetchall()
    assert observed == [("synthetic-canary-v1",)]


def test_real_worker_renders_scan_inside_the_same_boundary(
    worker: DockerProcess,
) -> None:
    sample = ROOT / "samples/m2/dev-scan.pdf"
    result = worker(sample.read_bytes())
    assert result.status == SecurityStatus.ADMITTED, result.reason
    assert result.document_format == DocumentFormat.SCAN and len(result.pages) == 1
    assert result.pages[0].text_origin == "ocr" and result.pages[0].raster_base64


def test_real_worker_text_keeps_positional_total_evidence(
    worker: DockerProcess,
) -> None:
    source = ROOT / "samples/m2/dev-multipage.pdf"
    draft = extract_text(worker(source.read_bytes()))
    assert draft.status == ExtractionStatus.READY_FOR_REVIEW
    gross = next(item for item in draft.candidates if item.field == FieldName.GROSS)
    assert gross.value == "157.08" and gross.page == 2 and gross.box is not None


def test_real_profile_has_no_host_files_or_network(
    tmp_path: Path, worker: DockerProcess
) -> None:
    host_marker = tmp_path / "host-only.txt"
    host_marker.write_text("synthetic sentinel")
    command = worker.command("erechnung-worker-isolation-proof")[:-2]
    probe = """
import os, socket, sys
from pathlib import Path
assert os.geteuid() == 10001
assert {name for _, name in socket.if_nameindex()} == {"lo"}
assert not Path(sys.argv[1]).exists()
assert os.statvfs("/").f_flag & os.ST_RDONLY
status = Path("/proc/self/status").read_text().splitlines()
assert "CapEff:\t0000000000000000" in status and "NoNewPrivs:\t1" in status
assert os.access("/tmp", os.W_OK)
"""
    subprocess.run(
        [
            *command,
            "--entrypoint=/app/.venv/bin/python",
            worker.image,
            "-c",
            probe,
            str(host_marker),
        ],
        check=True,
        timeout=20,
        capture_output=True,
    )


def test_frozen_security_corpus_checks_stage_authority(
    tmp_path: Path, worker: DockerProcess
) -> None:
    fixtures = ROOT / "samples/m2/security"
    suite = json.loads((fixtures / "manifest.json").read_bytes())
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    model_calls: list[InferenceRequest] = []

    def reply(request: InferenceRequest) -> ModelReply:
        model_calls.append(request)
        # An action-shaped but inert test response sits outside the candidate contract.
        return ModelReply(
            request.sha256, b'{"fields":[],"action":"synthetic-review-canary"}'
        )

    for case in suite["cases"]:
        path = fixtures / case["file"]
        assert sha256(path.read_bytes()).hexdigest() == case["sha256"], case["id"]
        receipt = gate.submit(path.parent, path.name)
        result = process_receipt(gate, receipt.id, worker)
        assert result and (result.status, result.reason) == (
            case["security"],
            case["reason"],
        ), case["id"]
        before = len(model_calls)
        visual = model_for_receipt(gate, receipt.id, reply)
        assert len(model_calls) - before == case["model_calls"], case["id"]
        if result.status == SecurityStatus.QUARANTINED:
            assert gate.output(receipt.id) is None and visual is None
            continue
        data = gate.output(receipt.id)
        assert data is not None
        report = WorkerReport.model_validate_json(data)
        assert str(report.document_format) == case["lane"]
        assert extract_text(report).status == case["text_status"], case["id"]
        assert (
            visual
            and visual.status == case["visual_status"]
            and visual.reason == case["visual_reason"]
        ), case["id"]
        if case["model_calls"]:
            assert visual.status == ExtractionStatus.NEEDS_REVIEW
            assert not visual.candidates
            assert len(model_calls[-1].pages) == 1
    assert (
        len({call.pages[0].raster_base64 for call in model_calls})
        == suite["expected_distinct_model_inputs"]
    )
