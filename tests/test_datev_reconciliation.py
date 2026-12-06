import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "samples/m2/EXTF_Buchungsstapel.synthetic.csv"
SOURCE = ROOT / "samples/m2/dev-scan.pdf"


@pytest.fixture
def observation() -> dict[str, Any]:
    return {
        "evidence_kind": "rehearsal",
        "product": "Synthetic reconciliation fixture",
        "product_version": "1",
        "importer": "Manual comparison fixture",
        "run_date": "2026-12-06",
        "operator_role": "Test operator",
        "evidence_reference": "synthetic-session",
        "batch_sha256": sha256(BATCH.read_bytes()).hexdigest(),
        "accepted_rows": 1,
        "errors": [],
        "warnings": [{"code": "fixture-warning", "disposition": "reviewed"}],
        "row_reference": "fixture-batch/1",
        "amount": "119.00",
        "direction": "S",
        "currency": "EUR",
        "account": "9901",
        "contra_account": "9911",
        "tax_key": "91",
        "document_date": "2026-03-10",
        "document_reference": "SYN-APR-1",
        "cost_center": "OFFICE",
        "trace_method": "local_register",
        "receipt_id": "0" * 32,
        "source_sha256": sha256(SOURCE.read_bytes()).hexdigest(),
    }


def reconcile(
    tmp_path: Path, observation: dict[str, Any], *, batch: Path = BATCH
) -> subprocess.CompletedProcess[str]:
    evidence = tmp_path / "operator.json"
    evidence.write_text(json.dumps(observation), encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            ROOT / "scripts/reconcile_datev_import.py",
            batch,
            SOURCE,
            evidence,
        ],
        capture_output=True,
        check=False,
        text=True,
    )


def test_rehearsal_matches_bytes_values_and_retained_source(
    tmp_path: Path, observation: dict[str, Any]
) -> None:
    result = reconcile(tmp_path, observation)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "evidence_kind": "rehearsal",
        "matched_rows": 1,
        "result": "matched",
        "reviewed_warnings": 1,
        "trace_method": "local_register",
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("batch_sha256", "a" * 64),
        ("source_sha256", "b" * 64),
        ("receipt_id", "9" * 32),
        ("accepted_rows", 2),
        ("amount", "119.01"),
        ("tax_key", "92"),
        ("account", "9201"),
        ("document_date", "2025-03-10"),
        ("errors", ["rejected"]),
        ("warnings", [{"code": "review-needed", "disposition": "open"}]),
    ],
)
def test_mismatches_and_unreviewed_diagnostics_stop_the_handoff(
    tmp_path: Path, observation: dict[str, Any], field: str, value: object
) -> None:
    observation[field] = value
    result = reconcile(tmp_path, observation)
    assert result.returncode == 1, result.stdout
    assert field in result.stderr
    assert not result.stdout


def test_malformed_batch_is_rejected_even_when_its_digest_matches(
    tmp_path: Path, observation: dict[str, Any]
) -> None:
    batch = tmp_path / "EXTF_bad.csv"
    batch.write_bytes(BATCH.read_bytes().replace(b'"EXTF";700;', b'"EXTF";600;', 1))
    observation["batch_sha256"] = sha256(batch.read_bytes()).hexdigest()
    result = reconcile(tmp_path, observation, batch=batch)
    assert result.returncode == 1
    assert "EXTF" in result.stderr


def test_real_run_label_requires_a_named_environment_and_operator_record(
    tmp_path: Path, observation: dict[str, Any]
) -> None:
    observation.update(evidence_kind="datev_test", evidence_reference="")
    result = reconcile(tmp_path, observation)
    assert result.returncode == 1
    assert "evidence_reference" in result.stderr
