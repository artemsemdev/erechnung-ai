"""Generate deterministic synthetic fixtures for the M1 application policy suite."""

from argparse import ArgumentParser
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from io import BytesIO
from json import dumps
from pathlib import Path
from xml.sax.saxutils import escape

from pypdf import PdfWriter
from pypdf.generic import ContentStream, DictionaryObject, NameObject

ROOT = Path(__file__).resolve().parent
CENT = Decimal("0.01")
XRECHNUNG = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
EN16931 = "urn:cen.eu:en16931:2017"
CII = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
RAM = (
    "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
)
UDT = "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"
UBL = "urn:oasis:names:specification:ubl:schema:xsd"
SELLER_VAT_ID = "DE000000001"
INVOICE_DATE = "2026-01-15"


@dataclass(frozen=True)
class Line:
    net: str
    rate: str
    category: str = "S"

    @property
    def tax(self) -> Decimal:
        return (Decimal(self.net) * Decimal(self.rate) / 100).quantize(
            CENT, rounding=ROUND_HALF_UP
        )


@dataclass(frozen=True)
class Case:
    id: str
    lines: tuple[Line, ...]
    disposition: str
    expected: dict[str, object]
    findings: dict[str, str] = field(default_factory=dict)
    evidence: tuple[str, ...] = ()
    kind: str = "ubl"
    document_type: str = "380"
    note: str | None = None
    preceding_id: str | None = None
    tax_override: str | None = None


CASES = (
    Case(
        "skonto-documented",
        (Line("300.00", "19"),),
        "accepted",
        {
            "discounts": [
                {
                    "basis_date": INVOICE_DATE,
                    "basis_period": "10",
                    "basis_period_unit": "DAY",
                    "percent": "2.00",
                    "basis_amount": "300.00",
                }
            ]
        },
        {"SKONTO_TERMS_PRESENT": "warning"},
        ("discounts.0.basis_date", "discounts.0.basis_period", "discounts.0.percent"),
        kind="cii",
    ),
    Case(
        "skonto-marked",
        (Line("300.00", "19"),),
        "needs_review",
        {
            "discounts": [
                {
                    "basis_date": None,
                    "basis_period": "10",
                    "basis_period_unit": "DAY",
                    "percent": "2.00",
                    "basis_amount": "300.00",
                }
            ],
            "payment_terms": ["#SKONTO#TAGE=10#PROZENT=2.00#BASISBETRAG=300.00#"],
        },
        {"SKONTO_TERMS_PRESENT": "warning", "SKONTO_DEADLINE_UNVERIFIED": "review"},
        ("payment_terms.0", "discounts.0.percent"),
        note="#SKONTO#TAGE=10#PROZENT=2.00#BASISBETRAG=300.00#",
    ),
    Case(
        "skonto-ambiguous",
        (Line("300.00", "19"),),
        "needs_review",
        {"discounts": [], "payment_terms": ["Skonto nach Vereinbarung."]},
        {"SKONTO_TERMS_PRESENT": "warning", "SKONTO_DEADLINE_UNVERIFIED": "review"},
        ("payment_terms.0",),
        note="Skonto nach Vereinbarung.",
    ),
    Case(
        "mixed-vat",
        (Line("200.00", "19"), Line("100.00", "7")),
        "accepted",
        {
            "totals": {"net": "300.00", "tax": "45.00", "gross": "345.00"},
            "taxes": [
                {"category": "S", "rate": "19", "taxable": "200.00", "amount": "38.00"},
                {"category": "S", "rate": "7", "taxable": "100.00", "amount": "7.00"},
            ],
        },
        evidence=("taxes.0.amount", "taxes.1.amount", "totals.gross"),
    ),
    Case(
        "mixed-vat-inconsistent",
        (Line("200.00", "19"), Line("100.00", "7")),
        "blocked",
        {"totals": {"tax": "46.00", "gross": "346.00"}},
        {"TAX_AMOUNT_SUM_MISMATCH": "error"},
        ("totals.tax",),
        tax_override="46.00",
    ),
    Case(
        "reverse-charge-under-250",
        (Line("249.00", "0", "AE"),),
        "needs_review",
        {
            "totals": {"gross": "249.00", "tax": "0.00"},
            "taxes": [{"category": "AE", "rate": "0"}],
        },
        {"REVERSE_CHARGE_REVIEW": "review"},
        ("taxes.0.category",),
    ),
    Case(
        "zero-tax-without-reverse-charge",
        (Line("249.00", "0", "Z"),),
        "needs_review",
        {
            "totals": {"gross": "249.00", "tax": "0.00"},
            "taxes": [{"category": "Z", "rate": "0"}],
        },
        {"TAX_CATEGORY_REVIEW": "review"},
        ("taxes.0.category",),
    ),
    Case(
        "self-billing-gutschrift",
        (Line("300.00", "19"),),
        "needs_review",
        {
            "document_type": "389",
            "preceding_invoice_ids": [],
            "totals": {"gross": "357.00"},
        },
        {"DOCUMENT_TYPE_REVIEW": "review"},
        ("document_type",),
        document_type="389",
    ),
    Case(
        "commercial-correction",
        (Line("-100.00", "19"),),
        "needs_review",
        {
            "document_type": "384",
            "preceding_invoice_ids": ["SYN-BASE-384"],
            "totals": {"gross": "-119.00"},
        },
        {"DOCUMENT_TYPE_REVIEW": "review"},
        ("document_type", "preceding_invoice_ids.0"),
        document_type="384",
        preceding_id="SYN-BASE-384",
    ),
    Case(
        "commercial-credit-note",
        (Line("50.00", "19"),),
        "needs_review",
        {
            "document_type": "381",
            "preceding_invoice_ids": [],
            "totals": {"gross": "59.50"},
        },
        {"DOCUMENT_TYPE_REVIEW": "review", "MISSING_PRECEDING_INVOICE": "review"},
        ("document_type", "totals.gross"),
        document_type="381",
    ),
    Case(
        "small-invoice-250",
        (Line("210.08", "19"),),
        "accepted",
        {"totals": {"gross": "250.00"}},
        {"SMALL_INVOICE_CANDIDATE": "warning"},
        ("totals.gross",),
    ),
    Case(
        "small-invoice-over-250",
        (Line("210.09", "19"),),
        "accepted",
        {"totals": {"gross": "250.01"}},
        evidence=("totals.gross",),
    ),
    Case(
        "hybrid-xml-authority",
        (Line("300.00", "19"),),
        "accepted",
        {"totals": {"gross": "357.00"}},
        {"HYBRID_RENDER_UNCHECKED": "warning"},
        ("totals.gross",),
        kind="hybrid",
    ),
)


def invoice_totals(case: Case) -> tuple[Decimal, Decimal, Decimal]:
    net = sum((Decimal(line.net) for line in case.lines), Decimal(0))
    tax = (
        Decimal(case.tax_override)
        if case.tax_override
        else sum((line.tax for line in case.lines), Decimal(0))
    )
    return net, tax, net + tax


def ubl_party(kind: str, name: str, vat: str) -> str:
    return f"""  <cac:Accounting{kind}Party>
    <cac:Party>
      <cac:PartyTaxScheme>
        <cbc:CompanyID>{vat}</cbc:CompanyID>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:PartyTaxScheme>
      <cac:PartyLegalEntity><cbc:RegistrationName>{name}</cbc:RegistrationName></cac:PartyLegalEntity>
    </cac:Party>
  </cac:Accounting{kind}Party>"""


def ubl_category(kind: str, line: Line) -> str:
    return f"""<cac:{kind}>
      <cbc:ID>{line.category}</cbc:ID><cbc:Percent>{line.rate}</cbc:Percent>
      <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
    </cac:{kind}>"""


def make_ubl(case: Case) -> bytes:
    net, tax, gross = invoice_totals(case)
    credit = case.document_type == "381"
    root = "CreditNote" if credit else "Invoice"
    quantity = "CreditedQuantity" if credit else "InvoicedQuantity"
    tax_parts = "\n".join(
        f"""    <cac:TaxSubtotal>
      <cbc:TaxableAmount currencyID="EUR">{line.net}</cbc:TaxableAmount>
      <cbc:TaxAmount currencyID="EUR">{line.tax:.2f}</cbc:TaxAmount>
      {ubl_category("TaxCategory", line)}
    </cac:TaxSubtotal>"""
        for line in case.lines
    )
    item_lines = "\n".join(
        f"""  <cac:{root}Line>
    <cbc:ID>{index}</cbc:ID>
    <cbc:{quantity} unitCode="C62">1</cbc:{quantity}>
    <cbc:LineExtensionAmount currencyID="EUR">{line.net}</cbc:LineExtensionAmount>
    <cac:Item>
      <cbc:Name>Synthetic line {index}</cbc:Name>
      {ubl_category("ClassifiedTaxCategory", line)}
    </cac:Item>
    <cac:Price><cbc:PriceAmount currencyID="EUR">{line.net}</cbc:PriceAmount></cac:Price>
  </cac:{root}Line>"""
        for index, line in enumerate(case.lines, start=1)
    )
    reference = (
        f"  <cac:BillingReference><cac:InvoiceDocumentReference>"
        f"<cbc:ID>{case.preceding_id}</cbc:ID>"
        "</cac:InvoiceDocumentReference></cac:BillingReference>\n"
        if case.preceding_id
        else ""
    )
    terms = (
        f"  <cac:PaymentTerms><cbc:Note>{escape(case.note)}</cbc:Note></cac:PaymentTerms>\n"
        if case.note
        else ""
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<{root} xmlns="{UBL}:{root}-2"
  xmlns:cac="{UBL}:CommonAggregateComponents-2"
  xmlns:cbc="{UBL}:CommonBasicComponents-2">
  <cbc:CustomizationID>{XRECHNUNG}</cbc:CustomizationID>
  <cbc:ID>SYN-{case.id}</cbc:ID>
  <cbc:IssueDate>{INVOICE_DATE}</cbc:IssueDate>
  <cbc:{root}TypeCode>{case.document_type}</cbc:{root}TypeCode>
  <cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
{reference}{ubl_party("Supplier", "Synthetic Seller", SELLER_VAT_ID)}
{ubl_party("Customer", "Synthetic Buyer", "DE000000002")}
  <cac:PaymentMeans><cbc:PaymentMeansCode>10</cbc:PaymentMeansCode></cac:PaymentMeans>
{terms}  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="EUR">{tax:.2f}</cbc:TaxAmount>
{tax_parts}
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:LineExtensionAmount currencyID="EUR">{net:.2f}</cbc:LineExtensionAmount>
    <cbc:TaxExclusiveAmount currencyID="EUR">{net:.2f}</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="EUR">{gross:.2f}</cbc:TaxInclusiveAmount>
    <cbc:PayableAmount currencyID="EUR">{gross:.2f}</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>
{item_lines}
</{root}>
""".encode()


def make_cii(case: Case) -> bytes:
    line = case.lines[0]
    net, tax, gross = invoice_totals(case)
    profile = EN16931 if case.kind == "hybrid" else XRECHNUNG
    discount = (
        ""
        if case.kind == "hybrid"
        else """      <ram:SpecifiedTradePaymentTerms>
        <ram:ApplicableTradePaymentDiscountTerms>
          <ram:BasisDateTime><udt:DateTimeString format="102">20260115</udt:DateTimeString></ram:BasisDateTime>
          <ram:BasisPeriodMeasure unitCode="DAY">10</ram:BasisPeriodMeasure>
          <ram:BasisAmount>300.00</ram:BasisAmount>
          <ram:CalculationPercent>2.00</ram:CalculationPercent>
        </ram:ApplicableTradePaymentDiscountTerms>
      </ram:SpecifiedTradePaymentTerms>
"""
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="{CII}" xmlns:ram="{RAM}" xmlns:udt="{UDT}">
  <rsm:ExchangedDocumentContext>
    <ram:GuidelineSpecifiedDocumentContextParameter>
      <ram:ID>{profile}</ram:ID>
    </ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>SYN-{case.id}</ram:ID><ram:TypeCode>380</ram:TypeCode>
    <ram:IssueDateTime><udt:DateTimeString format="102">20260115</udt:DateTimeString></ram:IssueDateTime>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:IncludedSupplyChainTradeLineItem>
      <ram:AssociatedDocumentLineDocument><ram:LineID>1</ram:LineID></ram:AssociatedDocumentLineDocument>
      <ram:SpecifiedTradeProduct><ram:Name>Synthetic line</ram:Name></ram:SpecifiedTradeProduct>
      <ram:SpecifiedLineTradeSettlement>
        <ram:ApplicableTradeTax>
          <ram:CategoryCode>{line.category}</ram:CategoryCode>
          <ram:RateApplicablePercent>{line.rate}</ram:RateApplicablePercent>
        </ram:ApplicableTradeTax>
        <ram:SpecifiedTradeSettlementLineMonetarySummation>
          <ram:LineTotalAmount>{line.net}</ram:LineTotalAmount>
        </ram:SpecifiedTradeSettlementLineMonetarySummation>
      </ram:SpecifiedLineTradeSettlement>
    </ram:IncludedSupplyChainTradeLineItem>
    <ram:ApplicableHeaderTradeAgreement>
      <ram:SellerTradeParty>
        <ram:Name>Synthetic Seller</ram:Name>
        <ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">{SELLER_VAT_ID}</ram:ID></ram:SpecifiedTaxRegistration>
      </ram:SellerTradeParty>
      <ram:BuyerTradeParty><ram:Name>Synthetic Buyer</ram:Name></ram:BuyerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>
      <ram:SpecifiedTradeSettlementPaymentMeans><ram:TypeCode>10</ram:TypeCode></ram:SpecifiedTradeSettlementPaymentMeans>
      <ram:ApplicableTradeTax>
        <ram:CalculatedAmount>{tax:.2f}</ram:CalculatedAmount><ram:TypeCode>VAT</ram:TypeCode>
        <ram:BasisAmount>{net:.2f}</ram:BasisAmount><ram:CategoryCode>{line.category}</ram:CategoryCode>
        <ram:RateApplicablePercent>{line.rate}</ram:RateApplicablePercent>
      </ram:ApplicableTradeTax>
{discount}      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:LineTotalAmount>{net:.2f}</ram:LineTotalAmount>
        <ram:TaxBasisTotalAmount>{net:.2f}</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount currencyID="EUR">{tax:.2f}</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>{gross:.2f}</ram:GrandTotalAmount>
        <ram:DuePayableAmount>{gross:.2f}</ram:DuePayableAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>
""".encode()


def make_hybrid(case: Case) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=250, height=100)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        }
    )
    visible = ContentStream(None, writer)
    visible.set_data(b"BT /F1 12 Tf 12 70 Td (SYNTHETIC TOTAL EUR 999.00) Tj ET")
    page.replace_contents(visible)
    writer.add_attachment("factur-x.xml", make_cii(case))
    with BytesIO() as output:
        writer.write(output)
        return output.getvalue()


def generated_files() -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    manifest: list[dict[str, object]] = []
    format_by_kind = {
        "ubl": "xrechnung_ubl",
        "cii": "xrechnung_cii",
        "hybrid": "zugferd",
    }
    for case in CASES:
        if case.kind == "hybrid":
            filename, payload = f"{case.id}.pdf", make_hybrid(case)
        elif case.kind == "cii":
            filename, payload = f"{case.id}.xml", make_cii(case)
        else:
            filename, payload = f"{case.id}.xml", make_ubl(case)
        files[filename] = payload
        manifest.append(
            {
                "id": case.id,
                "file": filename,
                "sha256": sha256(payload).hexdigest(),
                "format": format_by_kind[case.kind],
                "disposition": case.disposition,
                "expected_findings": case.findings,
                "expected": {
                    "invoice_id": f"SYN-{case.id}",
                    "currency": "EUR",
                    **case.expected,
                },
                "expected_evidence": case.evidence,
            }
        )
    files["manifest.json"] = (
        dumps({"schema_version": 1, "origin": "synthetic", "cases": manifest}, indent=2)
        + "\n"
    ).encode()
    return files


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Verify without writing files."
    )
    args = parser.parse_args()
    for filename, payload in generated_files().items():
        target = ROOT / filename
        if args.check:
            if not target.is_file() or target.read_bytes() != payload:
                raise SystemExit(f"Fixture does not match generator: {filename}")
        else:
            target.write_bytes(payload)


if __name__ == "__main__":
    main()
