"""Compare a recorded DATEV observation with one approved EXTF and its invoice."""

import argparse
import csv
import json
from datetime import date, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StringConstraints,
    ValidationError,
)

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Amount = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,14}[.,][0-9]{2}$")]
TaxKey = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,4}$")]


class WarningDisposition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Text
    disposition: Literal["reviewed", "open"]


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_kind: Literal["rehearsal", "datev_test"]
    product: Text
    product_version: Text
    importer: Text
    run_date: date
    operator_role: Text
    evidence_reference: Text
    batch_sha256: Digest
    accepted_rows: StrictInt
    errors: list[Text]
    warnings: list[WarningDisposition]
    row_reference: Text
    amount: Amount
    direction: Literal["S", "H"]
    currency: Literal["EUR"]
    account: Text
    contra_account: Text
    tax_key: TaxKey
    document_date: date
    document_reference: Text
    cost_center: str
    trace_method: Literal["imported_beleginfo", "local_register"]
    receipt_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    source_sha256: Digest


def small_file(path: Path) -> bytes:
    with path.open("rb") as stream:
        value = stream.read(32_769)
    if len(value) > 32_768:
        raise ValueError("An EXTF or observation file exceeds the single-row limit.")
    return value


def extf_row(payload: bytes) -> dict[str, object]:
    try:
        header, columns, fields = csv.reader(
            payload.decode("cp1252").splitlines(), delimiter=";", strict=True
        )
        if (
            [len(header), len(columns), len(fields)] != [31, 125, 125]
            or header[:5] != ["EXTF", "700", "21", "Buchungsstapel", "13"]
            or len(set(columns)) != len(columns)
        ):
            raise ValueError
        row = dict(zip(columns, fields, strict=True))
        if row["Beleginfo - Art 1"] != "erechnung receipt":
            raise ValueError
        period_start = datetime.strptime(header[14], "%Y%m%d").date()
        period_end = datetime.strptime(header[15], "%Y%m%d").date()
        document_date = datetime.strptime(
            f"{row['Belegdatum']}{period_start.year}", "%d%m%Y"
        ).date()
        if not period_start <= document_date <= period_end:
            raise ValueError
        amount = Decimal(row["Umsatz (ohne Soll/Haben-Kz)"].replace(",", "."))
        if not amount.is_finite() or amount <= 0:
            raise ValueError
        return {
            "accepted_rows": 1,
            "amount": amount,
            "direction": row["Soll/Haben-Kennzeichen"],
            "currency": row["WKZ Umsatz"],
            "account": row["Konto"],
            "contra_account": row["Gegenkonto (ohne BU-Schlüssel)"],
            "tax_key": row["BU-Schlüssel"].zfill(4),
            "document_date": document_date,
            "document_reference": row["Belegfeld 1"],
            "cost_center": row["KOST1 - Kostenstelle"],
            "receipt_id": row["Beleginfo - Inhalt 1"],
        }
    except (ValueError, KeyError, csv.Error, ArithmeticError):
        raise ValueError(
            "Expected one supported EXTF 700/13 booking with a receipt."
        ) from None


def reconcile(batch: Path, source: Path, record: Path) -> dict[str, object]:
    observation = Observation.model_validate_json(small_file(record))
    payload = small_file(batch)
    expected = extf_row(payload)
    expected["batch_sha256"] = sha256(payload).hexdigest()
    with source.open("rb") as stream:
        expected["source_sha256"] = file_digest(stream, "sha256").hexdigest()

    values = observation.model_dump()
    values["amount"] = Decimal(observation.amount.replace(",", "."))
    values["tax_key"] = observation.tax_key.zfill(4)
    mismatches = [field for field, value in expected.items() if values[field] != value]
    if observation.errors:
        mismatches.append("errors")
    if any(warning.disposition == "open" for warning in observation.warnings):
        mismatches.append("warnings")
    if mismatches:
        raise ValueError(
            f"Reconciliation requires correction in {', '.join(mismatches)}."
        )
    return {
        "evidence_kind": observation.evidence_kind,
        "matched_rows": observation.accepted_rows,
        "result": "matched",
        "reviewed_warnings": len(observation.warnings),
        "trace_method": observation.trace_method,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("observation", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(reconcile(args.batch, args.source, args.observation)))
    except ValidationError as error:
        fields = sorted({str(item["loc"][0]) for item in error.errors() if item["loc"]})
        raise SystemExit(
            f"Invalid observation schema. Check {', '.join(fields) or 'the JSON object'}."
        ) from None
    except OSError:
        raise SystemExit("Could not read the batch, source or observation.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
