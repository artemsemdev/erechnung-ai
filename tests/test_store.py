import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest

from erechnung_ai.models import (
    Disposition,
    DocumentFormat,
    Finding,
    IntakeResult,
    Severity,
)
from erechnung_ai.store import IntakeStore

pytestmark = pytest.mark.component


def result_for(digest: str, received: bool, candidate: bool) -> IntakeResult:
    return IntakeResult(
        receipt_id=digest,
        original_sha256=digest,
        already_received=received,
        format=DocumentFormat.XRECHNUNG_UBL,
        disposition=Disposition.NEEDS_REVIEW if candidate else Disposition.ACCEPTED,
        findings=(Finding(code="BUSINESS_DUPLICATE", severity=Severity.REVIEW),)
        if candidate
        else (),
    )


def test_deduplicates_concurrent_retries_and_records_each_source(
    tmp_path: Path,
) -> None:
    path = tmp_path / "intake.sqlite3"
    sources = ["drop-folder", "manual-upload"] * 4
    start = Barrier(len(sources))

    def submit(source: str) -> IntakeResult:
        start.wait(timeout=10)
        store = IntakeStore(path)
        return store.record(b"invoice bytes", source, "supplier|invoice", result_for)

    with ThreadPoolExecutor(max_workers=len(sources)) as executor:
        results = list(executor.map(submit, sources))

    assert len({result.receipt_id for result in results}) == 1
    assert sum(not result.already_received for result in results) == 1
    assert all(result.disposition is Disposition.ACCEPTED for result in results)
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(
            "SELECT original FROM intake_documents"
        ).fetchall() == [
            (b"invoice bytes",),
        ]
        assert connection.execute(
            "SELECT source FROM intake_sources ORDER BY source"
        ).fetchall() == [
            ("drop-folder",),
            ("manual-upload",),
        ]
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0


def test_business_duplicate_remains_distinct_and_known_key_survives_retry(
    tmp_path: Path,
) -> None:
    store = IntakeStore(tmp_path / "intake.sqlite3")
    original = store.record(
        b"first bytes", "manual-upload", "supplier|invoice", result_for
    )
    store.record(b"first bytes", "manual-upload", None, result_for)
    candidate = store.record(
        b"different bytes", "drop-folder", "supplier|invoice", result_for
    )

    assert original.receipt_id != candidate.receipt_id
    assert not candidate.already_received
    assert candidate.disposition is Disposition.NEEDS_REVIEW
    assert candidate.findings[0].code == "BUSINESS_DUPLICATE"


def test_failed_recomputation_keeps_last_decision_and_sources(tmp_path: Path) -> None:
    path = tmp_path / "intake.sqlite3"
    store = IntakeStore(path)
    original = store.record(
        b"first bytes", "manual-upload", "supplier|invoice", result_for
    )

    def fail(_digest: str, _received: bool, _candidate: bool) -> IntakeResult:
        raise RuntimeError("assessment failed")

    with pytest.raises(RuntimeError, match="assessment failed"):
        store.record(b"first bytes", "drop-folder", "supplier|invoice", fail)

    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(
            "SELECT result_json FROM intake_documents"
        ).fetchall() == [
            (original.model_dump_json(),),
        ]
        assert connection.execute("SELECT source FROM intake_sources").fetchall() == [
            ("manual-upload",),
        ]
