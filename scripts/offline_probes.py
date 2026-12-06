"""Run bounded local controls only on the synthetic rehearsal state."""

import argparse
import json
import os
import socket
import sqlite3
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any

from erechnung_ai.pilot.admission import AdmissionGate, SecurityStatus
from erechnung_ai.pilot.inference import UnixOllama, model_for_receipt


def disk_recovery(scratch: Path) -> dict[str, Any]:
    info = os.statvfs(scratch)
    if info.f_blocks * info.f_frsize > 2 * 1024 * 1024:
        raise ValueError("The disk probe needs a dedicated constrained filesystem.")
    spool = Path("/tmp/probe-spool")
    spool.mkdir(mode=0o700)
    (spool / "small.xml").write_bytes(b"<SyntheticProbe/>")
    (spool / "large.xml").write_bytes(
        b"<SyntheticProbe>" + b"x" * (2 * 1024 * 1024) + b"</SyntheticProbe>"
    )
    gate = AdmissionGate(scratch / "private/receipts.db")
    prior = gate.submit(spool, "small.xml")
    try:
        gate.submit(spool, "large.xml")
    except sqlite3.OperationalError as error:
        if error.sqlite_errorname != "SQLITE_FULL":
            raise
    else:
        raise ValueError(
            "The constrained filesystem did not exercise disk-full behavior."
        )
    (spool / "next.xml").write_bytes(b"<SyntheticProbe recovered='yes'/>")
    resumed = AdmissionGate(gate.path)
    assert resumed.receipt(prior.id) == prior and len(resumed.receipts()) == 1
    assert resumed.submit(spool, "next.xml").status == SecurityStatus.ADMITTED
    return {
        "result": "SQLITE_FULL",
        "prior_receipts_preserved": 1,
        "recovery_writes": 1,
    }


def burst(scratch: Path) -> dict[str, Any]:
    spool = scratch / "burst-spool"
    spool.mkdir(mode=0o700)
    gate = AdmissionGate(scratch / "burst-private/receipts.db")
    pending = []
    started = perf_counter()
    for index in range(500):
        name = f"control-{index:03d}.xml"
        (spool / name).write_bytes(
            f'<SyntheticQueueControl number="{index}"/>'.encode()
        )
        receipt = gate.submit(spool, name)
        assert receipt.status == SecurityStatus.ADMITTED
        pending.append((receipt.id, perf_counter()))
    ingestion = perf_counter() - started
    started = perf_counter()
    ages = []
    for identifier, arrived_at in pending:
        ages.append(perf_counter() - arrived_at)
        job = gate.claim(identifier)
        assert job is not None
        result = gate.finish(job, SecurityStatus.UNSUPPORTED, "SYNTHETIC_QUEUE_CONTROL")
        assert (
            result.status == SecurityStatus.UNSUPPORTED
            and gate.claim(identifier) is None
        )
    drain = perf_counter() - started
    return {
        "driver": "SQLite admission and lease transactions with synthetic worker completions",
        "arrived": 500,
        "completed": 500,
        "retries": 0,
        "intake_seconds": round(ingestion, 3),
        "drain_seconds": round(drain, 3),
        "max_queue_age_seconds": round(max(ages), 3),
        "completion_rate_per_second": round(500 / max(drain, 0.0001), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("disk", "burst", "model", "isolation", "original")
    )
    parser.add_argument("--scratch", type=Path, default=Path("/probe"))
    parser.add_argument("--receipt")
    args = parser.parse_args()
    try:
        if args.action == "disk":
            result = disk_recovery(args.scratch)
        elif args.action == "burst":
            result = burst(args.scratch)
        elif args.action == "isolation":
            assert {name for _, name in socket.if_nameindex()} == {"lo"}
            assert not (Path("/state") / "fixture-host-sentinel.txt").exists()
            try:
                connection = socket.create_connection(("192.0.2.1", 443), timeout=0.25)
            except OSError:
                result = {
                    "interfaces": ["lo"],
                    "egress": "denied",
                    "host_file": "absent",
                }
            else:
                connection.close()
                raise ValueError(
                    "Unexpected external connection in the isolated probe."
                )
        elif args.action == "model":
            gate = AdmissionGate(Path("/state/pilot/admission.sqlite3"))
            active = model_for_receipt(
                gate,
                args.receipt,
                UnixOllama(Path("/state/no-inference.sock"), "qwen3-vl:2b", "0" * 64),
            )
            assert active is not None and active.reason == "LOCAL_MODEL_UNAVAILABLE"
            result = {"reason": active.reason, "status": active.status}
        else:
            with sqlite3.connect("/state/pilot/admission.sqlite3") as database:
                original, status = database.execute(
                    "SELECT original,status FROM pilot_admissions WHERE id=?",
                    (args.receipt,),
                ).fetchone()
            result = {"sha256": sha256(original).hexdigest(), "status": status}
    except (ValueError, AssertionError) as error:
        raise SystemExit(str(error) or "A rehearsal assertion failed.") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
