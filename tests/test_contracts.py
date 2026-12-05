from decimal import Decimal

import pytest
from pydantic import ValidationError

from erechnung_ai.models import (
    BankCheck,
    Disposition,
    DocumentFormat,
    IntakeResult,
    Invoice,
    Totals,
)


def test_invoice_schema_preserves_decimal_precision_and_missing_values() -> None:
    invoice = Invoice(totals=Totals(gross=Decimal("0.00"), net=Decimal("12.34")))
    data = invoice.model_dump(mode="json")
    assert data["schema_version"] == 1
    assert data["totals"]["gross"] == "0.00"
    assert data["totals"]["net"] == "12.34"
    assert data["totals"]["tax"] is None
    assert Invoice.model_validate_json(invoice.model_dump_json()) == invoice


def test_receipt_rejects_an_unknown_schema_version() -> None:
    result = IntakeResult(
        receipt_id="sha256:example",
        original_sha256="example",
        format=DocumentFormat.XRECHNUNG_UBL,
        disposition=Disposition.BLOCKED,
        bank_check=BankCheck(status="held"),
    )
    wire = result.model_dump()
    wire["schema_version"] = 2
    with pytest.raises(ValidationError):
        IntakeResult.model_validate(wire)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_money_is_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        Totals(gross=Decimal(value))
