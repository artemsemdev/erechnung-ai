"""Bounded capture and transactional security decisions before document parsing."""

import os
import re
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from time import time
from typing import Literal, TypedDict
from uuid import uuid4

from pydantic import Field

from ..classify import MAX_DOCUMENT_BYTES
from ..models import Contract

_MAX_WORKER_BYTES = 16 * 1024 * 1024
_RECEIPT_COLUMNS = "id, policy, generation, stage, status, reason, envelope, sha256"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS pilot_admissions (
    id TEXT PRIMARY KEY NOT NULL,
    policy TEXT NOT NULL,
    generation INTEGER NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    envelope TEXT,
    sha256 TEXT UNIQUE,
    original BLOB,
    result BLOB,
    worker_token TEXT,
    worker_expires INTEGER
);
CREATE TABLE IF NOT EXISTS pilot_security_events (
    id INTEGER PRIMARY KEY,
    receipt_id TEXT NOT NULL REFERENCES pilot_admissions(id),
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    policy TEXT NOT NULL,
    generation INTEGER NOT NULL,
    actor TEXT,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS pilot_worker_observations (
    receipt_id TEXT NOT NULL REFERENCES pilot_admissions(id),
    generation INTEGER NOT NULL,
    scanner_revision TEXT NOT NULL,
    PRIMARY KEY(receipt_id, generation)
);
"""


class DocumentEnvelope(StrEnum):
    XML = "xml"
    PDF = "pdf"


class SecurityStage(StrEnum):
    ADMISSION = "admission"
    PROCESSING = "processing"


class SecurityStatus(StrEnum):
    ADMITTED = "admitted"
    UNSUPPORTED = "unsupported"
    QUARANTINED = "quarantined"
    DEFERRED = "deferred"
    REVIEW_REQUIRED = "review_required"


class AdmissionPolicy(Contract):
    version: str = Field(default="m2-v1", pattern=r"^[0-9A-Za-z._-]{1,48}$")
    max_file_bytes: int = Field(default=MAX_DOCUMENT_BYTES, ge=1, le=MAX_DOCUMENT_BYTES)
    max_original_bytes: int = Field(default=512 * 1024 * 1024, ge=1)
    max_events: int = Field(default=100_000, ge=1)


class Operator(Contract):
    """Identity supplied by an authenticated application or local operator command."""

    identifier: str = Field(pattern=r"^[0-9A-Za-z._-]{1,64}$")
    role: Literal["reviewer", "security"]


class Receipt(Contract):
    schema_version: Literal[1] = 1
    id: str
    policy: str
    generation: int
    stage: SecurityStage
    status: SecurityStatus
    reason: str
    envelope: DocumentEnvelope | None
    sha256: str | None
    duplicate: bool = False


@dataclass(frozen=True)
class WorkerClaim:
    receipt: Receipt
    token: str
    original: bytes


class StaleWork(RuntimeError):
    """A different generation or worker owns the active decision."""


class CapacityReached(RuntimeError):
    """No additional security events can be stored under the active policy."""


class _CaptureRejected(Exception):
    pass


def _read_bounded(fd: int, max_bytes: int) -> bytes:
    with os.fdopen(os.dup(fd), "rb") as stream:
        return stream.read(max_bytes + 1)


def _capture(spool: Path, name: str, max_bytes: int) -> bytes:
    if name in {"", ".", ".."} or any(mark in name for mark in ("/", "\\", "\0")):
        raise _CaptureRejected("SOURCE_UNREADABLE")
    try:
        folder = os.open(spool, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(
                name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder
            )
            try:
                before = os.fstat(fd)
                if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                    raise _CaptureRejected("SOURCE_UNREADABLE")
                if before.st_size > max_bytes:
                    raise _CaptureRejected("DOCUMENT_TOO_LARGE")
                payload = _read_bounded(fd, max_bytes)
                after = os.fstat(fd)
            finally:
                os.close(fd)
        finally:
            os.close(folder)
    except OSError as error:
        raise _CaptureRejected("SOURCE_UNREADABLE") from error
    if len(payload) > max_bytes:
        raise _CaptureRejected("DOCUMENT_TOO_LARGE")
    if (len(payload), before.st_mtime_ns, before.st_ctime_ns) != (
        before.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise _CaptureRejected("SOURCE_CHANGED_DURING_CAPTURE")
    return payload


def _envelope(payload: bytes) -> DocumentEnvelope | None:
    prefix = payload[:4096]
    if prefix.startswith(b"%PDF-"):
        return DocumentEnvelope.PDF
    if prefix.startswith((b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff")):
        return DocumentEnvelope.XML
    if prefix.removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"<", b"\x00<")):
        return DocumentEnvelope.XML
    return None


class _Transition(TypedDict, total=False):
    policy: str
    generation: int
    stage: SecurityStage
    status: SecurityStatus
    reason: str


class AdmissionGate:
    """Owns original bytes and security state on one company-managed host."""

    def __init__(self, path: Path, policy: AdmissionPolicy | None = None) -> None:
        self.path = path
        self.policy = policy or AdmissionPolicy()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory = path.parent.lstat()
        if (
            not stat.S_ISDIR(directory.st_mode)
            or directory.st_mode & 0o077
            or directory.st_uid != os.geteuid()
        ):
            raise PermissionError(
                "The admission database requires a private directory."
            )
        fd = os.open(
            path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
        )
        try:
            database = os.fstat(fd)
            if (
                not stat.S_ISREG(database.st_mode)
                or database.st_mode & 0o077
                or database.st_uid != os.geteuid()
                or database.st_nlink != 1
            ):
                raise PermissionError("The admission database requires a private file.")
        finally:
            os.close(fd)
        with self._connection() as connection:
            connection.executescript(_SCHEMA)

    @contextmanager
    def _connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                if write:
                    connection.execute("BEGIN IMMEDIATE")
                yield connection
        finally:
            connection.close()

    def submit(
        self, spool: Path, filename: str, *, claimed: DocumentEnvelope | None = None
    ) -> Receipt:
        receipt_id = uuid4().hex
        try:
            payload = _capture(spool, filename, self.policy.max_file_bytes)
        except _CaptureRejected as error:
            status = (
                SecurityStatus.QUARANTINED
                if str(error) == "DOCUMENT_TOO_LARGE"
                else SecurityStatus.DEFERRED
            )
            return self._record(receipt_id, status, str(error))
        envelope = _envelope(payload)
        if envelope is None:
            return self._record(
                receipt_id, SecurityStatus.UNSUPPORTED, "UNKNOWN_ENVELOPE"
            )
        if claimed is not None and claimed != envelope:
            return self._record(
                receipt_id,
                SecurityStatus.REVIEW_REQUIRED,
                "ENVELOPE_CLAIM_CONFLICT",
                envelope,
            )
        return self._record(
            receipt_id, SecurityStatus.ADMITTED, "ENVELOPE_ALLOWED", envelope, payload
        )

    def _record(
        self,
        receipt_id: str,
        status: SecurityStatus,
        reason: str,
        envelope: DocumentEnvelope | None = None,
        original: bytes | None = None,
    ) -> Receipt:
        digest = sha256(original).hexdigest() if original is not None else None
        with self._connection(write=True) as db:
            if original is not None:
                existing = db.execute(
                    f"SELECT {_RECEIPT_COLUMNS} FROM pilot_admissions WHERE sha256 = ?",
                    (digest,),
                ).fetchone()
                if existing is not None:
                    return Receipt.model_validate(dict(existing) | {"duplicate": True})
                stored_bytes: int = db.execute(
                    "SELECT coalesce(sum(length(original)), 0) FROM pilot_admissions"
                ).fetchone()[0]
                if stored_bytes + len(original) > self.policy.max_original_bytes:
                    status, reason = SecurityStatus.DEFERRED, "ORIGINAL_QUOTA_REACHED"
                    digest, original = None, None
            result = Receipt(
                id=receipt_id,
                policy=self.policy.version,
                generation=1,
                stage=SecurityStage.ADMISSION,
                status=status,
                reason=reason,
                envelope=envelope,
                sha256=digest,
            )
            db.execute(
                f"INSERT INTO pilot_admissions ({_RECEIPT_COLUMNS}, original) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    result.id,
                    result.policy,
                    result.generation,
                    result.stage,
                    result.status,
                    result.reason,
                    result.envelope,
                    result.sha256,
                    original,
                ),
            )
            self._event(db, result)
            return result

    def receipt(self, receipt_id: str) -> Receipt | None:
        with self._connection() as db:
            data = db.execute(
                f"SELECT {_RECEIPT_COLUMNS} FROM pilot_admissions WHERE id = ?",
                (receipt_id,),
            ).fetchone()
        return Receipt.model_validate(dict(data)) if data is not None else None

    def receipts(self) -> tuple[Receipt, ...]:
        with self._connection() as db:
            data = db.execute(
                f"SELECT {_RECEIPT_COLUMNS} FROM pilot_admissions ORDER BY rowid DESC LIMIT 200"
            ).fetchall()
        return tuple(Receipt.model_validate(dict(row)) for row in data)

    def output(self, receipt_id: str) -> bytes | None:
        with self._connection() as db:
            data = db.execute(
                "SELECT result FROM pilot_admissions WHERE id = ? AND policy = ? "
                "AND stage = ? AND status = ?",
                (
                    receipt_id,
                    self.policy.version,
                    SecurityStage.PROCESSING,
                    SecurityStatus.ADMITTED,
                ),
            ).fetchone()
        return bytes(data[0]) if data is not None and data[0] is not None else None

    @contextmanager
    def protected_output(
        self, receipt_id: str
    ) -> Iterator[tuple[Receipt, bytes] | None]:
        """Keep the active admission generation fixed for a financial reservation."""
        with self._connection(write=True) as db:
            data = db.execute(
                f"SELECT {_RECEIPT_COLUMNS}, result FROM pilot_admissions "
                "WHERE id = ? AND policy = ? AND stage = ? AND status = ?",
                (
                    receipt_id,
                    self.policy.version,
                    SecurityStage.PROCESSING,
                    SecurityStatus.ADMITTED,
                ),
            ).fetchone()
            if data is None or data["result"] is None:
                yield None
            else:
                state = Receipt.model_validate(
                    {field: data[field] for field in _RECEIPT_COLUMNS.split(", ")}
                )
                yield state, bytes(data["result"])

    def _active(self, db: sqlite3.Connection, receipt_id: str) -> sqlite3.Row:
        row: sqlite3.Row | None = db.execute(
            "SELECT * FROM pilot_admissions WHERE id = ?", (receipt_id,)
        ).fetchone()
        if row is None:
            raise KeyError(receipt_id)
        return row

    def _event(
        self, db: sqlite3.Connection, receipt: Receipt, actor: str | None = None
    ) -> None:
        total: int = db.execute(
            "SELECT count(*) FROM pilot_security_events"
        ).fetchone()[0]
        if total >= self.policy.max_events:
            raise CapacityReached("Security audit capacity is full.")
        db.execute(
            "INSERT INTO pilot_security_events "
            "(receipt_id, stage, status, reason, policy, generation, actor) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                receipt.id,
                receipt.stage,
                receipt.status,
                receipt.reason,
                receipt.policy,
                receipt.generation,
                actor,
            ),
        )

    def _transition(
        self,
        db: sqlite3.Connection,
        row: sqlite3.Row,
        update: _Transition,
        *,
        output: bytes | None = None,
        actor: str | None = None,
    ) -> Receipt:
        state = Receipt.model_validate(
            {field: row[field] for field in _RECEIPT_COLUMNS.split(", ")} | dict(update)
        )
        db.execute(
            "UPDATE pilot_admissions SET policy = ?, generation = ?, stage = ?, status = ?, "
            "reason = ?, result = ?, worker_token = NULL, worker_expires = NULL WHERE id = ?",
            (
                state.policy,
                state.generation,
                state.stage,
                state.status,
                state.reason,
                output,
                state.id,
            ),
        )
        self._event(db, state, actor)
        return state

    def _expire(self, db: sqlite3.Connection, row: sqlite3.Row) -> Receipt:
        return self._transition(
            db,
            row,
            {"status": SecurityStatus.DEFERRED, "reason": "WORKER_LEASE_EXPIRED"},
        )

    def claim(self, receipt_id: str, *, lease_seconds: int = 180) -> WorkerClaim | None:
        if not 1 <= lease_seconds <= 600:
            raise ValueError("Invalid worker lease.")
        with self._connection(write=True) as db:
            row = self._active(db, receipt_id)
            if row["worker_token"] is not None:
                if row["worker_expires"] <= int(time()):
                    self._expire(db, row)
                return None
            state = Receipt.model_validate(
                {field: row[field] for field in _RECEIPT_COLUMNS.split(", ")}
            )
            if (
                state.status != SecurityStatus.ADMITTED
                or state.stage != SecurityStage.ADMISSION
                or state.policy != self.policy.version
                or row["original"] is None
            ):
                return None
            token = uuid4().hex
            db.execute(
                "UPDATE pilot_admissions SET worker_token = ?, worker_expires = ? WHERE id = ?",
                (token, int(time()) + lease_seconds, receipt_id),
            )
            return WorkerClaim(state, token, bytes(row["original"]))

    def finish(
        self,
        job: WorkerClaim,
        status: SecurityStatus,
        reason: str,
        result: bytes | None = None,
        *,
        scanner_revision: str | None = None,
    ) -> Receipt:
        if not re.fullmatch(r"[A-Z0-9_]{1,64}", reason):
            raise ValueError("Expected a stable security reason code.")
        if (status == SecurityStatus.ADMITTED) != (result is not None):
            raise ValueError("Only successful processing can publish worker output.")
        if result is not None and len(result) > _MAX_WORKER_BYTES:
            raise ValueError("Worker output exceeds the result limit.")
        with self._connection(write=True) as db:
            row = self._active(db, job.receipt.id)
            if (
                row["worker_token"] != job.token
                or row["generation"] != job.receipt.generation
                or row["policy"] != job.receipt.policy
                or row["policy"] != self.policy.version
            ):
                raise StaleWork("The worker no longer owns the receipt.")
            if row["worker_expires"] > int(time()):
                if result is not None:
                    result_bytes: int = db.execute(
                        "SELECT coalesce(sum(length(result)), 0) FROM pilot_admissions"
                    ).fetchone()[0]
                    if result_bytes + len(result) > self.policy.max_original_bytes:
                        status, reason = SecurityStatus.DEFERRED, "RESULT_QUOTA_REACHED"
                        result = None
                receipt = self._transition(
                    db,
                    row,
                    {
                        "stage": SecurityStage.PROCESSING,
                        "status": status,
                        "reason": reason,
                    },
                    output=result,
                )
                if scanner_revision is not None:
                    db.execute(
                        "INSERT INTO pilot_worker_observations VALUES (?, ?, ?)",
                        (receipt.id, receipt.generation, scanner_revision),
                    )
                return receipt
            self._expire(db, row)
        raise StaleWork("The worker lease expired.")

    def reprocess(
        self, receipt_id: str, generation: int, operator: Operator
    ) -> Receipt:
        if operator.role != "security":
            raise PermissionError("Reprocessing requires a security operator.")
        with self._connection(write=True) as db:
            row = self._active(db, receipt_id)
            if row["worker_token"] is not None or row["generation"] != generation:
                raise StaleWork("The current receipt is active or has changed.")
            if (
                row["original"] is None
                or len(row["original"]) > self.policy.max_file_bytes
            ):
                raise ValueError(
                    "The captured original is unavailable under the active limits."
                )
            return self._transition(
                db,
                row,
                {
                    "policy": self.policy.version,
                    "generation": generation + 1,
                    "stage": SecurityStage.ADMISSION,
                    "status": SecurityStatus.ADMITTED,
                    "reason": "OPERATOR_REPROCESS",
                },
                actor=operator.identifier,
            )
