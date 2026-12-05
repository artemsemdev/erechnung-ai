"""Persist one approval-bound DATEV EXTF 700/13 booking per pilot invoice."""

import calendar
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256

from pydantic import Field

from ..bank import SupplierMaster
from ..models import Contract
from ..policy import business_key
from .admission import AdmissionGate, Operator
from .booking import BookingMapping, BookingProposal
from .review import ReviewRecord, ReviewRepository
from .security import GuardDenied, export_guard

# Field order follows the DATEV Buchungsstapel v13 interface. Blank fields
# remain positional. The receipt is local reconciliation metadata (21/22).
_COLUMNS = (
    "Umsatz (ohne Soll/Haben-Kz);Soll/Haben-Kennzeichen;WKZ Umsatz;Kurs;Basis-Umsatz;WKZ Basis-Umsatz;"
    "Konto;Gegenkonto (ohne BU-Schlüssel);BU-Schlüssel;Belegdatum;Belegfeld 1;Belegfeld 2;Skonto;"
    "Buchungstext;Postensperre;Diverse Adressnummer;Geschäftspartnerbank;Sachverhalt;Zinssperre;Beleglink;"
    + ";".join(
        f"Beleginfo - {kind} {number}"
        for number in range(1, 9)
        for kind in ("Art", "Inhalt")
    )
    + ";KOST1 - Kostenstelle;KOST2 - Kostenstelle;Kost-Menge;EU-Land u. UStID (Bestimmung);"
    "EU-Steuersatz (Bestimmung);Abw. Versteuerungsart;Sachverhalt L+L;Funktionsergänzung L+L;"
    "BU 49 Hauptfunktionstyp;BU 49 Hauptfunktionsnummer;BU 49 Funktionsergänzung;"
    + ";".join(
        f"Zusatzinformation - Art {number};Zusatzinformation- Inhalt {number}"
        for number in range(1, 21)
    )
    + ";Stück;Gewicht;Zahlweise;Forderungsart;Veranlagungsjahr;Zugeordnete Fälligkeit;Skontotyp;"
    "Auftragsnummer;Buchungstyp;USt-Schlüssel (Anzahlungen);EU-Land (Anzahlungen);"
    "Sachverhalt L+L (Anzahlungen);EU-Steuersatz (Anzahlungen);Erlöskonto (Anzahlungen);"
    "Herkunft-Kz;Buchungs GUID;KOST-Datum;SEPA-Mandatsreferenz;Skontosperre;Gesellschaftername;"
    "Beteiligtennummer;Identifikationsnummer;Zeichnernummer;Postensperre bis;Bezeichnung SoBil-Sachverhalt;"
    "Kennzeichen SoBil-Buchung;Festschreibung;Leistungsdatum;Datum Zuord. Steuerperiode;"
    "Fälligkeit;Generalumkehr (GU);Steuersatz;Land;Abrechnungsreferenz;BVV-Position;"
    "EU-Land u. UStID (Ursprung);EU-Steuersatz (Ursprung);Abw. Skontokonto"
).split(";")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pilot_datev_exports (
    receipt_id TEXT PRIMARY KEY REFERENCES invoice_review(receipt_id),
    business_identity TEXT NOT NULL UNIQUE,
    approval_context TEXT NOT NULL,
    export_profile TEXT NOT NULL,
    original_sha256 TEXT NOT NULL,
    revision INTEGER NOT NULL,
    mapping_revision TEXT NOT NULL,
    actor TEXT NOT NULL,
    filename TEXT NOT NULL,
    content BYTEA NOT NULL,
    content_sha256 TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT current_timestamp
);
"""


class DatevProfile(Contract):
    consultant: int = Field(ge=1000, le=9_999_999)
    client: int = Field(ge=1, le=99_999)
    account_width: int = Field(ge=4, le=8)


@dataclass(frozen=True)
class DatevArtifact:
    filename: str
    content: bytes


def _quoted(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _safe_text(value: str, limit: int) -> str:
    if (
        not value
        or len(value) > limit
        or value.lstrip().startswith(("=", "+", "-", "@"))
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise GuardDenied("DATEV_TEXT_UNSUPPORTED")
    return _quoted(value)


def _render(
    profile: DatevProfile,
    record: ReviewRecord,
    proposal: BookingProposal,
    now: datetime,
) -> DatevArtifact:
    invoice = record.invoice
    issued, gross, reference = (
        invoice.issue_date,
        invoice.totals.gross,
        invoice.invoice_id,
    )
    assignment = proposal.assignment
    if (
        issued is None
        or not 2000 <= issued.year <= 2099
        or gross is None
        or not Decimal(0) < gross < Decimal("10000000000")
        or gross != gross.quantize(Decimal("0.01"))
        or (invoice.totals.prepaid not in {None, Decimal(0)})
        or (invoice.totals.rounding not in {None, Decimal(0)})
        or reference is None
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_$&%*+/\-]{0,35}", reference)
        or assignment is None
    ):
        raise GuardDenied("DATEV_INVOICE_UNSUPPORTED")
    if (
        len(assignment.account) != profile.account_width
        or int(assignment.account) == 0
        or len(assignment.contra_account)
        not in {profile.account_width, profile.account_width + 1}
        or int(assignment.contra_account) == 0
        or (
            assignment.cost_center
            and not re.fullmatch(r"[A-Za-z0-9_]{1,8}", assignment.cost_center)
        )
    ):
        raise GuardDenied("DATEV_MAPPING_UNSUPPORTED")
    first = issued.replace(day=1)
    last = issued.replace(day=calendar.monthrange(issued.year, issued.month)[1])
    header = [
        '"EXTF"',
        "700",
        "21",
        '"Buchungsstapel"',
        "13",
        now.strftime("%Y%m%d%H%M%S%f")[:-3],
        "",
        '"RE"',
        '""',
        '""',
        str(profile.consultant),
        str(profile.client),
        date(issued.year, 1, 1).strftime("%Y%m%d"),
        str(profile.account_width),
        first.strftime("%Y%m%d"),
        last.strftime("%Y%m%d"),
        '"Eingangsrechnungen"',
        '""',
        "1",
        "0",
        "0",
        '"EUR"',
        "",
        '""',
        "",
        "",
        "",
        "",
        "",
        '""',
        '""',
    ]
    row = [""] * len(_COLUMNS)
    for number, value in {
        1: format(gross, ".2f").replace(".", ","),
        2: '"S"',
        3: '"EUR"',
        7: assignment.account,
        8: assignment.contra_account,
        9: _quoted(assignment.tax_key.zfill(4)),
        10: issued.strftime("%d%m"),
        11: _quoted(reference),
        14: _safe_text(invoice.seller.name or "Eingangsrechnung", 60),
        21: '"erechnung receipt"',
        22: _quoted(record.receipt_id),
        37: _quoted(assignment.cost_center or ""),
        114: "0",
    }.items():
        row[number - 1] = value
    try:
        data = (
            "\r\n".join(";".join(line) for line in (header, _COLUMNS, row)) + "\r\n"
        ).encode("cp1252")
    except UnicodeEncodeError as error:
        raise GuardDenied("DATEV_TEXT_UNSUPPORTED") from error
    return DatevArtifact(f"EXTF_Buchungsstapel_{record.receipt_id}.csv", data)


class DatevRepository:
    def __init__(self, reviews: ReviewRepository) -> None:
        self.reviews = reviews

    def setup(self) -> None:
        with self.reviews.transaction() as db:
            db.execute(_SCHEMA)

    def download(
        self,
        gate: AdmissionGate,
        receipt_id: str,
        revision: int,
        actor: Operator,
        profile: DatevProfile,
        mapping: BookingMapping,
        master: Callable[[], SupplierMaster | None],
        *,
        now: datetime | None = None,
    ) -> DatevArtifact:
        if actor.role != "reviewer":
            raise GuardDenied("ROLE_REQUIRED")
        now = now or datetime.now(UTC)
        record = self.reviews.get(receipt_id)
        if record.revision != revision:
            raise GuardDenied("STALE_REVISION")
        serialized_profile = profile.model_dump_json()
        with (
            export_guard(gate, record, mapping, master, now.date()) as permit,
            self.reviews.transaction() as db,
        ):
            if self.reviews.locked_record(db, receipt_id) != record:
                raise GuardDenied("STALE_REVISION")
            stored = db.execute(
                "SELECT approval_context, export_profile, filename, content FROM pilot_datev_exports WHERE receipt_id = %s",
                (receipt_id,),
            ).fetchone()
            if stored is not None:
                if (
                    stored["approval_context"] != permit.context
                    or stored["export_profile"] != serialized_profile
                ):
                    raise GuardDenied("DATEV_ALREADY_EXPORTED")
                return DatevArtifact(stored["filename"], bytes(stored["content"]))
            key = business_key(record.invoice)
            if key is None:
                raise GuardDenied("DATEV_SUPPLIER_REQUIRED")
            artifact = _render(profile, record, permit.proposal, now)
            digest = sha256(artifact.content).hexdigest()
            inserted = db.execute(
                "INSERT INTO pilot_datev_exports VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT DO NOTHING RETURNING receipt_id",
                (
                    receipt_id,
                    key,
                    permit.context,
                    serialized_profile,
                    record.sha256,
                    revision,
                    mapping.revision,
                    actor.identifier,
                    artifact.filename,
                    artifact.content,
                    digest,
                ),
            ).fetchone()
            if inserted is None:
                raise GuardDenied("DATEV_DUPLICATE_INVOICE")
            self.reviews.log_export(
                db, record, actor.identifier, digest, mapping.revision
            )
            return artifact
