"""Atomically retain one invoice receipt and its arrivals in a company-local SQLite database."""

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from .models import IntakeResult

_CREATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS intake_documents (
    sha256 TEXT PRIMARY KEY NOT NULL,
    original BLOB NOT NULL,
    business_key TEXT,
    result_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS intake_business_key ON intake_documents(business_key);
CREATE TABLE IF NOT EXISTS intake_sources (
    sha256 TEXT NOT NULL REFERENCES intake_documents(sha256),
    source TEXT NOT NULL,
    PRIMARY KEY (sha256, source)
);
CREATE TABLE IF NOT EXISTS intake_bank_events (
    event_id INTEGER PRIMARY KEY,
    sha256 TEXT NOT NULL REFERENCES intake_documents(sha256),
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    evidence_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS intake_bank_event_document ON intake_bank_events(sha256, event_id);
"""


def _record_bank_event(connection: sqlite3.Connection, result: IntakeResult) -> None:
    if result.bank_check is None:
        return
    evidence = json.dumps(
        {
            "check": result.bank_check.model_dump(mode="json"),
            "reason_codes": [
                finding.code
                for finding in result.findings
                if finding.code.startswith("BANK_")
            ],
        },
        sort_keys=True,
    )
    previous = connection.execute(
        """
        SELECT evidence_json FROM intake_bank_events
        WHERE sha256 = ? ORDER BY event_id DESC LIMIT 1
        """,
        (result.original_sha256,),
    ).fetchone()
    if previous is None or previous[0] != evidence:
        connection.execute(
            "INSERT INTO intake_bank_events(sha256, evidence_json) VALUES (?, ?)",
            (result.original_sha256, evidence),
        )


class IntakeStore:
    """One local database represents one company."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        with self._connect() as connection:
            connection.executescript(_CREATE_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def record(
        self,
        payload: bytes,
        source: str,
        business_key: str | None,
        build: Callable[[str, bool, bool], IntakeResult],
    ) -> IntakeResult:
        """Record original bytes, decision and provenance in one transaction."""
        digest = sha256(payload).hexdigest()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previously_seen = (
                connection.execute(
                    "SELECT 1 FROM intake_documents WHERE sha256 = ?",
                    (digest,),
                ).fetchone()
                is not None
            )
            business_duplicate = (
                business_key is not None
                and connection.execute(
                    "SELECT 1 FROM intake_documents WHERE business_key = ? AND sha256 != ? LIMIT 1",
                    (business_key, digest),
                ).fetchone()
                is not None
            )

            result = build(digest, previously_seen, business_duplicate)
            connection.execute(
                """
                INSERT INTO intake_documents (sha256, original, business_key, result_json)
                    VALUES (?, ?, ?, ?)
                ON CONFLICT(sha256) DO UPDATE SET
                    business_key = coalesce(excluded.business_key, intake_documents.business_key),
                    result_json = excluded.result_json
                """,
                (digest, payload, business_key, result.model_dump_json()),
            )
            connection.execute(
                """
                INSERT INTO intake_sources (sha256, source) VALUES (?, ?)
                ON CONFLICT(sha256, source) DO NOTHING
                """,
                (digest, source),
            )
            _record_bank_event(connection, result)
        return result
