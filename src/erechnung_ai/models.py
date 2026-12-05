"""Versioned contracts for structured intake and evidence."""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Amount = Annotated[
    Decimal, Field(allow_inf_nan=False, max_digits=24, decimal_places=12)
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DocumentFormat(StrEnum):
    XRECHNUNG_UBL = "xrechnung_ubl"
    XRECHNUNG_CII = "xrechnung_cii"
    ZUGFERD = "zugferd"
    PLAIN_PDF = "plain_pdf"
    SCAN = "scan"
    UNKNOWN = "unknown"


class Severity(StrEnum):
    WARNING = "warning"
    REVIEW = "review"
    ERROR = "error"


class Disposition(StrEnum):
    ACCEPTED = "accepted"
    NEEDS_REVIEW = "needs_review"
    BLOCKED = "blocked"
    UNSUPPORTED = "unsupported"


class ValidationStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"


class Finding(Contract):
    code: str
    severity: Severity
    field: str | None = None
    detail: str | None = None


class Evidence(Contract):
    path: str | None = None
    page: int | None = Field(default=None, ge=1)
    box: tuple[float, float, float, float] | None = None


class Party(Contract):
    name: str | None = None
    identifier: str | None = None
    vat_id: str | None = None
    tax_id: str | None = None


class Totals(Contract):
    line_net: Amount | None = None
    allowances: Amount | None = None
    charges: Amount | None = None
    net: Amount | None = None
    tax: Amount | None = None
    gross: Amount | None = None
    prepaid: Amount | None = None
    rounding: Amount | None = None
    payable: Amount | None = None


class Line(Contract):
    id: str | None = None
    name: str | None = None
    quantity: Amount | None = None
    unit: str | None = None
    unit_price: Amount | None = None
    price_base_quantity: Amount | None = None
    net: Amount | None = None
    tax_category: str | None = None
    tax_rate: Amount | None = None


class Tax(Contract):
    category: str | None = None
    rate: Amount | None = None
    taxable: Amount | None = None
    amount: Amount | None = None


class Payment(Contract):
    means_code: str | None = None
    account_id: str | None = None


class PaymentDiscount(Contract):
    basis_amount: Amount | None = None
    percent: Amount | None = None
    basis_date: date | None = None
    basis_period: Amount | None = None
    basis_period_unit: str | None = None


class Invoice(Contract):
    schema_version: Literal[1] = 1
    invoice_id: str | None = None
    issue_date: date | None = None
    due_date: date | None = None
    document_type: str | None = None
    currency: str | None = None
    tax_currency: str | None = None
    seller: Party = Field(default_factory=Party)
    buyer: Party = Field(default_factory=Party)
    payee: Party | None = None
    totals: Totals = Field(default_factory=Totals)
    lines: tuple[Line, ...] = ()
    taxes: tuple[Tax, ...] = ()
    payments: tuple[Payment, ...] = ()
    discounts: tuple[PaymentDiscount, ...] = ()
    payment_terms: tuple[str, ...] = ()
    preceding_invoice_ids: tuple[str, ...] = ()
    amount_currencies: tuple[str, ...] = ()
    evidence: dict[str, Evidence] = Field(default_factory=dict)


class ValidationResult(Contract):
    validator: str
    version: str
    rules: str
    status: ValidationStatus
    findings: tuple[Finding, ...] = ()
    container_valid: bool | None = None
    xml_valid: bool | None = None


class BankCheck(Contract):
    status: Literal["verified", "held", "not_required", "requires_review"]
    master_revision: str | None = None
    supplier_key: str | None = None
    account_suffixes: tuple[str, ...] = ()


class IntakeResult(Contract):
    schema_version: Literal[1] = 1
    receipt_id: str
    original_sha256: str
    already_received: bool = False
    format: DocumentFormat
    profile: str | None = None
    disposition: Disposition
    findings: tuple[Finding, ...] = ()
    validation: ValidationResult | None = None
    invoice: Invoice | None = None
    bank_check: BankCheck | None = None
