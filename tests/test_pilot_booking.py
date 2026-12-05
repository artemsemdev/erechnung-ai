from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from erechnung_ai.models import Invoice, Party, Tax
from erechnung_ai.pilot.booking import BookingMapping, BookingOverride, propose_booking

ROOT = Path(__file__).resolve().parents[1]


def mapping(chart: str = "skr03") -> BookingMapping:
    return BookingMapping.model_validate_json(
        (ROOT / f"samples/m2/booking-{chart}.json").read_bytes()
    )


def invoice(supplier: str = "DE000000001", rate: str = "19") -> Invoice:
    return Invoice(
        document_type="380",
        currency="EUR",
        seller=Party(vat_id=supplier),
        taxes=(Tax(category="S", rate=Decimal(rate)),),
    )


def test_synthetic_charts_resolve_explicit_rule_with_evidence() -> None:
    cfg = mapping()
    left = propose_booking(invoice(), cfg)
    right = propose_booking(invoice(), cfg)
    other_chart = propose_booking(invoice("DE000000002"), mapping("skr04"))
    assert left == right
    assert left.status == "suggested" and left.rule_id == "synthetic-office-standard"
    assert left.assignment is not None and left.assignment.account == "9901"
    assert (
        other_chart.assignment is not None and other_chart.assignment.account == "8891"
    )
    assert left.supplier_key == "vat:DE000000001"
    assert left.mapping_revision == cfg.revision and len(left.mapping_sha256) == 64


def test_unknown_identity_or_complex_tax_abstains() -> None:
    cfg = mapping()
    assert propose_booking(invoice("DE000000003"), cfg).reason == "MAPPING_NOT_FOUND"
    assert propose_booking(invoice(rate="0"), cfg).reason == "TAX_REVIEW_REQUIRED"
    mixed = invoice().model_copy(
        update={
            "taxes": (
                Tax(category="S", rate=Decimal(19)),
                Tax(category="S", rate=Decimal(7)),
            )
        }
    )
    assert propose_booking(mixed, cfg).assignment is None
    assert (
        propose_booking(
            invoice().model_copy(update={"currency": "CHF"}), cfg
        ).assignment
        is None
    )


def test_explicit_alias_is_eligible_only_when_identity_is_absent() -> None:
    cfg = mapping()
    known = invoice().model_copy(update={"seller": Party(name="Musterwerk Bürobedarf")})
    wrong = invoice().model_copy(
        update={"seller": Party(name="Musterwerk Bürobedarf", vat_id="DE000000099")}
    )
    assert propose_booking(known, cfg).reason == "EXPLICIT_SUPPLIER_ALIAS"
    assert propose_booking(wrong, cfg).assignment is None


def test_override_is_an_allowed_choice_with_review_reason() -> None:
    cfg = mapping()
    request = BookingOverride(
        option_id="service", reason="Verified service classification"
    )
    result = propose_booking(invoice(), cfg, request)
    assert result.status == "overridden" and result.assignment is not None
    assert (
        result.assignment.account == "9902" and result.override_reason == request.reason
    )
    forbidden = BookingOverride(option_id="outside", reason="Requested new account")
    assert propose_booking(invoice(), cfg, forbidden).reason == "OVERRIDE_NOT_ALLOWED"
    with pytest.raises(ValidationError):
        BookingOverride(option_id="service", reason=" ")
