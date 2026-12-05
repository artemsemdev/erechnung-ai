import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from pathlib import Path

import pytest

from erechnung_ai.pilot.admission import (
    AdmissionGate,
    AdmissionPolicy,
    CapacityReached,
    DocumentEnvelope,
    Operator,
    SecurityStage,
    SecurityStatus,
    StaleWork,
)

pytestmark = pytest.mark.component
REFERENCE = Path(__file__).resolve().parents[1] / "samples/kosit/01.01a-INVOICE_ubl.xml"
OPERATOR = Operator(identifier="operator-1", role="security")


@pytest.fixture
def spool(tmp_path: Path) -> Path:
    spool = tmp_path / "spool"
    spool.mkdir()
    return spool


def test_admission_retains_exact_bytes_and_deduplicates_before_work(
    tmp_path: Path, spool: Path
) -> None:
    payload = REFERENCE.read_bytes()
    path = spool / "selected.xml"
    path.write_bytes(payload)
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")

    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts = list(pool.map(lambda _: gate.submit(spool, path.name), range(12)))

    receipt = receipts[0]
    assert receipt.envelope == DocumentEnvelope.XML
    assert receipt.status == SecurityStatus.ADMITTED
    assert receipt.stage == SecurityStage.ADMISSION
    assert receipt.sha256 == sha256(payload).hexdigest()
    assert len({receipt.id for receipt in receipts}) == 1
    assert sum(not receipt.duplicate for receipt in receipts) == 1
    original = gate.claim(receipt.id)
    assert original is not None and original.original == payload
    assert gate.claim(receipt.id) is None
    assert gate.path.stat().st_mode & 0o077 == 0


def test_type_conflict_and_unknown_envelope_never_reach_the_worker(
    tmp_path: Path, spool: Path
) -> None:
    # This prefix establishes an envelope, with parsing left to the worker.
    (spool / "invoice.pdf").write_bytes(b"%PDF-1.7\n")
    (spool / "unknown.dat").write_bytes(b"ordinary unsupported input")
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    mismatch = gate.submit(spool, "invoice.pdf", claimed=DocumentEnvelope.XML)
    unknown = gate.submit(spool, "unknown.dat")

    assert (mismatch.status, mismatch.reason) == (
        SecurityStatus.REVIEW_REQUIRED,
        "ENVELOPE_CLAIM_CONFLICT",
    )
    assert unknown.status == SecurityStatus.UNSUPPORTED
    assert unknown.sha256 is None
    assert gate.claim(mismatch.id) is None
    assert gate.claim(unknown.id) is None
    correct = gate.submit(spool, "invoice.pdf", claimed=DocumentEnvelope.PDF)
    conflicting_repeat = gate.submit(spool, "invoice.pdf", claimed=DocumentEnvelope.XML)
    assert correct.status == SecurityStatus.ADMITTED
    assert conflicting_repeat.status == SecurityStatus.REVIEW_REQUIRED
    assert gate.claim(conflicting_repeat.id) is None


def test_limits_reject_without_retaining_a_partial_original(
    tmp_path: Path, spool: Path
) -> None:
    (spool / "large.xml").write_bytes(b"<" + b"x" * 32)
    (spool / "a.xml").write_bytes(b"<first/>")
    (spool / "b.xml").write_bytes(b"<second/>")
    gate = AdmissionGate(
        tmp_path / "private" / "receipts.db",
        AdmissionPolicy(max_file_bytes=16, max_original_bytes=12),
    )

    large = gate.submit(spool, "large.xml")
    first = gate.submit(spool, "a.xml")
    repeat = gate.submit(spool, "a.xml")
    second = gate.submit(spool, "b.xml")

    assert large.reason == "DOCUMENT_TOO_LARGE" and large.sha256 is None
    assert first.sha256 is not None and repeat.id == first.id and repeat.duplicate
    assert second.reason == "ORIGINAL_QUOTA_REACHED" and second.sha256 is None
    assert gate.claim(large.id) is None and gate.claim(second.id) is None


def test_spool_rejects_path_indirection(tmp_path: Path, spool: Path) -> None:
    outside = tmp_path / "outside.xml"
    outside.write_bytes(b"<invoice/>")
    (spool / "linked.xml").symlink_to(outside)
    os.mkfifo(spool / "pipe.xml")
    linked_spool = tmp_path / "linked-spool"
    linked_spool.symlink_to(spool, target_is_directory=True)
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")

    for folder, name in (
        (spool, "../outside.xml"),
        (spool, "linked.xml"),
        (spool, "pipe.xml"),
        (linked_spool, "linked.xml"),
    ):
        receipt = gate.submit(folder, name)
        assert receipt.reason == "SOURCE_UNREADABLE" and receipt.sha256 is None
        assert gate.claim(receipt.id) is None


def test_truncated_read_never_yields_a_digest(
    tmp_path: Path, spool: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (spool / "incomplete.xml").write_bytes(b"<invoice/>")
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    monkeypatch.setattr("erechnung_ai.pilot.admission._read_bounded", lambda *_: b"<")
    receipt = gate.submit(spool, "incomplete.xml")

    assert receipt.reason == "SOURCE_CHANGED_DURING_CAPTURE"
    assert receipt.sha256 is None and gate.claim(receipt.id) is None


def test_hold_survives_replay_and_operator_recheck_is_versioned(
    tmp_path: Path, spool: Path
) -> None:
    (spool / "invoice.xml").write_bytes(b"<invoice/>")
    path = tmp_path / "private" / "receipts.db"
    first_gate = AdmissionGate(path, AdmissionPolicy(version="m2-v1"))
    first = first_gate.submit(spool, "invoice.xml")
    job = first_gate.claim(first.id)
    assert job is not None
    first_gate.finish(job, SecurityStatus.QUARANTINED, "SCREENING_HIT")

    upgraded = AdmissionGate(path, AdmissionPolicy(version="m2-v2"))
    replay = upgraded.submit(spool, "invoice.xml")
    assert replay.status == SecurityStatus.QUARANTINED and replay.policy == "m2-v1"
    assert upgraded.claim(replay.id) is None
    with pytest.raises(PermissionError):
        upgraded.reprocess(
            replay.id, replay.generation, Operator(identifier="ap", role="reviewer")
        )
    recheck = upgraded.reprocess(replay.id, replay.generation, OPERATOR)
    assert recheck.id == first.id and recheck.sha256 == first.sha256
    assert recheck.policy == "m2-v2" and recheck.generation == replay.generation + 1
    assert upgraded.claim(replay.id) is not None
    with pytest.raises(StaleWork):
        first_gate.finish(job, SecurityStatus.ADMITTED, "PROCESSED", b"{}")

    with closing(sqlite3.connect(path)) as connection:
        events = connection.execute(
            "SELECT reason, actor FROM pilot_security_events ORDER BY id"
        ).fetchall()
    assert ("SCREENING_HIT", None) in events
    assert ("OPERATOR_REPROCESS", "operator-1") in events
    assert "invoice.xml" not in repr(events)


def test_expired_work_defers_and_cannot_publish_output(
    tmp_path: Path, spool: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (spool / "invoice.xml").write_bytes(b"<invoice/>")
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    monkeypatch.setattr("erechnung_ai.pilot.admission.time", lambda: 10)
    receipt = gate.submit(spool, "invoice.xml")
    job = gate.claim(receipt.id, lease_seconds=2)
    assert job is not None
    monkeypatch.setattr("erechnung_ai.pilot.admission.time", lambda: 12)

    with pytest.raises(StaleWork):
        gate.finish(job, SecurityStatus.ADMITTED, "PROCESSED", b"{}")
    assert gate.claim(receipt.id) is None
    active = gate.receipt(receipt.id)
    assert active is not None and active.reason == "WORKER_LEASE_EXPIRED"
    assert active.status == SecurityStatus.DEFERRED
    assert gate.output(receipt.id) is None


def test_worker_result_survives_restart_and_audit_capacity_is_atomic(
    tmp_path: Path, spool: Path
) -> None:
    path = tmp_path / "private" / "receipts.db"
    gate = AdmissionGate(path, AdmissionPolicy(max_events=2))
    (spool / "invoice.xml").write_bytes(b"<invoice/>")
    (spool / "another.xml").write_bytes(b"<another/>")
    receipt = gate.submit(spool, "invoice.xml")
    claim = gate.claim(receipt.id)
    assert claim is not None
    result = gate.finish(claim, SecurityStatus.ADMITTED, "PROCESSED", b"{}")
    reopened = AdmissionGate(path, gate.policy)
    assert result.stage == SecurityStage.PROCESSING
    assert reopened.output(receipt.id) == b"{}"
    assert reopened.claim(receipt.id) is None
    with pytest.raises(CapacityReached):
        reopened.submit(spool, "another.xml")
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(
            "SELECT count(*) FROM pilot_admissions"
        ).fetchone() == (1,)
