"""Generate, verify and issue outbound PDFs with stable local publication receipts."""

import os
import sqlite3
import stat
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Literal

from pydantic import Field

from ..classify import MAX_DOCUMENT_BYTES, classify
from ..models import (
    Contract,
    DocumentFormat,
    Invoice,
    ValidationResult,
    ValidationStatus,
)
from ..normalize import normalize
from ..validators import EN16931_PROFILE, MUSTANG_JAR, JavaValidator
from .cii import render_cii
from .erp import OutboundInvoice


class OutboundFailure(ValueError):
    def __init__(self, code: str, candidate: bytes | None = None) -> None:
        self.code, self.candidate = code, candidate
        super().__init__(code)


class Receipt(Contract):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    filename: str | None = None
    status: Literal["issued", "withheld"]
    code: str
    rows: tuple[int, ...]
    sha256: str | None = None
    validation: ValidationResult | None = None


class MustangBuilder:
    def __init__(self, directory: Path, *, timeout: float = 110.0) -> None:
        self.directory = directory.resolve()
        self.timeout = timeout

    def __call__(self, parameters: bytes) -> bytes:
        jar = self.directory / MUSTANG_JAR.filename
        if not MUSTANG_JAR.matches(jar):
            raise OutboundFailure("OUTBOUND_TOOL_UNAVAILABLE")
        with TemporaryDirectory(prefix="erechnung-outbound-") as temporary:
            work = Path(temporary)
            xml = work / "invoice.xml"
            visual = work / "visual.pdf"
            hybrid = work / "hybrid.pdf"
            xml.write_bytes(parameters)
            command = [
                "java",
                "-Xmx512m",
                f"-Duser.home={work}",
                f"-Djava.io.tmpdir={work}",
                "-jar",
                str(jar),
                "--disable-file-logging",
            ]
            stages = (
                (
                    [
                        "--action",
                        "pdf",
                        "--language",
                        "de",
                        "--source",
                        str(xml),
                        "--out",
                        str(visual),
                    ],
                    visual,
                ),
                (
                    [
                        "--action",
                        "combine",
                        "--source",
                        str(visual),
                        "--source-xml",
                        str(xml),
                        "--out",
                        str(hybrid),
                        "--format",
                        "zf",
                        "--version",
                        "2",
                        "--profile",
                        "E",
                        "--no-additional-attachments",
                    ],
                    hybrid,
                ),
            )
            for options, output in stages:
                try:
                    result = subprocess.run(
                        command + options,
                        cwd=work,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=self.timeout,
                        check=False,
                    )
                except subprocess.TimeoutExpired:
                    raise OutboundFailure("OUTBOUND_TOOL_TIMEOUT") from None
                except OSError:
                    raise OutboundFailure("OUTBOUND_TOOL_UNAVAILABLE") from None
                # The CLI can exit zero on internal problems. Verify the resulting file.
                if (
                    result.returncode
                    or not output.is_file()
                    or not 1 <= output.stat().st_size <= MAX_DOCUMENT_BYTES
                ):
                    raise OutboundFailure("OUTBOUND_TOOL_FAILED")
            return hybrid.read_bytes()


def _business(invoice: Invoice) -> tuple[object, ...]:
    return (
        invoice.invoice_id,
        invoice.issue_date,
        invoice.due_date,
        invoice.document_type,
        invoice.currency,
        invoice.seller,
        invoice.buyer,
        invoice.totals,
        invoice.lines,
        invoice.taxes,
        invoice.payments,
    )


def validate_candidate(
    source: OutboundInvoice, expected_xml: bytes, pdf: bytes, validator: JavaValidator
) -> ValidationResult:
    classified = classify(pdf)
    if (
        classified.format != DocumentFormat.ZUGFERD
        or classified.finding
        or classified.profile != EN16931_PROFILE
        or classified.xml != expected_xml
    ):
        raise OutboundFailure("OUTBOUND_PAYLOAD_MISMATCH", pdf)
    validation = validator.validate(DocumentFormat.ZUGFERD, pdf)
    if (
        validation.status != ValidationStatus.VALID
        or not validation.container_valid
        or not validation.xml_valid
    ):
        raise OutboundFailure("OUTBOUND_VALIDATION_FAILED", pdf)
    actual = normalize(DocumentFormat.ZUGFERD, classified.xml)
    if _business(actual) != _business(source.invoice):
        raise OutboundFailure("OUTBOUND_ROUND_TRIP_MISMATCH", pdf)
    return validation


_SCHEMA = """
CREATE TABLE IF NOT EXISTS issued_invoices (
    id TEXT PRIMARY KEY,
    source_digest TEXT NOT NULL,
    receipt TEXT NOT NULL,
    pdf BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS withheld_invoices (
    id TEXT PRIMARY KEY,
    receipt TEXT NOT NULL,
    candidate BLOB
);
"""


class OutboundStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.parent.stat().st_mode & 0o077:
            raise PermissionError("The issuance store requires a private directory.")
        with self._connection() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def issue(
        self,
        source: OutboundInvoice,
        build: Callable[[bytes], bytes],
        validator: JavaValidator,
        output: Path,
    ) -> Receipt:
        xml = render_cii(source)
        digest = sha256(xml).hexdigest()
        identity = f"{source.invoice.seller.vat_id}:{str(source.invoice.invoice_id).casefold()}"
        identifier = sha256(identity.encode()).hexdigest()[:32]
        with self._connection() as db:
            stored = db.execute(
                "SELECT source_digest, receipt, pdf FROM issued_invoices WHERE id = ?",
                (identifier,),
            ).fetchone()
        if stored is None:
            try:
                pdf = build(xml)
                validation = validate_candidate(source, xml, pdf, validator)
            except OutboundFailure as error:
                withheld = Receipt(
                    id=identifier, status="withheld", code=error.code, rows=source.rows
                )
                with self._connection() as db:
                    db.execute(
                        "INSERT OR REPLACE INTO withheld_invoices VALUES (?, ?, ?)",
                        (identifier, withheld.model_dump_json(), error.candidate),
                    )
                return withheld
            receipt = Receipt(
                id=identifier,
                filename=f"{identifier}.pdf",
                status="issued",
                code="OUTBOUND_VALIDATED",
                rows=source.rows,
                sha256=sha256(pdf).hexdigest(),
                validation=validation,
            )
            with self._connection() as db:
                db.execute(
                    "INSERT OR IGNORE INTO issued_invoices VALUES (?, ?, ?, ?)",
                    (identifier, digest, receipt.model_dump_json(), pdf),
                )
                stored = db.execute(
                    "SELECT source_digest, receipt, pdf FROM issued_invoices WHERE id = ?",
                    (identifier,),
                ).fetchone()
                assert stored is not None
        if stored[0] != digest:
            return Receipt(
                id=identifier,
                status="withheld",
                code="OUTBOUND_ID_CONFLICT",
                rows=source.rows,
            )
        settled, saved = Receipt.model_validate_json(stored[1]), bytes(stored[2])
        if (
            settled.filename != f"{identifier}.pdf"
            or settled.sha256 != sha256(saved).hexdigest()
        ):
            return Receipt(
                id=identifier,
                status="withheld",
                code="OUTBOUND_STORE_INTEGRITY",
                rows=source.rows,
            )
        _publish(output, settled.filename, saved)
        return settled


def _publish(output: Path, filename: str, pdf: bytes) -> None:
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if output.is_symlink() or output.stat().st_mode & 0o077:
        raise PermissionError("Use a private issuance directory.")
    with NamedTemporaryFile(dir=output, delete_on_close=False) as staged:
        staged.write(pdf)
        staged.flush()
        os.fsync(staged.fileno())
        target = output / filename
        try:
            os.link(staged.name, target, follow_symlinks=False)
        except FileExistsError:
            if (
                not stat.S_ISREG(target.lstat().st_mode)
                or target.stat().st_size != len(pdf)
                or target.read_bytes() != pdf
            ):
                raise OutboundFailure("OUTBOUND_DESTINATION_CONFLICT") from None
