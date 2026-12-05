from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erechnung_ai.models import Invoice, Line, Party, Tax, Totals
from erechnung_ai.policy import business_key, check_invoice, normalize_iban, valid_iban


def sample_invoice() -> Invoice:
    return Invoice(
        invoice_id="M1-2026-001",
        issue_date=date(2026, 12, 5),
        document_type="380",
        currency="EUR",
        seller=Party(vat_id="DE 123456789"),
        buyer=Party(name="Example recipient"),
        lines=(
            Line(net=Decimal("100"), tax_category="S", tax_rate=Decimal("19")),
            Line(net=Decimal("60"), tax_category="S", tax_rate=Decimal("7")),
        ),
        taxes=(
            Tax(
                category="S",
                rate=Decimal("19"),
                taxable=Decimal("110"),
                amount=Decimal("20.90"),
            ),
            Tax(
                category="S",
                rate=Decimal("7"),
                taxable=Decimal("60"),
                amount=Decimal("4.20"),
            ),
        ),
        totals=Totals(
            line_net=Decimal("160"),
            allowances=Decimal("10"),
            charges=Decimal("20"),
            net=Decimal("170"),
            tax=Decimal("25.10"),
            gross=Decimal("195.10"),
            prepaid=Decimal("5"),
            rounding=Decimal("0.01"),
            payable=Decimal("190.11"),
        ),
    )


@dataclass(frozen=True)
class BrokenTotal:
    field: str
    replacement: Decimal
    reason: str


def test_reconcile_mixed_vat_allowances_charges_and_prepayment() -> None:
    assert [finding.code for finding in check_invoice(sample_invoice())] == [
        "SMALL_INVOICE_CANDIDATE"
    ]


def test_inconsistent_amounts_produce_actionable_codes() -> None:
    updates = (
        BrokenTotal("line_net", Decimal("160.04"), "LINE_SUM_MISMATCH"),
        BrokenTotal("net", Decimal("170.04"), "NET_TOTAL_MISMATCH"),
        BrokenTotal("gross", Decimal("195.14"), "GROSS_TOTAL_MISMATCH"),
        BrokenTotal("tax", Decimal("25.14"), "TAX_AMOUNT_SUM_MISMATCH"),
        BrokenTotal("payable", Decimal("190.14"), "PAYABLE_TOTAL_MISMATCH"),
    )
    invoice = sample_invoice()
    for change in updates:
        totals = invoice.totals.model_copy(update={change.field: change.replacement})
        altered = invoice.model_copy(update={"totals": totals})
        errors = {
            finding.code: finding.field
            for finding in check_invoice(altered)
            if finding.severity == "error"
        }
        assert errors[change.reason] == f"totals.{change.field}"


def test_missing_values_are_distinct_from_zero() -> None:
    invoice = sample_invoice()
    assert invoice.totals.prepaid is not None
    assert Totals(prepaid=Decimal("0")).model_dump(mode="json")["prepaid"] == "0"
    assert Totals().model_dump(mode="json")["prepaid"] is None
    missing = invoice.model_copy(update={"totals": Totals(), "taxes": ()})
    assert {item.code for item in check_invoice(missing)} >= {
        "MISSING_INVOICE_TOTALS",
        "MISSING_TAX_BREAKDOWN",
    }


def test_duplicate_candidate_is_per_supplier_and_document_family() -> None:
    invoice = sample_invoice()
    re_rendered = invoice.model_copy(update={"invoice_id": "m1-2026-001"})
    correction = invoice.model_copy(update={"document_type": "384"})
    unknown_seller = invoice.model_copy(update={"seller": Party(name="Only a name")})
    assert business_key(invoice) == business_key(re_rendered)
    assert business_key(invoice) != business_key(correction)
    assert business_key(unknown_seller) is None


def test_iban_format_and_checksum() -> None:
    assert normalize_iban("de79 0000 0000 1234 5678 90") == "DE79000000001234567890"
    assert valid_iban("de79 0000 0000 1234 5678 90")
    assert not valid_iban("DE78000000001234567890")
    assert not valid_iban("DE79not-an-iban")
