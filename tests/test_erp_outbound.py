from decimal import Decimal
from pathlib import Path

import pytest

from erechnung_ai.outbound.erp import ErpError, ErpProfile, map_erp

ROOT = Path(__file__).resolve().parents[1] / "samples/m3"
PROFILE = ROOT / "erp-profile.json"
CSV = ROOT / "outbound.csv"


def test_fictional_erp_golden_includes_mixed_rates_allowance_and_rounding() -> None:
    profile = ErpProfile.model_validate_json(PROFILE.read_bytes())
    first, second = map_erp(CSV.read_bytes(), profile)
    assert first.rows == (2, 3)
    assert first.invoice.totals.gross == Decimal("160.60")
    assert first.invoice.totals.allowances == Decimal("10.00")
    assert [(tax.rate, tax.taxable, tax.amount) for tax in first.invoice.taxes] == [
        (Decimal(7), Decimal("50.00"), Decimal("3.50")),
        (Decimal(19), Decimal("90.00"), Decimal("17.10")),
    ]
    assert second.invoice.lines[0].net == Decimal("1.01")
    assert second.invoice.totals.gross == Decimal("1.20")
    assert map_erp(CSV.read_bytes(), profile) == (first, second)


@pytest.mark.parametrize(
    ("before", "after", "row", "field"),
    [
        (b"50.00;7;", b"NaN;7;", 3, "unit_price"),
        (
            b"GmbH;Beispielweg 5;20095;Hamburg;2;",
            b"GmbH;Beispielweg 5;20095;Hamburg;1;",
            3,
            "line_id",
        ),
        (
            b"2026-03-24;EUR;2026-03-09;Beispielhandel GmbH;Beispielweg 5;20095;Hamburg;2;",
            b"2026-03-25;EUR;2026-03-09;Beispielhandel GmbH;Beispielweg 5;20095;Hamburg;2;",
            3,
            "due_date",
        ),
        (b"2026-03-24;EUR;", b"2026-03-24;USD;", 2, "currency"),
    ],
)
def test_bad_row_rejects_batch_with_redacted_row_and_field(
    before: bytes, after: bytes, row: int, field: str
) -> None:
    with pytest.raises(ErpError) as caught:
        map_erp(
            CSV.read_bytes().replace(before, after, 1),
            ErpProfile.model_validate_json(PROFILE.read_bytes()),
        )
    assert (caught.value.row, caught.value.field) == (row, field)
    assert "Beispielhandel" not in str(caught.value)


def test_versioned_column_mapping_renames_source_headers() -> None:
    raw = PROFILE.read_text().replace(
        '"columns": {}', '"columns": {"invoice_id": "Belegnr"}'
    )
    mapped = map_erp(
        CSV.read_bytes().replace(b"invoice_id;", b"Belegnr;", 1),
        ErpProfile.model_validate_json(raw),
    )
    assert mapped[0].invoice.invoice_id == "SYN-OUT-001"
