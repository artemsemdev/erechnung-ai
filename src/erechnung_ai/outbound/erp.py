"""Map the versioned ERP CSV contract into canonical outbound invoices."""

import csv
import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from io import StringIO
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from ..models import Contract, Invoice, Line, Party, Payment, Tax, Totals
from ..policy import CENT, normalize_iban, valid_iban

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_PROFILE_BYTES = 64 * 1024
MAX_ROWS = 5_000
MAX_LINES = 40


def _text(value: str) -> str:
    if value != value.strip() or any(not char.isprintable() for char in value):
        raise ValueError("Invalid display text.")
    value.encode("cp1252")
    return value


Label = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_text)]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_./-]{0,34}$")]
Rate = Literal[7, 19]
Units = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=4)]
Price = Annotated[Decimal, Field(ge=0, max_digits=11, decimal_places=4)]
Money = Annotated[Decimal, Field(ge=0, max_digits=11, decimal_places=2)]


class Address(Contract):
    street: Label
    postcode: str = Field(pattern=r"^[0-9]{5}$")
    city: Label
    country: Literal["DE"] = "DE"


class Seller(Contract):
    name: Label
    vat_id: str = Field(pattern=r"^DE[0-9]{9}$")
    address: Address


class _Header(Contract):
    invoice_id: Identifier
    issue_date: date
    due_date: date
    delivery_date: date
    currency: Literal["EUR"]
    buyer_name: Label
    buyer_street: Label
    buyer_postcode: str = Field(pattern=r"^[0-9]{5}$")
    buyer_city: Label
    allowance: Money
    allowance_rate: Rate | None

    @field_validator("issue_date", "due_date", "delivery_date", mode="before")
    @classmethod
    def iso_date(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Use ISO dates.")
        return value


class _Row(_Header):
    line_id: Identifier
    description: Label
    quantity: Units
    unit_price: Price
    vat_rate: Rate


_FIELDS = tuple(_Row.model_fields)


class ErpProfile(Contract):
    schema_version: Literal[1] = 1
    revision: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    seller: Seller
    iban: str = Field(min_length=15, max_length=42)
    columns: dict[str, Label] = Field(default_factory=dict)

    @field_validator("iban")
    @classmethod
    def seller_account(cls, value: str) -> str:
        if not valid_iban(value):
            raise ValueError("Use a checksum-valid seller IBAN.")
        return normalize_iban(value)

    @model_validator(mode="after")
    def one_to_one_columns(self) -> Self:
        if self.columns.keys() - set(_FIELDS) or len(set(self.source_headers())) != len(
            _FIELDS
        ):
            raise ValueError("Map known fields to distinct columns.")
        return self

    def source_headers(self) -> tuple[str, ...]:
        return tuple(self.columns.get(field, field) for field in _FIELDS)


class OutboundInvoice(Contract):
    schema_version: Literal[1] = 1
    profile_revision: str
    rows: tuple[int, ...]
    delivery_date: date
    seller_address: Address
    buyer_address: Address
    allowance_rate: Rate | None
    invoice: Invoice


class ErpError(ValueError):
    """An input error that identifies the source without echoing invoice content."""

    def __init__(self, code: str, row: int, field: str) -> None:
        self.code, self.row, self.field = code, row, field
        super().__init__(f"{code}: row {row}, field {field}")


def _rate(value: str, number: int, field: str) -> int | None:
    if field == "allowance_rate" and value == "":
        return None
    if value not in {"7", "19"}:
        raise ErpError("UNSUPPORTED_VAT_RATE", number, field)
    return int(value)


def _decimal(value: str, number: int, field: str) -> str:
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,4})?", value):
        raise ErpError("INVALID_DECIMAL", number, field)
    return value


def _parse_row(raw: dict[str, str], number: int) -> _Row:
    typed: dict[str, str | int | None] = dict(raw)
    for field in ("allowance", "quantity", "unit_price"):
        typed[field] = _decimal(raw[field], number, field)
    for field in ("vat_rate", "allowance_rate"):
        typed[field] = _rate(raw[field], number, field)
    try:
        result = _Row.model_validate(typed)
    except ValidationError as error:
        field = str(error.errors(include_input=False)[0]["loc"][0])
        raise ErpError("INVALID_FIELD", number, field) from None
    if result.due_date < result.issue_date:
        raise ErpError("DUE_BEFORE_ISSUE", number, "due_date")
    if result.delivery_date > result.issue_date:
        raise ErpError("DELIVERY_AFTER_ISSUE", number, "delivery_date")
    if bool(result.allowance) != bool(result.allowance_rate):
        raise ErpError("ALLOWANCE_RATE_REQUIRED", number, "allowance_rate")
    return result


def _money(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def _invoice(group: list[tuple[int, _Row]], profile: ErpProfile) -> OutboundInvoice:
    number, header = group[0]
    ids: set[str] = set()
    bases: defaultdict[int, Decimal] = defaultdict(Decimal)
    lines = []
    for row_number, item in group:
        for field in _Header.model_fields:
            if getattr(item, field) != getattr(header, field):
                raise ErpError("CONFLICTING_INVOICE_HEADER", row_number, field)
        if item.line_id.casefold() in ids:
            raise ErpError("DUPLICATE_LINE", row_number, "line_id")
        ids.add(item.line_id.casefold())
        subtotal = _money(item.quantity * item.unit_price)
        bases[item.vat_rate] += subtotal
        lines.append(
            Line(
                id=item.line_id,
                name=item.description,
                quantity=item.quantity,
                unit="C62",
                unit_price=item.unit_price,
                price_base_quantity=Decimal(1),
                net=subtotal,
                tax_category="S",
                tax_rate=Decimal(item.vat_rate),
            )
        )
    line_net = sum(bases.values(), Decimal(0))
    if header.allowance_rate is not None:
        if (
            header.allowance_rate not in bases
            or header.allowance > bases[header.allowance_rate]
        ):
            raise ErpError("ALLOWANCE_EXCEEDS_BASIS", number, "allowance")
        bases[header.allowance_rate] -= header.allowance
    taxes = tuple(
        Tax(
            category="S",
            rate=Decimal(rate),
            taxable=base,
            amount=_money(base * Decimal(rate) / 100),
        )
        for rate, base in sorted(bases.items())
    )
    tax_total = sum(
        (_money(base * Decimal(rate) / 100) for rate, base in bases.items()), Decimal(0)
    )
    net = line_net - header.allowance
    gross = net + tax_total
    if not 0 < gross < Decimal("10000000000"):
        raise ErpError("UNSUPPORTED_TOTAL", number, "quantity")
    return OutboundInvoice(
        rows=tuple(row for row, _ in group),
        delivery_date=header.delivery_date,
        profile_revision=profile.revision,
        seller_address=profile.seller.address,
        buyer_address=Address(
            street=header.buyer_street,
            postcode=header.buyer_postcode,
            city=header.buyer_city,
        ),
        allowance_rate=header.allowance_rate,
        invoice=Invoice(
            invoice_id=header.invoice_id,
            issue_date=header.issue_date,
            due_date=header.due_date,
            document_type="380",
            currency="EUR",
            seller=Party(name=profile.seller.name, vat_id=profile.seller.vat_id),
            buyer=Party(name=header.buyer_name),
            lines=tuple(lines),
            taxes=taxes,
            payments=(Payment(means_code="58", account_id=profile.iban),),
            totals=Totals(
                line_net=line_net,
                allowances=header.allowance,
                charges=Decimal(0),
                net=net,
                tax=tax_total,
                gross=gross,
                payable=gross,
            ),
        ),
    )


def map_erp(payload: bytes, profile: ErpProfile) -> tuple[OutboundInvoice, ...]:
    if len(payload) > MAX_CSV_BYTES:
        raise ErpError("CSV_LIMIT", 1, "csv")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeError:
        raise ErpError("CSV_ENCODING", 1, "csv") from None
    reader = csv.reader(StringIO(text, newline=""), delimiter=";", strict=True)
    source_headers = profile.source_headers()
    groups: dict[str, list[tuple[int, _Row]]] = {}
    prior = None
    try:
        header = next(reader, [])
        if len(header) != len(source_headers) or set(header) != set(source_headers):
            raise ErpError("CSV_COLUMNS", 1, "csv")
        positions = dict(
            zip(
                _FIELDS,
                (header.index(source) for source in source_headers),
                strict=True,
            )
        )
        for index, row in enumerate(reader, 2):
            if reader.line_num != index or len(row) != len(header):
                raise ErpError("CSV_ROW_SHAPE", index, "csv")
            if index > MAX_ROWS + 1:
                raise ErpError("CSV_LIMIT", index, "csv")
            parsed = _parse_row(
                {field: row[position] for field, position in positions.items()}, index
            )
            key = parsed.invoice_id.casefold()
            if key != prior and key in groups:
                raise ErpError("DUPLICATE_INVOICE_GROUP", index, "invoice_id")
            group = groups.setdefault(key, [])
            if len(group) >= MAX_LINES:
                raise ErpError("INVOICE_LINE_LIMIT", index, "line_id")
            group.append((index, parsed))
            prior = key
    except csv.Error:
        raise ErpError("CSV_SYNTAX", max(1, reader.line_num), "csv") from None
    if not groups:
        raise ErpError("CSV_EMPTY", 2, "csv")
    return tuple(_invoice(group, profile) for group in groups.values())


def read_erp(source: Path, config: Path) -> tuple[OutboundInvoice, ...]:
    with config.open("rb") as items:
        data = items.read(MAX_PROFILE_BYTES + 1)
    if len(data) > MAX_PROFILE_BYTES:
        raise ErpError("PROFILE_LIMIT", 0, "profile")
    try:
        profile = ErpProfile.model_validate_json(data)
    except ValidationError:
        raise ErpError("PROFILE_INVALID", 0, "profile") from None
    with source.open("rb") as stream:
        return map_erp(stream.read(MAX_CSV_BYTES + 1), profile)
