import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from erechnung_ai.bank import SupplierMaster, VerifiedSupplier, bank_check
from erechnung_ai.models import (
    Disposition,
    DocumentFormat,
    IntakeResult,
    Invoice,
    Party,
    Payment,
)
from erechnung_ai.store import IntakeStore

VERIFIED = "DE79000000001234567890"
ALTERNATE = "DE52000000001234567891"
NOW = date(2026, 12, 5)


def supplier_master(
    account: str = VERIFIED,
    *,
    revision: str = "r1",
    valid_through: date = NOW,
) -> SupplierMaster:
    return SupplierMaster(
        revision=revision,
        effective_from=date(2026, 1, 1),
        valid_through=valid_through,
        suppliers={"vat:DE123456789": VerifiedSupplier(accounts=(account,))},
    )


def transfer(
    account: str | None = VERIFIED,
    *,
    supplier: str = "DE123456789",
) -> Invoice:
    return Invoice(
        seller=Party(vat_id=supplier),
        payments=(Payment(means_code="58", account_id=account),),
    )


@pytest.mark.parametrize(
    ("invoice", "master", "reason"),
    [
        (transfer(ALTERNATE), supplier_master(), "BANK_ACCOUNT_MISMATCH"),
        (transfer("DE78000000001234567890"), supplier_master(), "BANK_ACCOUNT_INVALID"),
        (transfer(supplier="DE987654321"), supplier_master(), "BANK_SUPPLIER_UNKNOWN"),
        (transfer(supplier="UNKNOWN"), supplier_master(), "BANK_SUPPLIER_UNVERIFIABLE"),
        (
            transfer(),
            supplier_master(valid_through=date(2026, 6, 1)),
            "BANK_MASTER_STALE",
        ),
        (transfer(), None, "BANK_MASTER_UNAVAILABLE"),
        (transfer(None), supplier_master(), "BANK_ACCOUNT_MISSING"),
    ],
)
def test_bank_holds_are_explicit(
    invoice: Invoice, master: SupplierMaster | None, reason: str
) -> None:
    check, findings = bank_check(invoice, master, NOW)
    assert check.status == "held"
    assert [finding.code for finding in findings] == [reason]
    assert all(finding.severity == "error" for finding in findings)


def test_matching_transfer_and_cash_have_distinct_outcomes() -> None:
    verified, findings = bank_check(transfer(), supplier_master(), NOW)
    assert verified.status == "verified"
    assert verified.master_revision == "r1"
    assert not findings

    cash, findings = bank_check(
        Invoice(payments=(Payment(means_code="10"),)), None, NOW
    )
    assert cash.status == "not_required"
    assert not findings


def test_only_independently_configured_payee_is_allowed() -> None:
    payee = Party(vat_id="DE987654321")
    factored = transfer(ALTERNATE).model_copy(update={"payee": payee})
    blocked, reasons = bank_check(factored, supplier_master(), NOW)
    assert blocked.status == "held"
    assert [finding.code for finding in reasons] == ["BANK_PAYEE_UNVERIFIED"]
    approved = supplier_master().model_copy(
        update={
            "suppliers": {
                "vat:DE123456789": VerifiedSupplier(
                    accounts=(VERIFIED,), payees={"vat:DE987654321": (ALTERNATE,)}
                )
            }
        }
    )
    verified, reasons = bank_check(factored, approved, NOW)
    assert verified.status == "verified"
    assert not reasons


@pytest.mark.component
def test_updated_master_rechecks_same_receipt_and_keeps_masked_history(
    tmp_path: Path,
) -> None:
    path = tmp_path / "intake.sqlite3"
    store = IntakeStore(path)

    def ingest(master: SupplierMaster) -> IntakeResult:
        bank, findings = bank_check(transfer(ALTERNATE), master, NOW)

        def build(digest: str, seen: bool, duplicate: bool) -> IntakeResult:
            assert not duplicate
            return IntakeResult(
                receipt_id=f"sha256:{digest}",
                original_sha256=digest,
                already_received=seen,
                format=DocumentFormat.XRECHNUNG_UBL,
                disposition=Disposition.BLOCKED if findings else Disposition.ACCEPTED,
                bank_check=bank,
                findings=findings,
            )

        return store.record(b"same synthetic content", "drop-folder", None, build)

    first = ingest(supplier_master())
    replayed = ingest(supplier_master())
    rechecked = ingest(supplier_master(ALTERNATE, revision="r2"))
    assert first.receipt_id == replayed.receipt_id == rechecked.receipt_id
    assert replayed.already_received and rechecked.already_received
    assert first.disposition == replayed.disposition == Disposition.BLOCKED
    assert rechecked.disposition == Disposition.ACCEPTED

    with sqlite3.connect(path) as connection:
        history = connection.execute(
            "SELECT evidence_json FROM intake_bank_events ORDER BY event_id"
        ).fetchall()
    assert len(history) == 2
    assert all(ALTERNATE not in evidence for (evidence,) in history)
    assert [
        json.loads(evidence)["check"]["master_revision"] for (evidence,) in history
    ] == ["r1", "r2"]
