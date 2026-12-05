"""Deterministic visual field candidates and page evidence."""

import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import Field

from ..models import Contract, DocumentFormat
from ..policy import normalize_iban, valid_iban
from .admission import SecurityStatus
from .worker import WorkerReport


class FieldName(StrEnum):
    SUPPLIER = "supplier"
    INVOICE_ID = "invoice_id"
    ISSUE_DATE = "issue_date"
    CURRENCY = "currency"
    NET = "net"
    TAX = "tax"
    GROSS = "gross"
    IBAN = "iban"
    VAT_ID = "vat_id"
    VAT_RATE = "vat_rate"
    DOCUMENT_TYPE = "document_type"


class ExtractionStatus(StrEnum):
    READY_FOR_REVIEW = "ready_for_review"
    NEEDS_FALLBACK = "needs_fallback"
    NEEDS_REVIEW = "needs_review"


class Candidate(Contract):
    field: FieldName
    value: str = Field(min_length=1, max_length=160)
    page: int = Field(ge=1, le=8)
    quote: str = Field(min_length=1, max_length=320)
    box: tuple[float, float, float, float] | None = None
    source: Literal["text", "model"] = "text"


class ExtractionDraft(Contract):
    schema_version: Literal[1] = 1
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidates: tuple[Candidate, ...] = Field(default=(), max_length=11)
    missing: tuple[FieldName, ...] = ()
    conflicts: tuple[FieldName, ...] = ()
    status: ExtractionStatus
    reason: str


CRITICAL = frozenset(
    {
        FieldName.SUPPLIER,
        FieldName.INVOICE_ID,
        FieldName.ISSUE_DATE,
        FieldName.CURRENCY,
        FieldName.NET,
        FieldName.TAX,
        FieldName.GROSS,
    }
)
_LABELS = {
    FieldName.SUPPLIER: ("lieferant", "aussteller", "rechnungsaussteller"),
    FieldName.INVOICE_ID: (
        "rechnungsnummer",
        "rechnungsnr.",
        "belegnummer",
        "beleg-nr.",
    ),
    FieldName.ISSUE_DATE: ("rechnungsdatum", "ausgestellt am", "belegdatum"),
    FieldName.CURRENCY: ("währung", "currency"),
    FieldName.NET: ("netto", "nettobetrag", "nettosumme"),
    FieldName.TAX: ("umsatzsteuer", "mwst.", "mehrwertsteuer"),
    FieldName.GROSS: ("gesamtbetrag", "zahlbetrag", "bruttobetrag"),
    FieldName.IBAN: ("iban",),
    FieldName.VAT_ID: ("ust-idnr.", "ust-idnr", "ust-id", "umsatzsteuer-id"),
    FieldName.VAT_RATE: ("steuersatz", "umsatzsteuersatz", "mwst-satz"),
}
_BY_LABEL = {label: field for field, labels in _LABELS.items() for label in labels}
_COLUMN_BREAK = re.compile(
    r"\s+(?=(?:" + "|".join(re.escape(label) for label in _BY_LABEL) + r")\s*:)",
    flags=re.IGNORECASE,
)
_MONEY = {FieldName.NET, FieldName.TAX, FieldName.GROSS}


def normalize_field(field: FieldName, value: str) -> str | None:
    value = " ".join(value.split())
    if not value or len(value) > 160 or not value.isprintable():
        return None
    if field in _MONEY:
        number = re.sub(r"\s*(EUR|€)$", "", value, flags=re.IGNORECASE)
        if re.fullmatch(r"[+-]?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]{2}", number):
            number = number.replace(".", "").replace(",", ".")
        if re.fullmatch(r"[+-]?[0-9]{1,12}\.[0-9]{2}", number):
            return f"{Decimal(number):.2f}"
        return None
    if field == FieldName.VAT_RATE:
        rate = value.removesuffix("%").strip().replace(",", ".")
        if re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,2})?", rate):
            return str(Decimal(rate).normalize())
        return None
    if field == FieldName.ISSUE_DATE:
        try:
            if re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", value):
                return datetime.strptime(value, "%d.%m.%Y").date().isoformat()
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                return date.fromisoformat(value).isoformat()
        except ValueError:
            return None
        return None
    if field == FieldName.CURRENCY:
        return value.upper() if re.fullmatch(r"[A-Za-z]{3}", value) else None
    if field == FieldName.IBAN:
        iban = normalize_iban(value)
        return iban if valid_iban(iban) else None
    if field == FieldName.VAT_ID:
        normalized = value.replace(" ", "").upper()
        return normalized if re.fullmatch(r"DE[0-9]{9}", normalized) else None
    if field == FieldName.DOCUMENT_TYPE:
        return {"rechnung": "380", "gutschrift": "389", "380": "380", "389": "389"}.get(
            value.casefold()
        )
    if field == FieldName.INVOICE_ID:
        return value if re.fullmatch(r"[0-9A-Za-z._/-]{1,60}", value) else None
    return value


def _read_line(quote: str) -> tuple[FieldName, str] | None:
    if quote.casefold() in {"rechnung", "gutschrift"}:
        return FieldName.DOCUMENT_TYPE, quote
    label, delimiter, raw = quote.partition(":")
    field = _BY_LABEL.get(label.strip().casefold())
    if not delimiter or field is None:
        return None
    return field, raw


def extract_text(report: WorkerReport) -> ExtractionDraft:
    if report.status != SecurityStatus.ADMITTED or report.document_format not in {
        DocumentFormat.PLAIN_PDF,
        DocumentFormat.SCAN,
    }:
        raise ValueError("An admitted visual worker result is required.")
    values: dict[FieldName, dict[str, Candidate]] = {}
    for page in report.pages:
        if page.text_origin != "pdf":
            continue
        boxes = {
            " ".join(region.text.split()): region.bounds for region in page.regions
        }
        columns = (
            column
            for line in page.text.splitlines()
            for column in _COLUMN_BREAK.split(" ".join(line.split()))
        )
        for quote in columns:
            parsed = _read_line(quote) if len(quote) <= 320 else None
            if parsed is None:
                continue
            field, raw = parsed
            value = normalize_field(field, raw)
            if value is not None:
                candidate = Candidate(
                    field=field,
                    value=value,
                    page=page.number,
                    quote=quote,
                    box=boxes.get(quote),
                )
                values.setdefault(field, {}).setdefault(value, candidate)
    candidates = tuple(
        next(iter(options.values())) for options in values.values() if len(options) == 1
    )
    conflicts = tuple(
        sorted(field for field, options in values.items() if len(options) > 1)
    )
    missing = tuple(sorted(CRITICAL - {item.field for item in candidates}))
    status, reason = ExtractionStatus.READY_FOR_REVIEW, "TEXT_EVIDENCE_AVAILABLE"
    if conflicts:
        status, reason = ExtractionStatus.NEEDS_REVIEW, "CONFLICTING_TEXT_EVIDENCE"
    elif missing or any(page.text_origin == "ocr" for page in report.pages):
        status, reason = ExtractionStatus.NEEDS_FALLBACK, "INSUFFICIENT_DIGITAL_TEXT"
    return ExtractionDraft(
        sha256=report.sha256,
        candidates=candidates,
        missing=missing,
        conflicts=conflicts,
        status=status,
        reason=reason,
    )
