import os
import sqlite3
import subprocess
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import pytest

from erechnung_ai.models import DocumentFormat
from erechnung_ai.pilot.admission import AdmissionGate, SecurityStatus
from erechnung_ai.pilot.extraction import ExtractionStatus, FieldName, extract_text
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
