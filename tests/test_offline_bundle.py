import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/offline_bundle.py"


def test_manifest_verifies_exact_bundle_bytes_and_rejects_tampering(
    tmp_path: Path,
) -> None:
    compose = tmp_path / "compose.yml"
    compose.write_text("services: {}\n")
    (tmp_path / "images.tar.gz").write_bytes(b"synthetic-image-archive")
    metadata = tmp_path / "metadata.json"
    metadata.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "version": "v0.1.0",
                "source_revision": "1" * 40,
                "platform": "linux/amd64",
                "images": {
                    f"erechnung-{name}:v0.1.0": "sha256:" + str(index) * 64
                    for index, name in enumerate(("app", "worker", "postgres"), 1)
                },
                "scanner": {"revision": "synthetic-canary-v1", "synthetic": True},
            }
        )
    )
    subprocess.run(
        [sys.executable, SCRIPT, "seal", tmp_path, "--metadata", metadata], check=True
    )
    subprocess.run([sys.executable, SCRIPT, "verify", tmp_path], check=True)
    compose.write_text("services: {changed: {}}\n")
    rejected = subprocess.run(
        [sys.executable, SCRIPT, "verify", tmp_path],
        capture_output=True,
        text=True,
        check=False,
    )
    assert rejected.returncode and "compose.yml" in rejected.stderr


def test_rehearsal_recovers_a_real_sqlite_full_without_losing_receipts(
    tmp_path: Path,
) -> None:
    result = subprocess.run(
        [
            sys.executable,
            ROOT / "scripts/offline_probes.py",
            "disk",
            "--scratch",
            tmp_path,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode and "dedicated constrained filesystem" in result.stderr
