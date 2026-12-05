from hashlib import sha256
from pathlib import Path
from typing import Never

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject

from erechnung_ai.models import DocumentFormat, ValidationResult, ValidationStatus
from erechnung_ai.pilot.admission import AdmissionGate, SecurityStage, SecurityStatus
from erechnung_ai.pilot.worker import (
    DockerProcess,
    ScanOutcome,
    ScanStatus,
    WorkerReport,
    process_file,
    process_receipt,
)

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "samples/kosit/01.01a-INVOICE_ubl.xml"


class ReferenceValidator:
    def validate(self, format: DocumentFormat, payload: bytes) -> ValidationResult:
        assert format == DocumentFormat.XRECHNUNG_UBL
        assert payload == REFERENCE.read_bytes()
        return ValidationResult(
            validator="test", version="1", rules="test", status=ValidationStatus.VALID
        )


def unavailable(*args: object) -> Never:
    raise AssertionError("This stage must not receive the file.")


@pytest.mark.parametrize(
    ("decision", "status", "reason"),
    (
        (ScanStatus.HIT, SecurityStatus.QUARANTINED, "SCREENING_HIT"),
        (ScanStatus.STALE, SecurityStatus.DEFERRED, "SCANNER_STALE"),
        (ScanStatus.UNAVAILABLE, SecurityStatus.DEFERRED, "SCANNER_UNAVAILABLE"),
    ),
)
def test_scanner_failure_never_reaches_parser(
    monkeypatch: pytest.MonkeyPatch,
    decision: ScanStatus,
    status: SecurityStatus,
    reason: str,
) -> None:
    monkeypatch.setattr("erechnung_ai.pilot.worker.classify", unavailable)
    result = process_file(
        REFERENCE,
        lambda _: ScanOutcome(decision, "test-db"),
        ReferenceValidator(),
        unavailable,
    )
    assert (result.status, result.reason) == (status, reason)
    assert result.document_format is None and not result.pages


def test_validated_structured_result_bypasses_rendering() -> None:
    result = process_file(
        REFERENCE,
        lambda _: ScanOutcome(ScanStatus.CLEAN, "test-db"),
        ReferenceValidator(),
        unavailable,
    )
    assert result.status == SecurityStatus.ADMITTED and result.invoice is not None
    assert result.invoice.invoice_id == "123456XX"
    assert result.sha256 == sha256(REFERENCE.read_bytes()).hexdigest()
    assert not result.pages


def test_active_pdf_policy_checks_before_raster(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(150, 150)
    # An empty document-action dictionary is a harmless policy sentinel.
    writer.root_object[NameObject("/AA")] = DictionaryObject()
    path = tmp_path / "input.pdf"
    writer.write(path)
    result = process_file(
        path,
        lambda _: ScanOutcome(ScanStatus.CLEAN, "test-db"),
        ReferenceValidator(),
        unavailable,
    )
    assert (
        result.status == SecurityStatus.QUARANTINED
        and result.reason == "PDF_ACTIVE_CONTENT"
    )
    assert not result.pages


def test_result_is_bound_to_the_claim_and_failed_intake_stays_held(
    tmp_path: Path,
) -> None:
    source = tmp_path / "invoice.xml"
    source.write_bytes(REFERENCE.read_bytes())
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    receipt = gate.submit(tmp_path, source.name)
    settled = process_receipt(
        gate,
        receipt.id,
        lambda _: WorkerReport(
            sha256="0" * 64,
            status=SecurityStatus.DEFERRED,
            reason="SCANNER_UNAVAILABLE",
        ),
    )
    assert settled is not None and settled.reason == "WORKER_DIGEST_MISMATCH"
    assert settled.stage == SecurityStage.PROCESSING and gate.output(receipt.id) is None
    assert process_receipt(gate, receipt.id, unavailable) is None


def test_container_profile_restricts_runtime_and_requires_local_image(
    tmp_path: Path,
) -> None:
    process = DockerProcess(tmp_path / "docker.sock", "sha256:" + "a" * 64)
    command = process.command("synthetic-job")
    for argument in (
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=10001:10001",
        "--pids-limit=64",
        "--pull=never",
    ):
        assert argument in command
    assert not any(
        part.startswith(("--mount", "--volume", "--privileged")) for part in command
    )
    with pytest.raises(ValueError):
        DockerProcess(tmp_path / "docker.sock", "untrusted-floating-tag:latest")
