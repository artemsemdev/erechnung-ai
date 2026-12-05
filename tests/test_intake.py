"""Component checks for structured intake with SQLite and a stub validator."""

import sqlite3
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter

from erechnung_ai.bank import SupplierMaster, VerifiedSupplier
from erechnung_ai.intake import StructuredIntake
from erechnung_ai.models import (
    Disposition,
    DocumentFormat,
    Finding,
    IntakeResult,
    Severity,
    ValidationResult,
    ValidationStatus,
)
from erechnung_ai.store import IntakeStore

pytestmark = pytest.mark.component

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
UBL = SAMPLES / "kosit/01.01a-INVOICE_ubl.xml"
CII = SAMPLES / "kosit/01.01a-INVOICE_uncefact.xml"
EXAMPLE_DATE = date(2026, 12, 5)
KO_SIT_DUMMY_IBAN = "DE79000000001234567890"


class RecordingValidator:
    def __init__(self, status: ValidationStatus = ValidationStatus.VALID) -> None:
        self.status = status
        self.calls: list[tuple[DocumentFormat, bytes]] = []

    def validate(self, format: DocumentFormat, payload: bytes) -> ValidationResult:
        self.calls.append((format, payload))
        return ValidationResult(
            validator="test",
            version="1",
            rules="test-fixture",
            status=self.status,
            findings=(
                (Finding(code="TEST_VALIDATOR_WARNING", severity=Severity.WARNING),)
                if self.status == ValidationStatus.VALID
                else ()
            ),
        )


def _master(revision: str, iban: str = KO_SIT_DUMMY_IBAN) -> SupplierMaster:
    return SupplierMaster(
        revision=revision,
        effective_from=date(2026, 1, 1),
        valid_through=date(2027, 1, 1),
        suppliers={"vat:DE123456789": VerifiedSupplier(accounts=(iban,))},
    )


def _findings(result: IntakeResult) -> set[str]:
    return {finding.code for finding in result.findings}


def test_cross_channel_retry_preserves_original_and_receipt(tmp_path: Path) -> None:
    db = tmp_path / "intake.sqlite3"
    validator = RecordingValidator()
    service = StructuredIntake(IntakeStore(db), validator, _master("synthetic-v1"))
    payload = UBL.read_bytes()
    first = service.ingest(payload, "drop-folder", on_date=EXAMPLE_DATE)
    retry = service.ingest(payload, "mail-inbox", on_date=EXAMPLE_DATE)

    assert first.disposition == retry.disposition == Disposition.ACCEPTED
    assert (
        retry.receipt_id == first.receipt_id == f"sha256:{sha256(payload).hexdigest()}"
    )
    assert retry.original_sha256 == first.original_sha256
    assert not first.already_received and retry.already_received
    assert "TEST_VALIDATOR_WARNING" in _findings(first)
    assert "BUSINESS_DUPLICATE_CANDIDATE" not in _findings(retry)
    assert validator.calls and all(
        call == (DocumentFormat.XRECHNUNG_UBL, payload) for call in validator.calls
    )
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute(
            "SELECT original FROM intake_documents"
        ).fetchall() == [(payload,)]
        assert connection.execute(
            "SELECT source FROM intake_sources ORDER BY source"
        ).fetchall() == [
            ("drop-folder",),
            ("mail-inbox",),
        ]


def test_new_supplier_master_is_rechecked_when_same_bytes_arrive_again(
    tmp_path: Path,
) -> None:
    db = IntakeStore(tmp_path / "intake.sqlite3")
    validator = RecordingValidator()
    payload = UBL.read_bytes()
    baseline = StructuredIntake(db, validator, _master("synthetic-v1")).ingest(
        payload, "folder", on_date=EXAMPLE_DATE
    )
    # A second checksum-valid dummy uses the same nonexistent test bank code.
    replacement_bban = "000000001234567891"
    checksum = 98 - int(replacement_bban + "131400") % 97
    replacement = _master("synthetic-v2", f"DE{checksum:02d}{replacement_bban}")
    repeated = StructuredIntake(db, validator, replacement).ingest(
        payload, "folder", on_date=EXAMPLE_DATE
    )

    assert baseline.disposition == Disposition.ACCEPTED
    assert repeated.receipt_id == baseline.receipt_id
    assert repeated.already_received
    assert repeated.disposition == Disposition.BLOCKED
    assert repeated.bank_check is not None
    assert repeated.bank_check.master_revision == "synthetic-v2"
    assert "BANK_ACCOUNT_MISMATCH" in _findings(repeated)


def test_same_business_invoice_in_other_syntax_is_a_repeat_candidate(
    tmp_path: Path,
) -> None:
    service = StructuredIntake(
        IntakeStore(tmp_path / "intake.sqlite3"),
        RecordingValidator(),
        _master("synthetic-v1"),
    )
    first = service.ingest(UBL.read_bytes(), "folder", on_date=EXAMPLE_DATE)
    represented_differently = service.ingest(
        CII.read_bytes(), "mail", on_date=EXAMPLE_DATE
    )

    assert first.disposition == Disposition.ACCEPTED
    assert represented_differently.receipt_id != first.receipt_id
    assert not represented_differently.already_received
    assert represented_differently.disposition == Disposition.NEEDS_REVIEW
    assert "BUSINESS_DUPLICATE_CANDIDATE" in _findings(represented_differently)


def test_malformed_xml_and_timeout_block_with_distinct_reasons(tmp_path: Path) -> None:
    validator = RecordingValidator(ValidationStatus.TIMEOUT)
    service = StructuredIntake(IntakeStore(tmp_path / "intake.sqlite3"), validator)
    malformed = service.ingest(
        b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2">',
        "folder",
    )
    timed_out = service.ingest(UBL.read_bytes(), "folder")

    assert malformed.disposition == timed_out.disposition == Disposition.BLOCKED
    assert malformed.validation is None
    assert "MALFORMED_XML" in _findings(malformed)
    assert timed_out.validation is not None
    assert timed_out.validation.status == ValidationStatus.TIMEOUT
    assert "VALIDATION_TIMEOUT" in _findings(timed_out)
    assert timed_out.invoice is None
    assert validator.calls == [(DocumentFormat.XRECHNUNG_UBL, UBL.read_bytes())]


def test_visual_scan_and_unsupported_profile_do_not_invoke_validators(
    tmp_path: Path,
) -> None:
    validator = RecordingValidator()
    service = StructuredIntake(IntakeStore(tmp_path / "intake.sqlite3"), validator)
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    stream = BytesIO()
    writer.write(stream)
    visual = service.ingest(stream.getvalue(), "folder")
    unsupported = service.ingest(
        UBL.read_bytes().replace(b"xrechnung_3.0", b"xrechnung_0.0"), "folder"
    )

    assert visual.format == DocumentFormat.SCAN
    assert visual.disposition == unsupported.disposition == Disposition.UNSUPPORTED
    assert "VISUAL_EXTRACTION_DEFERRED" in _findings(visual)
    assert "UNSUPPORTED_PROFILE" in _findings(unsupported)
    assert visual.invoice is None and unsupported.invoice is None
    assert validator.calls == []
