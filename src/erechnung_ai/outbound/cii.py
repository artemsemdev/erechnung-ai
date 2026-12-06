"""Encode the supported outbound invoice subset as EN16931 CII."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from xml.etree.ElementTree import Element, ElementTree, SubElement

from ..models import Party
from ..validators import EN16931_PROFILE
from .erp import Address, OutboundInvoice


def _add(
    parent: Element,
    tag: str,
    value: str | Decimal | int | None = None,
    **attributes: str,
) -> Element:
    element = SubElement(parent, tag, attributes)
    if isinstance(value, Decimal):
        element.text = format(value, "f")
    elif value is not None:
        element.text = str(value)
    return element


def _date(parent: Element, tag: str, day: date | None) -> None:
    if day is not None:
        _add(
            _add(parent, tag),
            "udt:DateTimeString",
            day.strftime("%Y%m%d"),
            format="102",
        )


def _party(parent: Element, tag: str, party: Party, address: Address) -> None:
    node = _add(parent, tag)
    _add(node, "ram:Name", party.name)
    postal = _add(node, "ram:PostalTradeAddress")
    _add(postal, "ram:PostcodeCode", address.postcode)
    _add(postal, "ram:LineOne", address.street)
    _add(postal, "ram:CityName", address.city)
    _add(postal, "ram:CountryID", address.country)
    if party.vat_id:
        _add(
            _add(node, "ram:SpecifiedTaxRegistration"),
            "ram:ID",
            party.vat_id,
            schemeID="VA",
        )


def _vat(
    node: Element,
    category: str | None,
    rate: Decimal | int | None,
    *,
    base: Decimal | None = None,
) -> None:
    _add(node, "ram:TypeCode", "VAT")
    if base is not None:
        _add(node, "ram:BasisAmount", base)
    _add(node, "ram:CategoryCode", category)
    _add(node, "ram:RateApplicablePercent", rate)


def render_cii(source: OutboundInvoice) -> bytes:
    invoice = source.invoice
    root = Element(
        "rsm:CrossIndustryInvoice",
        {
            "xmlns:rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
            "xmlns:ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
            "xmlns:udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
        },
    )
    context = _add(root, "rsm:ExchangedDocumentContext")
    _add(
        _add(context, "ram:GuidelineSpecifiedDocumentContextParameter"),
        "ram:ID",
        EN16931_PROFILE,
    )
    document = _add(root, "rsm:ExchangedDocument")
    _add(document, "ram:ID", invoice.invoice_id)
    _add(document, "ram:TypeCode", invoice.document_type)
    _date(document, "ram:IssueDateTime", invoice.issue_date)
    transaction = _add(root, "rsm:SupplyChainTradeTransaction")
    for line in invoice.lines:
        item = _add(transaction, "ram:IncludedSupplyChainTradeLineItem")
        _add(_add(item, "ram:AssociatedDocumentLineDocument"), "ram:LineID", line.id)
        _add(_add(item, "ram:SpecifiedTradeProduct"), "ram:Name", line.name)
        pricing = _add(
            _add(item, "ram:SpecifiedLineTradeAgreement"),
            "ram:NetPriceProductTradePrice",
        )
        _add(pricing, "ram:ChargeAmount", line.unit_price)
        _add(pricing, "ram:BasisQuantity", line.price_base_quantity, unitCode="C62")
        _add(
            _add(item, "ram:SpecifiedLineTradeDelivery"),
            "ram:BilledQuantity",
            line.quantity,
            unitCode="C62",
        )
        settlement = _add(item, "ram:SpecifiedLineTradeSettlement")
        _vat(
            _add(settlement, "ram:ApplicableTradeTax"), line.tax_category, line.tax_rate
        )
        _add(
            _add(settlement, "ram:SpecifiedTradeSettlementLineMonetarySummation"),
            "ram:LineTotalAmount",
            line.net,
        )
    agreement = _add(transaction, "ram:ApplicableHeaderTradeAgreement")
    _party(agreement, "ram:SellerTradeParty", invoice.seller, source.seller_address)
    _party(agreement, "ram:BuyerTradeParty", invoice.buyer, source.buyer_address)
    delivery = _add(transaction, "ram:ApplicableHeaderTradeDelivery")
    _date(
        _add(delivery, "ram:ActualDeliverySupplyChainEvent"),
        "ram:OccurrenceDateTime",
        source.delivery_date,
    )
    settlement = _add(transaction, "ram:ApplicableHeaderTradeSettlement")
    _add(settlement, "ram:InvoiceCurrencyCode", invoice.currency)
    for payment in invoice.payments:
        means = _add(settlement, "ram:SpecifiedTradeSettlementPaymentMeans")
        _add(means, "ram:TypeCode", payment.means_code)
        _add(
            _add(means, "ram:PayeePartyCreditorFinancialAccount"),
            "ram:IBANID",
            payment.account_id,
        )
    for tax in invoice.taxes:
        node = _add(settlement, "ram:ApplicableTradeTax")
        _add(node, "ram:CalculatedAmount", tax.amount)
        _vat(node, tax.category, tax.rate, base=tax.taxable)
    amounts = invoice.totals
    if source.allowance_rate is not None:
        allowance = _add(settlement, "ram:SpecifiedTradeAllowanceCharge")
        _add(_add(allowance, "ram:ChargeIndicator"), "udt:Indicator", "false")
        _add(allowance, "ram:ActualAmount", amounts.allowances)
        _add(allowance, "ram:ReasonCode", "95")
        _add(allowance, "ram:Reason", "Nachlass")
        _vat(_add(allowance, "ram:CategoryTradeTax"), "S", source.allowance_rate)
    _date(
        _add(settlement, "ram:SpecifiedTradePaymentTerms"),
        "ram:DueDateDateTime",
        invoice.due_date,
    )
    totals = _add(settlement, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    for tag, value in (
        ("LineTotalAmount", amounts.line_net),
        ("ChargeTotalAmount", amounts.charges),
        ("AllowanceTotalAmount", amounts.allowances),
        ("TaxBasisTotalAmount", amounts.net),
    ):
        _add(totals, f"ram:{tag}", value)
    _add(totals, "ram:TaxTotalAmount", amounts.tax, currencyID="EUR")
    _add(totals, "ram:GrandTotalAmount", amounts.gross)
    _add(totals, "ram:DuePayableAmount", amounts.payable)
    with BytesIO() as output:
        ElementTree(root).write(output, encoding="utf-8", xml_declaration=True)
        return output.getvalue()
