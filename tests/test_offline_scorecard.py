import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_scorecard_keeps_ambiguous_values_unfilled_and_marks_session_simulated(
    tmp_path: Path,
) -> None:
    report = tmp_path / "scorecard.json"
    subprocess.run(
        [sys.executable, ROOT / "scripts/score_ap_pilot.py", "--output", report],
        cwd=ROOT,
        check=True,
    )
    results = json.loads(report.read_bytes())
    assert results["session"] == "scripted_synthetic"
    assert results["human_active_review_observations"] == 0
    rows = {case["id"]: case for case in results["cases"]}
    assert rows["dev-clear"]["manual"]["entered_fields"] == 8
    assert rows["dev-clear"]["assisted"]["entered_fields"] == 0
    assert "gross" in rows["hold-ambiguous"]["unresolved"]
    assert rows["hold-annotation"]["assisted"]["entered_fields"] == 8
