"""Contract checks for deterministic UBL/CII and embedded invoice mapping."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pypdf import PdfReader

from erechnung_ai.models import DocumentFormat, PaymentDiscount
from erechnung_ai.normalize import NormalizationError, normalize

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
UBL = SAMPLES / "kosit/01.01a-INVOICE_ubl.xml"
CII = SAMPLES / "kosit/01.01a-INVOICE_uncefact.xml"


def test_kosit_pair_normalizes_to_the_same_business_values() -> None:
    ubl = normalize(DocumentFormat.XRECHNUNG_UBL, UBL.read_bytes())
    cii = normalize(DocumentFormat.XRECHNUNG_CII, CII.read_bytes())

    assert ubl.model_dump(exclude={"evidence"}) == cii.model_dump(exclude={"evidence"})
    assert ubl.invoice_id == "123456XX"
    assert ubl.issue_date == date(2016, 4, 4)
    assert ubl.totals.tax == Decimal("22.04")
    assert ubl.totals.gross == Decimal("336.9")
    assert ubl.totals.prepaid is None
    assert ubl.payments[0].account_id == "DE79000000001234567890"
    assert (
        ubl.evidence["lines.1.net"].path
        == "/ubl:Invoice/cac:InvoiceLine[2]/cbc:LineExtensionAmount"
    )
    assert cii.evidence["lines.1.net"].path == (
        "/rsm:CrossIndustryInvoice/rsm:SupplyChainTradeTransaction"
        "/ram:IncludedSupplyChainTradeLineItem[2]/ram:SpecifiedLineTradeSettlement"
        "/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount"
    )


@pytest.mark.integration
def test_ferd_embedded_xml_keeps_both_vat_rates_and_explicit_zero() -> None:
    sample = SAMPLES / "downloaded/ferd-2.5.2.pdf"
    if not sample.exists():
        pytest.skip("run make fetch-samples to provision the pinned FeRD reference")
    attachment = next(
        a for a in PdfReader(sample).attachment_list if a.name == "factur-x.xml"
    )
    invoice = normalize(DocumentFormat.ZUGFERD, attachment.content)

    assert invoice.invoice_id == "471102"
    assert invoice.seller.vat_id == "DE136695976"
    assert invoice.seller.tax_id == "201/113/40209"
    assert {tax.rate for tax in invoice.taxes} == {Decimal(7), Decimal(19)}
    assert invoice.totals.prepaid == Decimal(0)
    assert invoice.totals.rounding is None
    assert invoice.totals.tax == Decimal("56.87")


def test_ubl_credit_note_preserves_its_reference_and_amount_sign() -> None:
    payload = b"""
    <CreditNote xmlns="urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
        xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
        xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
        <cbc:ID>TEST-CORRECTION</cbc:ID><cbc:IssueDate>2026-10-12</cbc:IssueDate>
        <cbc:CreditNoteTypeCode>381</cbc:CreditNoteTypeCode>
        <cac:BillingReference><cac:InvoiceDocumentReference>
          <cbc:ID>TEST-ORIGINAL</cbc:ID>
        </cac:InvoiceDocumentReference></cac:BillingReference>
        <cac:CreditNoteLine><cbc:ID>1</cbc:ID>
          <cbc:CreditedQuantity unitCode="H87">1</cbc:CreditedQuantity>
          <cbc:LineExtensionAmount currencyID="EUR">-7.25</cbc:LineExtensionAmount>
        </cac:CreditNoteLine>
    </CreditNote>
    """
    invoice = normalize(DocumentFormat.XRECHNUNG_UBL, payload)

    assert invoice.document_type == "381"
    assert invoice.preceding_invoice_ids == ("TEST-ORIGINAL",)
    assert invoice.lines[0].quantity == Decimal(1)
    assert invoice.lines[0].net == Decimal("-7.25")
    assert invoice.evidence["preceding_invoice_ids.0"].path == (
        "/cn:CreditNote/cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID"
    )


@pytest.mark.parametrize(
    ("format", "sample", "before", "after"),
    [
        (
            DocumentFormat.XRECHNUNG_UBL,
            UBL,
            b"<cac:TaxTotal>",
            b"<cbc:TaxCurrencyCode>CHF</cbc:TaxCurrencyCode>"
            b'<cac:TaxTotal><cbc:TaxAmount currencyID="CHF">19.00</cbc:TaxAmount></cac:TaxTotal>'
            b"<cac:TaxTotal>",
        ),
        (
            DocumentFormat.XRECHNUNG_CII,
            CII,
            b"<ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>",
            b"<ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>"
            b"<ram:TaxCurrencyCode>CHF</ram:TaxCurrencyCode>",
        ),
    ],
)
def test_accounting_currency_does_not_replace_invoice_tax(
    format: DocumentFormat, sample: Path, before: bytes, after: bytes
) -> None:
    raw = sample.read_bytes().replace(before, after, 1)
    if format == DocumentFormat.XRECHNUNG_CII:
        raw = raw.replace(
            b'<ram:TaxTotalAmount currencyID="EUR">22.04</ram:TaxTotalAmount>',
            b'<ram:TaxTotalAmount currencyID="CHF">19.00</ram:TaxTotalAmount>'
            b'<ram:TaxTotalAmount currencyID="EUR">22.04</ram:TaxTotalAmount>',
        )

    invoice = normalize(format, raw)
    assert invoice.currency == "EUR"
    assert invoice.tax_currency == "CHF"
    assert invoice.amount_currencies == ("CHF", "EUR")
    assert invoice.totals.tax == Decimal("22.04")
    assert invoice.evidence["totals.tax"].path is not None
    assert "[2]" in invoice.evidence["totals.tax"].path


def test_skonto_terms_keep_explicit_values_without_inventing_a_date() -> None:
    payload = UBL.read_bytes().replace(
        b"Zahlbar sofort ohne Abzug.",
        b"Skonto nach Absprache.\n#SKONTO#TAGE=14#PROZENT=2.00#BASISBETRAG=25.00#\n",
    )
    invoice = normalize(DocumentFormat.XRECHNUNG_UBL, payload)

    assert invoice.due_date is None
    assert len(invoice.payment_terms) == 1
    assert "Skonto nach Absprache." in invoice.payment_terms[0]
    assert invoice.discounts == (
        PaymentDiscount(
            basis_amount=Decimal("25.00"),
            percent=Decimal("2.00"),
            basis_period=Decimal(14),
            basis_period_unit="DAY",
        ),
    )
    assert (
        invoice.evidence["discounts.0.percent"].path
        == "/ubl:Invoice/cac:PaymentTerms/cbc:Note"
    )


def test_cii_skonto_keeps_its_explicit_basis_date_and_period_unit() -> None:
    payload = CII.read_bytes().replace(
        b"</ram:SpecifiedTradePaymentTerms>",
        b"""<ram:ApplicableTradePaymentDiscountTerms>
                <ram:BasisDateTime><udt:DateTimeString format="102">20261013</udt:DateTimeString></ram:BasisDateTime>
                <ram:BasisPeriodMeasure unitCode="DAY">10</ram:BasisPeriodMeasure>
                <ram:CalculationPercent>2.00</ram:CalculationPercent>
            </ram:ApplicableTradePaymentDiscountTerms></ram:SpecifiedTradePaymentTerms>""",
    )
    invoice = normalize(DocumentFormat.XRECHNUNG_CII, payload)

    assert invoice.due_date is None
    assert invoice.discounts[0].basis_date == date(2026, 10, 13)
    assert invoice.discounts[0].basis_period == Decimal(10)
    assert invoice.discounts[0].basis_period_unit == "DAY"


def test_credit_transfer_reports_each_credited_account_without_collapsing() -> None:
    payload = UBL.read_bytes().replace(
        b"</cac:PayeeFinancialAccount>",
        b"</cac:PayeeFinancialAccount>"
        b"<cac:PayeeFinancialAccount><cbc:ID>TEST-SECOND-ACCOUNT</cbc:ID></cac:PayeeFinancialAccount>",
    )
    invoice = normalize(DocumentFormat.XRECHNUNG_UBL, payload)

    assert tuple(payment.account_id for payment in invoice.payments) == (
        "DE79000000001234567890",
        "TEST-SECOND-ACCOUNT",
    )
    assert invoice.evidence["payments.1.account_id"].path == (
        "/ubl:Invoice/cac:PaymentMeans/cac:PayeeFinancialAccount[2]/cbc:ID"
    )


@pytest.mark.parametrize(
    ("before", "replacement", "reason"),
    [
        (b">336.9<", b">NaN<", "INVALID_DECIMAL"),
        (b"2016-04-04", b"2016-02-31", "INVALID_DATE"),
        (
            b"<cbc:ID>123456XX</cbc:ID>",
            b"<cbc:ID>A</cbc:ID><cbc:ID>B</cbc:ID>",
            "AMBIGUOUS_STRUCTURED_VALUE",
        ),
    ],
)
def test_invalid_or_conflicting_fields_have_value_free_reason_codes(
    before: bytes, replacement: bytes, reason: str
) -> None:
    with pytest.raises(NormalizationError, match=f"^{reason}$") as error:
        normalize(
            DocumentFormat.XRECHNUNG_UBL,
            UBL.read_bytes().replace(before, replacement, 1),
        )
    assert error.value.code == reason


def test_that_malformed_and_wrong_document_kind_have_distinct_reasons() -> None:
    with pytest.raises(NormalizationError, match="^MALFORMED_XML$"):
        normalize(DocumentFormat.XRECHNUNG_UBL, b"<Invoice>")
    with pytest.raises(NormalizationError, match="^MALFORMED_XML$"):
        normalize(
            DocumentFormat.XRECHNUNG_UBL,
            b'<?xml version="1.0" encoding="unknown"?> <Invoice/>',
        )
    with pytest.raises(NormalizationError, match="^DOCUMENT_FORMAT_MISMATCH$"):
        normalize(DocumentFormat.XRECHNUNG_CII, UBL.read_bytes())
