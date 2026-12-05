"""Deterministic business checks and independently supplied bank master data."""

import json
import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal, localcontext

from .models import Finding, Invoice, Party, Severity

CENT = Decimal("0.01")
ZERO = Decimal(0)


def normalize_iban(account: str) -> str:
    return "".join(account.split()).upper()


def valid_iban(account: str) -> bool:
    iban = normalize_iban(account)
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban):
        return False
    if iban.startswith("DE") and not re.fullmatch(r"DE[0-9]{20}", iban):
        return False
    rotated = iban[4:] + iban[:4]
    digits = "".join(
        str(ord(char) - 55) if char.isalpha() else char for char in rotated
    )
    return int(digits) % 97 == 1


def supplier_identity(party: Party) -> str | None:
    if party.vat_id:
        vat_id = "".join(party.vat_id.split()).upper()
        return f"vat:{vat_id}" if re.fullmatch(r"DE[0-9]{9}", vat_id) else None
    if party.tax_id:
        tax_id = re.sub(r"[\s/]", "", party.tax_id)
        return f"tax:{tax_id}" if re.fullmatch(r"[0-9]{10,13}", tax_id) else None
    return None


def business_key(invoice: Invoice) -> str | None:
    supplier = supplier_identity(invoice.seller)
    if supplier is None or not invoice.invoice_id or not invoice.document_type:
        return None
    # Match conservatively across dates and syntaxes. A match routes to review.
    return json.dumps(
        (supplier, invoice.document_type, invoice.invoice_id.strip().casefold())
    )


def _same_cents(a: Decimal, b: Decimal) -> bool:
    return a.quantize(CENT, rounding=ROUND_HALF_UP) == b.quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def _sum(values: Iterable[Decimal | None]) -> Decimal | None:
    amounts: list[Decimal] = []
    for value in values:
        if value is None:
            return None
        amounts.append(value)
    return sum(amounts, ZERO)


def _check_equal(
    findings: list[Finding],
    code: str,
    field: str,
    actual: Decimal | None,
    expected: Decimal | None,
) -> None:
    if (
        actual is not None
        and expected is not None
        and not _same_cents(actual, expected)
    ):
        findings.append(Finding(code=code, severity=Severity.ERROR, field=field))


def _amount_checks(invoice: Invoice) -> list[Finding]:
    findings: list[Finding] = []
    totals = invoice.totals
    if any(
        value is None
        for value in (
            totals.line_net,
            totals.net,
            totals.tax,
            totals.gross,
            totals.payable,
        )
    ):
        findings.append(
            Finding(code="MISSING_INVOICE_TOTALS", severity=Severity.REVIEW)
        )
    if not invoice.lines or any(line.net is None for line in invoice.lines):
        findings.append(
            Finding(code="MISSING_INVOICE_LINE_AMOUNTS", severity=Severity.REVIEW)
        )
    if not invoice.taxes or any(
        tax.taxable is None or tax.amount is None for tax in invoice.taxes
    ):
        findings.append(Finding(code="MISSING_TAX_BREAKDOWN", severity=Severity.REVIEW))

    with localcontext() as context:
        context.prec = 60
        if invoice.lines:
            _check_equal(
                findings,
                "LINE_SUM_MISMATCH",
                "totals.line_net",
                totals.line_net,
                _sum(line.net for line in invoice.lines),
            )
        if totals.line_net is not None:
            net = (
                totals.line_net - (totals.allowances or ZERO) + (totals.charges or ZERO)
            )
            _check_equal(findings, "NET_TOTAL_MISMATCH", "totals.net", totals.net, net)
        if totals.net is not None and totals.tax is not None:
            _check_equal(
                findings,
                "GROSS_TOTAL_MISMATCH",
                "totals.gross",
                totals.gross,
                totals.net + totals.tax,
            )
        if totals.gross is not None:
            payable = (
                totals.gross - (totals.prepaid or ZERO) + (totals.rounding or ZERO)
            )
            _check_equal(
                findings,
                "PAYABLE_TOTAL_MISMATCH",
                "totals.payable",
                totals.payable,
                payable,
            )
        if invoice.taxes:
            _check_equal(
                findings,
                "TAX_AMOUNT_SUM_MISMATCH",
                "totals.tax",
                totals.tax,
                _sum(tax.amount for tax in invoice.taxes),
            )
            _check_equal(
                findings,
                "TAXABLE_BASE_SUM_MISMATCH",
                "totals.net",
                totals.net,
                _sum(tax.taxable for tax in invoice.taxes),
            )
        for index, line in enumerate(invoice.lines):
            if line.tax_category is None or line.tax_rate is None:
                findings.append(
                    Finding(
                        code="MISSING_LINE_TAX",
                        severity=Severity.REVIEW,
                        field=f"lines.{index}.tax_category",
                    )
                )
        for index, tax in enumerate(invoice.taxes):
            if tax.taxable is not None and tax.rate is not None:
                _check_equal(
                    findings,
                    "TAX_RATE_AMOUNT_MISMATCH",
                    f"taxes.{index}.amount",
                    tax.amount,
                    tax.taxable * tax.rate / Decimal(100),
                )
    return findings


def check_invoice(invoice: Invoice) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    if not invoice.invoice_id or invoice.issue_date is None:
        findings.append(
            Finding(code="MISSING_INVOICE_IDENTITY", severity=Severity.REVIEW)
        )
    if not (invoice.buyer.identifier or invoice.buyer.vat_id or invoice.buyer.name):
        findings.append(
            Finding(code="MISSING_BUYER_IDENTITY", severity=Severity.REVIEW)
        )
    if supplier_identity(invoice.seller) is None:
        findings.append(
            Finding(
                code="SUPPLIER_IDENTITY_UNVERIFIED",
                severity=Severity.REVIEW,
                field="seller",
            )
        )
    if invoice.document_type != "380":
        findings.append(
            Finding(
                code="DOCUMENT_TYPE_REVIEW",
                severity=Severity.REVIEW,
                field="document_type",
            )
        )
        if (
            invoice.document_type in {"381", "384"}
            and not invoice.preceding_invoice_ids
        ):
            findings.append(
                Finding(
                    code="MISSING_PRECEDING_INVOICE",
                    severity=Severity.REVIEW,
                    field="preceding_invoice_ids",
                )
            )
    if invoice.currency != "EUR":
        findings.append(
            Finding(
                code="UNSUPPORTED_CURRENCY", severity=Severity.REVIEW, field="currency"
            )
        )
    allowed_currencies = {invoice.currency}
    if invoice.tax_currency:
        allowed_currencies.add(invoice.tax_currency)
        if invoice.tax_currency != invoice.currency:
            findings.append(
                Finding(
                    code="TAX_CURRENCY_REVIEW",
                    severity=Severity.REVIEW,
                    field="tax_currency",
                )
            )
    if any(
        currency not in allowed_currencies for currency in invoice.amount_currencies
    ):
        findings.append(
            Finding(
                code="AMOUNT_CURRENCY_MISMATCH",
                severity=Severity.ERROR,
                field="amount_currencies",
            )
        )

    tax_categories = {tax.category for tax in invoice.taxes}
    tax_categories.update(line.tax_category for line in invoice.lines)
    if "AE" in tax_categories:
        findings.append(Finding(code="REVERSE_CHARGE_REVIEW", severity=Severity.REVIEW))
    if tax_categories - {"AE", "S"}:
        findings.append(Finding(code="TAX_CATEGORY_REVIEW", severity=Severity.REVIEW))
    gross = invoice.totals.gross
    if (
        invoice.document_type == "380"
        and invoice.currency == "EUR"
        and gross is not None
        and ZERO < gross <= 250
        and tax_categories == {"S"}
    ):
        findings.append(
            Finding(
                code="SMALL_INVOICE_CANDIDATE",
                severity=Severity.WARNING,
                field="totals.gross",
            )
        )
    if invoice.discounts or any(
        "skonto" in terms.casefold() for terms in invoice.payment_terms
    ):
        findings.append(
            Finding(
                code="SKONTO_TERMS_PRESENT",
                severity=Severity.WARNING,
                field="payment_terms",
            )
        )
        has_deadline_basis = any(
            term.basis_date is not None
            and term.basis_period is not None
            and term.basis_period_unit == "DAY"
            for term in invoice.discounts
        )
        if not has_deadline_basis:
            findings.append(
                Finding(
                    code="SKONTO_DEADLINE_UNVERIFIED",
                    severity=Severity.REVIEW,
                    field="payment_terms",
                )
            )
    if invoice.document_type == "380" and invoice.currency == "EUR":
        findings.extend(_amount_checks(invoice))
    return tuple(findings)
