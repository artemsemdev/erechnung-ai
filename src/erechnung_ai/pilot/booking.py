"""Deterministic booking proposals from an explicit company mapping."""

import json
from decimal import Decimal
from hashlib import sha256
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from ..models import Amount, Contract, Invoice
from ..policy import supplier_identity


def _name(value: str) -> str:
    return " ".join(value.casefold().split())


class Assignment(Contract):
    id: str = Field(pattern=r"^[0-9A-Za-z._-]{1,48}$")
    account: str = Field(pattern=r"^[0-9]{4,8}$")
    contra_account: str = Field(pattern=r"^[0-9]{4,8}$")
    tax_key: str = Field(pattern=r"^[0-9]{1,4}$")
    cost_center: str | None = Field(default=None, pattern=r"^[0-9A-Za-z._-]{1,8}$")


class BookingRule(Contract):
    id: str = Field(pattern=r"^[0-9A-Za-z._-]{1,64}$")
    supplier_key: str = Field(pattern=r"^(?:vat:DE[0-9]{9}|tax:[0-9]{10,13})$")
    supplier_alias: str | None = Field(default=None, min_length=1, max_length=120)
    vat_rate: Amount
    primary: Assignment
    alternatives: tuple[Assignment, ...] = Field(default=(), max_length=12)

    @model_validator(mode="after")
    def unique_options(self) -> Self:
        options = (self.primary, *self.alternatives)
        if len({option.id for option in options}) != len(options):
            raise ValueError(
                "Booking options must have unique identifiers within a rule."
            )
        if self.vat_rate not in (7, 19):
            raise ValueError("The pilot supports 7% and 19% single-rate booking rules.")
        if self.supplier_alias is not None and not _name(self.supplier_alias):
            raise ValueError("A configured supplier alias cannot be blank.")
        return self


class BookingMapping(Contract):
    schema_version: Literal[1] = 1
    revision: str = Field(pattern=r"^[0-9A-Za-z._-]{1,64}$")
    chart: Literal["SKR03", "SKR04"]
    rules: tuple[BookingRule, ...] = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def unambiguous_lookup(self) -> Self:
        keys = {(rule.supplier_key, rule.vat_rate) for rule in self.rules}
        aliases = [
            (_name(rule.supplier_alias), rule.vat_rate)
            for rule in self.rules
            if rule.supplier_alias is not None
        ]
        if len(keys) != len(self.rules) or len({rule.id for rule in self.rules}) != len(
            self.rules
        ):
            raise ValueError(
                "Each supplier and tax rate must have one rule and unique rule identifier."
            )
        if len(set(aliases)) != len(aliases):
            raise ValueError("An alias and tax rate must identify one rule.")
        return self

    def digest(self) -> str:
        content = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        )
        return sha256(content.encode()).hexdigest()


class BookingOverride(Contract):
    option_id: str = Field(pattern=r"^[0-9A-Za-z._-]{1,48}$")
    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class BookingProposal(Contract):
    schema_version: Literal[1] = 1
    chart: Literal["SKR03", "SKR04"]
    mapping_revision: str
    mapping_sha256: str
    status: Literal["suggested", "overridden", "needs_review"] = "needs_review"
    reason: str
    rule_id: str | None = None
    supplier_key: str | None = None
    tax_rate: Amount | None = None
    assignment: Assignment | None = None
    override_reason: str | None = None


def _find_rule(
    invoice: Invoice, mapping: BookingMapping, rate: Decimal
) -> tuple[BookingRule | None, str]:
    supplier = supplier_identity(invoice.seller)
    if supplier:
        return next(
            (
                r
                for r in mapping.rules
                if r.supplier_key == supplier and r.vat_rate == rate
            ),
            None,
        ), "EXPLICIT_SUPPLIER_RULE"
    if invoice.seller.vat_id or invoice.seller.tax_id or not invoice.seller.name:
        return None, "SUPPLIER_IDENTITY_REVIEW"
    name = _name(invoice.seller.name)
    alias = next(
        (
            r
            for r in mapping.rules
            if r.supplier_alias
            and _name(r.supplier_alias) == name
            and r.vat_rate == rate
        ),
        None,
    )
    return alias, "EXPLICIT_SUPPLIER_ALIAS"


def propose_booking(
    invoice: Invoice,
    mapping: BookingMapping,
    override: BookingOverride | None = None,
) -> BookingProposal:
    result = BookingProposal(
        chart=mapping.chart,
        mapping_revision=mapping.revision,
        mapping_sha256=mapping.digest(),
        reason="BOOKING_SCOPE_REVIEW",
        supplier_key=supplier_identity(invoice.seller),
    )
    if invoice.currency != "EUR" or invoice.document_type != "380":
        return result
    if len(invoice.taxes) != 1:
        return result.model_copy(update={"reason": "TAX_REVIEW_REQUIRED"})
    tax = invoice.taxes[0]
    if tax.category != "S" or tax.rate is None or tax.rate not in (7, 19):
        return result.model_copy(update={"reason": "TAX_REVIEW_REQUIRED"})
    rule, evidence = _find_rule(invoice, mapping, tax.rate)
    if rule is None:
        reason = (
            evidence if evidence == "SUPPLIER_IDENTITY_REVIEW" else "MAPPING_NOT_FOUND"
        )
        return result.model_copy(update={"reason": reason, "tax_rate": tax.rate})
    result = result.model_copy(
        update={
            "rule_id": rule.id,
            "supplier_key": rule.supplier_key,
            "tax_rate": tax.rate,
        }
    )
    if override is None:
        return result.model_copy(
            update={
                "assignment": rule.primary,
                "status": "suggested",
                "reason": evidence,
            }
        )
    option = next(
        (
            item
            for item in (rule.primary, *rule.alternatives)
            if item.id == override.option_id
        ),
        None,
    )
    if option is None:
        return result.model_copy(update={"reason": "OVERRIDE_NOT_ALLOWED"})
    return result.model_copy(
        update={
            "assignment": option,
            "status": "overridden",
            "reason": "REVIEWER_OVERRIDE",
            "override_reason": override.reason,
        }
    )
