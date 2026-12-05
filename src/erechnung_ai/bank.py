"""Supplier master-data checks outside invoice extraction and approval."""

import re
from datetime import date
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .models import BankCheck, Contract, Finding, Invoice, Severity
from .policy import normalize_iban, supplier_identity, valid_iban

CREDIT_TRANSFERS = {"30", "58"}
NON_TRANSFER = {"10", "48", "54", "55"}


def _master_key(value: str) -> bool:
    return re.fullmatch(r"(?:vat:DE[0-9]{9}|tax:[0-9]{10,13})", value) is not None


def _verified_accounts(values: tuple[str, ...]) -> tuple[str, ...]:
    accounts = tuple(normalize_iban(value) for value in values)
    if not accounts or not all(valid_iban(account) for account in accounts):
        raise ValueError("Verified accounts must contain valid IBANs.")
    if len(set(accounts)) != len(accounts):
        raise ValueError("Verified accounts must be unique.")
    return accounts


class VerifiedSupplier(Contract):
    accounts: tuple[str, ...] = ()
    payees: dict[str, tuple[str, ...]] = Field(default_factory=dict)

    @field_validator("accounts")
    @classmethod
    def validate_accounts(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return _verified_accounts(values) if values else ()

    @field_validator("payees")
    @classmethod
    def validate_payees(
        cls, values: dict[str, tuple[str, ...]]
    ) -> dict[str, tuple[str, ...]]:
        for key in values:
            if not _master_key(key):
                raise ValueError(
                    "Payee keys must use a supported, canonical tax identity."
                )
        return {key: _verified_accounts(accounts) for key, accounts in values.items()}


class SupplierMaster(Contract):
    schema_version: Literal[1] = 1
    revision: str = Field(min_length=1, max_length=128)
    effective_from: date
    valid_through: date
    suppliers: dict[str, VerifiedSupplier]

    @model_validator(mode="after")
    def validate_revision(self) -> "SupplierMaster":
        if self.effective_from > self.valid_through:
            raise ValueError("The supplier master validity interval is inverted.")
        if any(not _master_key(key) for key in self.suppliers):
            raise ValueError(
                "Supplier keys must use a supported, canonical tax identity."
            )
        return self


def bank_check(
    invoice: Invoice,
    master: SupplierMaster | None,
    on_date: date,
) -> tuple[BankCheck, tuple[Finding, ...]]:
    supplier = supplier_identity(invoice.seller)
    accounts = tuple(
        normalize_iban(payment.account_id)
        for payment in invoice.payments
        if payment.account_id
    )
    methods = {payment.means_code for payment in invoice.payments}
    base = BankCheck(
        status="held",
        master_revision=master.revision if master else None,
        supplier_key=supplier,
        account_suffixes=tuple(
            account[-4:] for account in accounts if valid_iban(account)
        ),
    )

    if not accounts and not (methods & CREDIT_TRANSFERS):
        if methods and methods <= NON_TRANSFER:
            return base.model_copy(update={"status": "not_required"}), ()
        return (
            base.model_copy(update={"status": "requires_review"}),
            (
                Finding(
                    code="PAYMENT_METHOD_REVIEW",
                    severity=Severity.REVIEW,
                    field="payments",
                ),
            ),
        )
    code: str | None = None
    if not accounts or any(
        payment.means_code in CREDIT_TRANSFERS and not payment.account_id
        for payment in invoice.payments
    ):
        code = "BANK_ACCOUNT_MISSING"
    elif not all(valid_iban(account) for account in accounts):
        code = "BANK_ACCOUNT_INVALID"
    elif supplier is None:
        code = "BANK_SUPPLIER_UNVERIFIABLE"
    elif master is None:
        code = "BANK_MASTER_UNAVAILABLE"
    elif not master.effective_from <= on_date <= master.valid_through:
        code = "BANK_MASTER_STALE"
    elif (verified := master.suppliers.get(supplier)) is None:
        code = "BANK_SUPPLIER_UNKNOWN"
    else:
        payee = (
            supplier_identity(invoice.payee) if invoice.payee is not None else supplier
        )
        if payee is None:
            code = "BANK_PAYEE_UNVERIFIABLE"
        elif payee != supplier and payee not in verified.payees:
            code = "BANK_PAYEE_UNVERIFIED"
        else:
            verified_accounts = (
                verified.accounts if payee == supplier else verified.payees[payee]
            )
            if not verified_accounts:
                code = "BANK_MASTER_ACCOUNT_MISSING"
            elif not set(accounts) <= set(verified_accounts):
                code = "BANK_ACCOUNT_MISMATCH"
    if code is not None:
        return base, (Finding(code=code, severity=Severity.ERROR, field="payments"),)
    if methods - CREDIT_TRANSFERS - NON_TRANSFER:
        return (
            base.model_copy(update={"status": "requires_review"}),
            (
                Finding(
                    code="PAYMENT_METHOD_REVIEW",
                    severity=Severity.REVIEW,
                    field="payments",
                ),
            ),
        )
    return base.model_copy(update={"status": "verified"}), ()
