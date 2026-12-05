"""Exercise the installed intake command with local files and pinned Java tools."""

import json
import os
import sqlite3
import subprocess
import sysconfig
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from pypdf import PdfWriter

from erechnung_ai.bank import SupplierMaster, VerifiedSupplier
from erechnung_ai.models import (
    Disposition,
    DocumentFormat,
    IntakeResult,
    Severity,
    ValidationStatus,
)

pytestmark = [pytest.mark.integration, pytest.mark.e2e]

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
UBL = SAMPLES / "kosit/01.01a-INVOICE_ubl.xml"
CII = SAMPLES / "kosit/01.01a-INVOICE_uncefact.xml"
FERD = SAMPLES / "downloaded/ferd-2.5.2.pdf"
KOSIT_MASTER = SAMPLES / "m1/supplier-master.json"


def _findings(result: IntakeResult) -> set[str]:
    return {finding.code for finding in result.findings}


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
    completed = _invoke_cli(cwd, document, database, validators, *options)
    assert completed.returncode == expected_exit, completed.stdout or completed.stderr
    assert completed.stderr == ""
    return IntakeResult.model_validate_json(completed.stdout)


def _invoke_cli(
    cwd: Path, document: Path, database: str, validators: Path, *options: str
) -> subprocess.CompletedProcess[str]:
    name = "erechnung-ai.exe" if os.name == "nt" else "erechnung-ai"
    command = Path(sysconfig.get_path("scripts")) / name
    assert command.is_file(), "Install the project first with uv sync --locked."
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    return subprocess.run(
        [
            str(command),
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
        env=environment,
        check=False,
        text=True,
        capture_output=True,
        timeout=75,
    )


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


def test_cli_rechecks_bank_hold_and_retains_original_across_processes(
    tmp_path: Path, validator_artifacts: Path
) -> None:
    # Create a second checksum-valid account using the same dummy bank code.
    other_iban = "DE52000000001234567891"
    verified_master = SupplierMaster.model_validate_json(KOSIT_MASTER.read_bytes())
    mismatched_master = verified_master.model_copy(
        update={
            "revision": "synthetic-other-account",
            "suppliers": {"vat:DE123456789": VerifiedSupplier(accounts=(other_iban,))},
        }
    )
    mismatch = tmp_path / "other-account.json"
    mismatch.write_text(mismatched_master.model_dump_json(), encoding="utf-8")
    database = "persistent.sqlite3"

    held = _run_cli(
        tmp_path,
        UBL,
        database,
        validator_artifacts,
        3,
        "--supplier-master",
        str(mismatch),
        "--source",
        "mail",
    )
    checked = _run_cli(
        tmp_path,
        UBL,
        database,
        validator_artifacts,
        0,
        "--supplier-master",
        str(KOSIT_MASTER),
        "--source",
        "drop-folder",
    )

    assert (
        held.validation is not None and held.validation.status == ValidationStatus.VALID
    )
    assert held.disposition == Disposition.BLOCKED
    assert held.bank_check is not None and held.bank_check.status == "held"
    assert "BANK_ACCOUNT_MISMATCH" in _findings(held)
    assert checked.bank_check is not None and checked.bank_check.status == "verified"
    assert checked.disposition == Disposition.ACCEPTED
    assert held.receipt_id == checked.receipt_id
    assert not held.already_received and checked.already_received

    with closing(sqlite3.connect(tmp_path / database)) as connection:
        [stored] = connection.execute(
            "SELECT original, result_json FROM intake_documents"
        ).fetchall()
        assert stored[0] == UBL.read_bytes()
        assert IntakeResult.model_validate_json(stored[1]) == checked
        assert connection.execute(
            "SELECT source FROM intake_sources ORDER BY source"
        ).fetchall() == [("drop-folder",), ("mail",)]
        history = connection.execute(
            "SELECT evidence_json FROM intake_bank_events ORDER BY event_id"
        ).fetchall()

    assert len(history) == 2
    invoice_iban = verified_master.suppliers["vat:DE123456789"].accounts[0]
    assert all(
        iban not in raw for (raw,) in history for iban in (invoice_iban, other_iban)
    )
    hold_evidence, verified_evidence = (json.loads(raw) for (raw,) in history)
    assert hold_evidence["check"]["master_revision"] == mismatched_master.revision
    assert hold_evidence["reason_codes"] == ["BANK_ACCOUNT_MISMATCH"]
    assert verified_evidence["check"]["master_revision"] == verified_master.revision
    assert verified_evidence["reason_codes"] == []


def test_cli_blocks_when_the_validator_is_unavailable(tmp_path: Path) -> None:
    result = _run_cli(
        tmp_path, UBL, "unverified.sqlite3", tmp_path / "missing-tools", 3
    )

    assert result.disposition == Disposition.BLOCKED
    assert result.validation is not None
    assert result.validation.status == ValidationStatus.UNAVAILABLE
    assert "VALIDATION_UNAVAILABLE" in _findings(result)
    assert result.invoice is None


def test_cli_routes_a_scan_without_a_validator(tmp_path: Path) -> None:
    scan = tmp_path / "scan.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(scan)
    result = _run_cli(tmp_path, scan, "scan.sqlite3", tmp_path / "missing-tools", 4)

    assert result.format == DocumentFormat.SCAN
    assert result.disposition == Disposition.UNSUPPORTED
    assert "VISUAL_EXTRACTION_DEFERRED" in _findings(result)
    assert result.validation is None and result.invoice is None


def test_cli_reports_a_missing_file_on_stderr(tmp_path: Path) -> None:
    completed = _invoke_cli(
        tmp_path, tmp_path / "missing.xml", "unused.sqlite3", tmp_path / "missing-tools"
    )

    assert completed.returncode == 1
    assert completed.stdout == ""
    error = json.loads(completed.stderr)
    assert error["schema_version"] == 1
    assert error["error"]["code"] == "READ_FAILED"
    assert not (tmp_path / "unused.sqlite3").exists()
