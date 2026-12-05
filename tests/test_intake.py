"""Acceptance checks for structured intake via the service and CLI."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import date
from decimal import Decimal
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

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
UBL = SAMPLES / "kosit/01.01a-INVOICE_ubl.xml"
CII = SAMPLES / "kosit/01.01a-INVOICE_uncefact.xml"
FERD = SAMPLES / "downloaded/ferd-2.5.2.pdf"
KOSIT_MASTER = SAMPLES / "m1/supplier-master.json"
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


@pytest.fixture
def validator_artifacts() -> Path:
    artifacts = Path(
        os.environ.get("ERECHNUNG_VALIDATORS", str(ROOT / ".local/validators"))
    ).resolve()
    for artifact in (
        "validator-1.6.3-standalone.jar",
        "kosit/scenarios.xml",
        "Mustang-CLI-2.26.0.jar",
    ):
        assert (artifacts / artifact).is_file(), (
            f"Missing pinned artifact {artifact}; run make fetch-validators "
            "or set ERECHNUNG_VALIDATORS to a provisioned directory."
        )
    return artifacts


def _run_cli(
    cwd: Path,
    document: Path,
    database: str,
    validators: Path,
    expected_exit: int,
    *options: str,
) -> IntakeResult:
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "erechnung_ai",
            "ingest",
            str(document),
            "--store",
            database,
            "--validators",
            str(validators),
            "--validator-timeout",
            "60",
            *options,
        ],
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        check=False,
        text=True,
        capture_output=True,
        timeout=75,
    )
    assert completed.returncode == expected_exit, completed.stdout or completed.stderr
    return IntakeResult.model_validate_json(completed.stdout)


@pytest.mark.integration
def test_cli_accepts_kosit_reference_pair_with_real_validator(
    tmp_path: Path, validator_artifacts: Path
) -> None:
    ubl = _run_cli(
        tmp_path,
        UBL,
        "ubl.sqlite3",
        validator_artifacts,
        0,
        "--supplier-master",
        str(KOSIT_MASTER),
    )
    cii = _run_cli(
        tmp_path,
        CII,
        "cii.sqlite3",
        validator_artifacts,
        0,
        "--supplier-master",
        str(KOSIT_MASTER),
    )

    assert ubl.format == DocumentFormat.XRECHNUNG_UBL
    assert cii.format == DocumentFormat.XRECHNUNG_CII
    for result, source in ((ubl, UBL), (cii, CII)):
        assert result.original_sha256 == sha256(source.read_bytes()).hexdigest()
        assert result.profile is not None and "xrechnung_3.0" in result.profile
        assert result.disposition == Disposition.ACCEPTED
        assert result.validation is not None
        assert result.validation.status == ValidationStatus.VALID
        assert (result.validation.validator, result.validation.version) == (
            "KoSIT",
            "1.6.3",
        )
        assert "2026-08-31" in result.validation.rules
        assert any(
            finding.code == "BR-DE-TMP-32" and finding.severity == Severity.WARNING
            for finding in result.findings
        )
        assert result.bank_check is not None and result.bank_check.status == "verified"

    assert ubl.invoice and cii.invoice
    assert ubl.invoice.model_dump(exclude={"evidence"}) == cii.invoice.model_dump(
        exclude={"evidence"}
    )
    assert ubl.invoice.totals.tax == Decimal("22.04")


@pytest.mark.integration
def test_cli_reads_ferd_embedded_invoice_and_reports_review(
    tmp_path: Path, validator_artifacts: Path
) -> None:
    assert FERD.is_file(), (
        "Run make fetch-samples to provision the pinned FeRD reference."
    )
    result = _run_cli(tmp_path, FERD, "hybrid.sqlite3", validator_artifacts, 2)

    assert result.format == DocumentFormat.ZUGFERD
    assert result.profile == "urn:cen.eu:en16931:2017"
    assert result.disposition == Disposition.NEEDS_REVIEW
    assert result.original_sha256 == sha256(FERD.read_bytes()).hexdigest()
    assert result.validation is not None
    assert result.validation.status == ValidationStatus.VALID
    assert (result.validation.validator, result.validation.version) == (
        "Mustang",
        "2.26.0",
    )
    assert result.validation.container_valid is True
    assert result.validation.xml_valid is True
    assert {"PAYMENT_METHOD_REVIEW", "HYBRID_RENDER_UNCHECKED"} <= _findings(result)
    assert result.invoice is not None
    assert result.invoice.invoice_id == "471102"
    assert result.invoice.totals.gross == Decimal("529.87")
    assert {tax.rate for tax in result.invoice.taxes} == {Decimal(7), Decimal(19)}


@pytest.mark.integration
def test_cli_blocks_well_formed_invoice_rejected_by_real_kosit(
    tmp_path: Path, validator_artifacts: Path
) -> None:
    invalid = tmp_path / "missing-invoice-id.xml"
    invalid.write_bytes(UBL.read_bytes().replace(b"<cbc:ID>123456XX</cbc:ID>", b"", 1))
    result = _run_cli(tmp_path, invalid, "invalid.sqlite3", validator_artifacts, 3)

    assert result.format == DocumentFormat.XRECHNUNG_UBL
    assert result.disposition == Disposition.BLOCKED
    assert result.validation is not None
    assert result.validation.status == ValidationStatus.INVALID
    assert "VALIDATION_INVALID" in _findings(result)
    assert result.invoice is None
