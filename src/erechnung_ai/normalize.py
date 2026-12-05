"""Deterministic mapping from validated invoice XML to the intake contract."""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Final
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import ValidationError

from .models import (
    DocumentFormat,
    Evidence,
    Invoice,
    Line,
    Party,
    Payment,
    PaymentDiscount,
    Tax,
    Totals,
)

NAMESPACES: Final = {
    "ubl": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cn": "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
_CURRENCY_PREFIXES: Final = tuple(f"{{{NAMESPACES[name]}}}" for name in ("cbc", "ram"))
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_CII_DATE = re.compile(r"[0-9]{8}")
_SKONTO = re.compile(
    r"#SKONTO#TAGE=([0-9]+)#PROZENT=([0-9]+\.[0-9]{2})(?:#BASISBETRAG=(-?[0-9]+\.[0-9]{2}))?#"
)

_AGREEMENT = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement"
_SETTLEMENT = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement"
_CII_HEADER_TOTAL = f"{_SETTLEMENT}/ram:SpecifiedTradeSettlementHeaderMonetarySummation"
_CII_TERMS = f"{_SETTLEMENT}/ram:SpecifiedTradePaymentTerms"
_CII_LINE_SETTLEMENT = "ram:SpecifiedLineTradeSettlement"


class NormalizationError(ValueError):
    """Report a safe reason code without exposing invoice field values."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class _Node:
    element: Element
    path: str

    def select(self, path: str) -> tuple["_Node", ...]:
        """Resolve a fixed, namespace-aware child path and retain sibling positions."""
        nodes: tuple[_Node, ...] = (self,)
        for segment in path.split("/"):
            children: list[_Node] = []
            for node in nodes:
                siblings = node.element.findall(segment, NAMESPACES)
                for index, child in enumerate(siblings, start=1):
                    position = f"[{index}]" if len(siblings) > 1 else ""
                    children.append(_Node(child, f"{node.path}/{segment}{position}"))
            nodes = tuple(children)
        return nodes


def _text(element: Element) -> str | None:
    return (element.text or "").strip() or None


def _decimal(value: str) -> Decimal:
    # XML decimal has no exponent or non-finite form. Bound lexical input before conversion.
    if len(value) > 64 or _DECIMAL.fullmatch(value) is None:
        raise NormalizationError("INVALID_DECIMAL")
    return Decimal(value)


@dataclass
class _Read:
    evidence: dict[str, Evidence] = field(default_factory=dict)

    def candidates(self, key: str, nodes: tuple[_Node, ...]) -> str | None:
        present = [
            (value, node)
            for node in nodes
            if (value := _text(node.element)) is not None
        ]
        if not present:
            return None
        value, node = present[0]
        if any(other != value for other, _ in present):
            raise NormalizationError("AMBIGUOUS_STRUCTURED_VALUE")
        self.evidence[key] = Evidence(path=node.path)
        return value

    def text(self, key: str, root: _Node, *paths: str) -> str | None:
        for path in paths:
            value = self.candidates(key, root.select(path))
            if value is not None:
                return value
        return None

    def many(self, key: str, nodes: tuple[_Node, ...]) -> tuple[str, ...]:
        values: list[str] = []
        for node in nodes:
            value = _text(node.element)
            if value is not None:
                self.evidence[f"{key}.{len(values)}"] = Evidence(path=node.path)
                values.append(value)
        return tuple(values)

    def number(self, key: str, root: _Node, path: str) -> Decimal | None:
        value = self.text(key, root, path)
        return _decimal(value) if value is not None else None

    def day(
        self, key: str, root: _Node, path: str, *, cii: bool = False
    ) -> date | None:
        nodes = root.select(path)
        value = self.candidates(key, nodes)
        if value is None:
            return None
        if cii:
            if _CII_DATE.fullmatch(value) is None or any(
                n.element.get("format") != "102"
                for n in nodes
                if _text(n.element) is not None
            ):
                raise NormalizationError("INVALID_DATE")
            value = f"{value[:4]}-{value[4:6]}-{value[6:]}"
        if _ISO_DATE.fullmatch(value) is None:
            raise NormalizationError("INVALID_DATE")
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise NormalizationError("INVALID_DATE") from None

    def attribute(self, key: str, root: _Node, path: str, attribute: str) -> str | None:
        nodes = root.select(path)
        present = [
            (value, node) for node in nodes if (value := node.element.get(attribute))
        ]
        if not present:
            return None
        value, node = present[0]
        if any(other != value for other, _ in present):
            raise NormalizationError("AMBIGUOUS_STRUCTURED_VALUE")
        self.evidence[key] = Evidence(path=f"{node.path}/@{attribute}")
        return value

    def invoice_tax(
        self, nodes: tuple[_Node, ...], currency: str | None
    ) -> Decimal | None:
        # EN 16931 also permits a tax total in the accounting currency (BT-111).
        invoice_nodes = tuple(
            node for node in nodes if node.element.get("currencyID") == currency
        )
        if not invoice_nodes:
            invoice_nodes = tuple(
                node for node in nodes if node.element.get("currencyID") is None
            )
        value = self.candidates("totals.tax", invoice_nodes)
        return _decimal(value) if value is not None else None


def _amount_currencies(root: Element) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                value
                for element in root.iter()
                if element.tag.startswith(_CURRENCY_PREFIXES)
                and (value := element.get("currencyID"))
            }
        )
    )


def _ubl_party(read: _Read, root: _Node, key: str, path: str) -> Party:
    if len(root.select(path)) > 1:
        raise NormalizationError("AMBIGUOUS_STRUCTURED_VALUE")
    schemes = root.select(f"{path}/cac:PartyTaxScheme")
    vat_ids = tuple(
        identifier
        for scheme in schemes
        if scheme.element.findtext("cac:TaxScheme/cbc:ID", namespaces=NAMESPACES)
        == "VAT"
        for identifier in scheme.select("cbc:CompanyID")
    )
    tax_ids = tuple(
        identifier
        for scheme in schemes
        if (
            scheme_id := scheme.element.findtext(
                "cac:TaxScheme/cbc:ID", namespaces=NAMESPACES
            )
        )
        and scheme_id != "VAT"
        for identifier in scheme.select("cbc:CompanyID")
    )
    return Party(
        name=read.text(
            key + ".name",
            root,
            f"{path}/cac:PartyLegalEntity/cbc:RegistrationName",
            f"{path}/cac:PartyName/cbc:Name",
        ),
        identifier=read.text(
            key + ".identifier",
            root,
            f"{path}/cac:PartyIdentification/cbc:ID",
            f"{path}/cac:PartyLegalEntity/cbc:CompanyID",
        ),
        vat_id=read.candidates(key + ".vat_id", vat_ids),
        tax_id=read.candidates(key + ".tax_id", tax_ids),
    )


def _cii_party(read: _Read, root: _Node, key: str, paths: tuple[str, ...]) -> Party:
    parties = tuple(node for path in paths for node in root.select(path))
    if len(parties) > 1:
        raise NormalizationError("AMBIGUOUS_STRUCTURED_VALUE")
    registrations = tuple(
        n
        for party in parties
        for n in party.select("ram:SpecifiedTaxRegistration/ram:ID")
    )
    identifiers = tuple(n for party in parties for n in party.select("ram:ID"))
    if not any(_text(node.element) is not None for node in identifiers):
        identifiers = tuple(
            n for party in parties for n in party.select("ram:GlobalID")
        )
    if not any(_text(node.element) is not None for node in identifiers):
        identifiers = tuple(
            n
            for party in parties
            for n in party.select("ram:SpecifiedLegalOrganization/ram:ID")
        )
    return Party(
        name=read.candidates(
            key + ".name",
            tuple(n for party in parties for n in party.select("ram:Name")),
        ),
        identifier=read.candidates(key + ".identifier", identifiers),
        vat_id=read.candidates(
            key + ".vat_id",
            tuple(n for n in registrations if n.element.get("schemeID") == "VA"),
        ),
        tax_id=read.candidates(
            key + ".tax_id",
            tuple(n for n in registrations if n.element.get("schemeID") == "FC"),
        ),
    )


def _payments(
    read: _Read,
    methods: tuple[_Node, ...],
    means_path: str,
    account_group: str,
    *account_paths: str,
) -> tuple[Payment, ...]:
    payments: list[Payment] = []
    for method in methods:
        accounts = method.select(account_group)
        # Keep a method without an account so policy can distinguish cash from missing IBAN.
        if not accounts:
            flag = read.text(f"payments.{len(payments)}.means_code", method, means_path)
            payments.append(Payment(means_code=flag))
            continue
        for account in accounts:
            key = f"payments.{len(payments)}"
            payments.append(
                Payment(
                    means_code=read.text(f"{key}.means_code", method, means_path),
                    account_id=read.text(f"{key}.account_id", account, *account_paths),
                )
            )
    return tuple(payments)


def _skonto_terms(
    read: _Read,
    notes: tuple[_Node, ...],
    structured_discounts: tuple[_Node, ...] = (),
) -> tuple[PaymentDiscount, ...]:
    discounts: list[PaymentDiscount] = []
    for node in structured_discounts:
        key = f"discounts.{len(discounts)}"
        discounts.append(
            PaymentDiscount(
                basis_amount=read.number(
                    f"{key}.basis_amount", node, "ram:BasisAmount"
                ),
                percent=read.number(f"{key}.percent", node, "ram:CalculationPercent"),
                basis_date=read.day(
                    f"{key}.basis_date",
                    node,
                    "ram:BasisDateTime/udt:DateTimeString",
                    cii=True,
                ),
                basis_period=read.number(
                    f"{key}.basis_period", node, "ram:BasisPeriodMeasure"
                ),
                basis_period_unit=read.attribute(
                    f"{key}.basis_period_unit",
                    node,
                    "ram:BasisPeriodMeasure",
                    "unitCode",
                ),
            )
        )
    for note in notes:
        for line in (note.element.text or "").splitlines():
            match = _SKONTO.fullmatch(line)
            if match is None:
                continue
            days, percent, base = match.groups()
            key = f"discounts.{len(discounts)}"
            discounts.append(
                PaymentDiscount(
                    basis_amount=_decimal(base) if base is not None else None,
                    percent=_decimal(percent),
                    basis_period=_decimal(days),
                    basis_period_unit="DAY",
                )
            )
            for field_name in ("percent", "basis_period", "basis_period_unit"):
                read.evidence[f"{key}.{field_name}"] = Evidence(path=note.path)
            if base is not None:
                read.evidence[f"{key}.basis_amount"] = Evidence(path=note.path)
    return tuple(discounts)


def _ubl_line(read: _Read, line: _Node, index: int, quantity: str) -> Line:
    key = f"lines.{index}"
    return Line(
        id=read.text(f"{key}.id", line, "cbc:ID"),
        name=read.text(f"{key}.name", line, "cac:Item/cbc:Name"),
        quantity=read.number(f"{key}.quantity", line, quantity),
        unit=read.attribute(f"{key}.unit", line, quantity, "unitCode"),
        unit_price=read.number(f"{key}.unit_price", line, "cac:Price/cbc:PriceAmount"),
        price_base_quantity=read.number(
            f"{key}.price_base_quantity", line, "cac:Price/cbc:BaseQuantity"
        ),
        net=read.number(f"{key}.net", line, "cbc:LineExtensionAmount"),
        tax_category=read.text(
            f"{key}.tax_category", line, "cac:Item/cac:ClassifiedTaxCategory/cbc:ID"
        ),
        tax_rate=read.number(
            f"{key}.tax_rate", line, "cac:Item/cac:ClassifiedTaxCategory/cbc:Percent"
        ),
    )


def _cii_line(read: _Read, line: _Node, index: int) -> Line:
    key = f"lines.{index}"
    quantity = "ram:SpecifiedLineTradeDelivery/ram:BilledQuantity"
    price = "ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice"
    return Line(
        id=read.text(
            f"{key}.id", line, "ram:AssociatedDocumentLineDocument/ram:LineID"
        ),
        name=read.text(f"{key}.name", line, "ram:SpecifiedTradeProduct/ram:Name"),
        quantity=read.number(f"{key}.quantity", line, quantity),
        unit=read.attribute(f"{key}.unit", line, quantity, "unitCode"),
        unit_price=read.number(f"{key}.unit_price", line, f"{price}/ram:ChargeAmount"),
        price_base_quantity=read.number(
            f"{key}.price_base_quantity", line, f"{price}/ram:BasisQuantity"
        ),
        net=read.number(
            f"{key}.net",
            line,
            f"{_CII_LINE_SETTLEMENT}/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount",
        ),
        tax_category=read.text(
            f"{key}.tax_category",
            line,
            f"{_CII_LINE_SETTLEMENT}/ram:ApplicableTradeTax/ram:CategoryCode",
        ),
        tax_rate=read.number(
            f"{key}.tax_rate",
            line,
            f"{_CII_LINE_SETTLEMENT}/ram:ApplicableTradeTax/ram:RateApplicablePercent",
        ),
    )


def _ubl_tax(read: _Read, tax: _Node, index: int) -> Tax:
    key = f"taxes.{index}"
    return Tax(
        category=read.text(f"{key}.category", tax, "cac:TaxCategory/cbc:ID"),
        rate=read.number(f"{key}.rate", tax, "cac:TaxCategory/cbc:Percent"),
        taxable=read.number(f"{key}.taxable", tax, "cbc:TaxableAmount"),
        amount=read.number(f"{key}.amount", tax, "cbc:TaxAmount"),
    )


def _cii_tax(read: _Read, tax: _Node, index: int) -> Tax:
    key = f"taxes.{index}"
    return Tax(
        category=read.text(f"{key}.category", tax, "ram:CategoryCode"),
        rate=read.number(f"{key}.rate", tax, "ram:RateApplicablePercent"),
        taxable=read.number(f"{key}.taxable", tax, "ram:BasisAmount"),
        amount=read.number(f"{key}.amount", tax, "ram:CalculatedAmount"),
    )


def _ubl_invoice(root: _Node, credit_note: bool) -> Invoice:
    read = _Read()
    header_total = "cac:LegalMonetaryTotal"
    currency = read.text("currency", root, "cbc:DocumentCurrencyCode")
    line_name = "cac:CreditNoteLine" if credit_note else "cac:InvoiceLine"
    quantity = "cbc:CreditedQuantity" if credit_note else "cbc:InvoicedQuantity"
    notes = root.select("cac:PaymentTerms/cbc:Note")

    return Invoice(
        invoice_id=read.text("invoice_id", root, "cbc:ID"),
        issue_date=read.day("issue_date", root, "cbc:IssueDate"),
        due_date=read.day("due_date", root, "cbc:DueDate"),
        document_type=read.text(
            "document_type",
            root,
            "cbc:CreditNoteTypeCode" if credit_note else "cbc:InvoiceTypeCode",
        ),
        currency=currency,
        tax_currency=read.text("tax_currency", root, "cbc:TaxCurrencyCode"),
        seller=_ubl_party(
            read, root, "seller", "cac:AccountingSupplierParty/cac:Party"
        ),
        buyer=_ubl_party(read, root, "buyer", "cac:AccountingCustomerParty/cac:Party"),
        payee=_ubl_party(read, root, "payee", "cac:PayeeParty")
        if root.select("cac:PayeeParty")
        else None,
        totals=Totals(
            line_net=read.number(
                "totals.line_net", root, f"{header_total}/cbc:LineExtensionAmount"
            ),
            allowances=read.number(
                "totals.allowances", root, f"{header_total}/cbc:AllowanceTotalAmount"
            ),
            charges=read.number(
                "totals.charges", root, f"{header_total}/cbc:ChargeTotalAmount"
            ),
            net=read.number(
                "totals.net", root, f"{header_total}/cbc:TaxExclusiveAmount"
            ),
            tax=read.invoice_tax(root.select("cac:TaxTotal/cbc:TaxAmount"), currency),
            gross=read.number(
                "totals.gross", root, f"{header_total}/cbc:TaxInclusiveAmount"
            ),
            prepaid=read.number(
                "totals.prepaid", root, f"{header_total}/cbc:PrepaidAmount"
            ),
            rounding=read.number(
                "totals.rounding", root, f"{header_total}/cbc:PayableRoundingAmount"
            ),
            payable=read.number(
                "totals.payable", root, f"{header_total}/cbc:PayableAmount"
            ),
        ),
        lines=tuple(
            _ubl_line(read, line, index, quantity)
            for index, line in enumerate(root.select(line_name))
        ),
        taxes=tuple(
            _ubl_tax(read, tax, i)
            for i, tax in enumerate(root.select("cac:TaxTotal/cac:TaxSubtotal"))
        ),
        payments=_payments(
            read,
            root.select("cac:PaymentMeans"),
            "cbc:PaymentMeansCode",
            "cac:PayeeFinancialAccount",
            "cbc:ID",
        ),
        discounts=_skonto_terms(read, notes),
        payment_terms=read.many("payment_terms", notes),
        preceding_invoice_ids=read.many(
            "preceding_invoice_ids",
            root.select("cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID"),
        ),
        amount_currencies=_amount_currencies(root.element),
        evidence=read.evidence,
    )


def _cii_invoice(root: _Node) -> Invoice:
    read = _Read()
    document = "rsm:ExchangedDocument"
    currency = read.text("currency", root, f"{_SETTLEMENT}/ram:InvoiceCurrencyCode")
    notes = root.select(f"{_CII_TERMS}/ram:Description")
    payee_paths = (
        f"{_SETTLEMENT}/ram:PayeeTradeParty",
        f"{_CII_TERMS}/ram:PayeeTradeParty",
    )

    return Invoice(
        invoice_id=read.text("invoice_id", root, f"{document}/ram:ID"),
        issue_date=read.day(
            "issue_date",
            root,
            f"{document}/ram:IssueDateTime/udt:DateTimeString",
            cii=True,
        ),
        due_date=read.day(
            "due_date",
            root,
            f"{_CII_TERMS}/ram:DueDateDateTime/udt:DateTimeString",
            cii=True,
        ),
        document_type=read.text("document_type", root, f"{document}/ram:TypeCode"),
        currency=currency,
        tax_currency=read.text(
            "tax_currency", root, f"{_SETTLEMENT}/ram:TaxCurrencyCode"
        ),
        seller=_cii_party(
            read, root, "seller", (f"{_AGREEMENT}/ram:SellerTradeParty",)
        ),
        buyer=_cii_party(read, root, "buyer", (f"{_AGREEMENT}/ram:BuyerTradeParty",)),
        payee=_cii_party(read, root, "payee", payee_paths)
        if any(root.select(path) for path in payee_paths)
        else None,
        totals=Totals(
            line_net=read.number(
                "totals.line_net", root, f"{_CII_HEADER_TOTAL}/ram:LineTotalAmount"
            ),
            allowances=read.number(
                "totals.allowances",
                root,
                f"{_CII_HEADER_TOTAL}/ram:AllowanceTotalAmount",
            ),
            charges=read.number(
                "totals.charges", root, f"{_CII_HEADER_TOTAL}/ram:ChargeTotalAmount"
            ),
            net=read.number(
                "totals.net", root, f"{_CII_HEADER_TOTAL}/ram:TaxBasisTotalAmount"
            ),
            tax=read.invoice_tax(
                root.select(f"{_CII_HEADER_TOTAL}/ram:TaxTotalAmount"), currency
            ),
            gross=read.number(
                "totals.gross", root, f"{_CII_HEADER_TOTAL}/ram:GrandTotalAmount"
            ),
            prepaid=read.number(
                "totals.prepaid", root, f"{_CII_HEADER_TOTAL}/ram:TotalPrepaidAmount"
            ),
            rounding=read.number(
                "totals.rounding", root, f"{_CII_HEADER_TOTAL}/ram:RoundingAmount"
            ),
            payable=read.number(
                "totals.payable", root, f"{_CII_HEADER_TOTAL}/ram:DuePayableAmount"
            ),
        ),
        lines=tuple(
            _cii_line(read, line, index)
            for index, line in enumerate(
                root.select(
                    "rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem"
                )
            )
        ),
        taxes=tuple(
            _cii_tax(read, tax, i)
            for i, tax in enumerate(
                root.select(f"{_SETTLEMENT}/ram:ApplicableTradeTax")
            )
        ),
        payments=_payments(
            read,
            root.select(f"{_SETTLEMENT}/ram:SpecifiedTradeSettlementPaymentMeans"),
            "ram:TypeCode",
            "ram:PayeePartyCreditorFinancialAccount",
            "ram:IBANID",
            "ram:ProprietaryID",
        ),
        discounts=_skonto_terms(
            read,
            notes,
            root.select(f"{_CII_TERMS}/ram:ApplicableTradePaymentDiscountTerms"),
        ),
        payment_terms=read.many("payment_terms", notes),
        preceding_invoice_ids=read.many(
            "preceding_invoice_ids",
            root.select(
                f"{_SETTLEMENT}/ram:InvoiceReferencedDocument/ram:IssuerAssignedID"
            ),
        ),
        amount_currencies=_amount_currencies(root.element),
        evidence=read.evidence,
    )


def normalize(format: DocumentFormat, payload: bytes) -> Invoice:
    """Map original UBL/CII XML bytes. The caller supplies embedded XML for a hybrid."""
    try:
        root = fromstring(payload, forbid_dtd=True)
    except (ParseError, DefusedXmlException, LookupError, ValueError):
        raise NormalizationError("MALFORMED_XML") from None

    try:
        if format == DocumentFormat.XRECHNUNG_UBL:
            if root.tag == f"{{{NAMESPACES['ubl']}}}Invoice":
                return _ubl_invoice(_Node(root, "/ubl:Invoice"), credit_note=False)
            if root.tag == f"{{{NAMESPACES['cn']}}}CreditNote":
                return _ubl_invoice(_Node(root, "/cn:CreditNote"), credit_note=True)
        if format in (DocumentFormat.XRECHNUNG_CII, DocumentFormat.ZUGFERD):
            if root.tag == f"{{{NAMESPACES['rsm']}}}CrossIndustryInvoice":
                return _cii_invoice(_Node(root, "/rsm:CrossIndustryInvoice"))
    except ValidationError:
        raise NormalizationError("INVALID_STRUCTURED_VALUE") from None

    raise NormalizationError("DOCUMENT_FORMAT_MISMATCH")
