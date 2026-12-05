import json
from pathlib import Path

import pytest

from erechnung_ai.pilot.evaluation import evaluate_saved, require_security_results

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "samples/m2/manifest.json"
EVIDENCE = ROOT / "samples/m2/evidence"


def test_frozen_prediction_gate_recomputes_scores_and_rejects_a_critical_regression() -> (
    None
):
    report = json.loads((EVIDENCE / "qwen-2b.json").read_bytes())
    summary = evaluate_saved(MANIFEST.read_bytes(), report)
    assert summary["held-out/scan"]["model_gross_present_exact"] == 0
    assert summary["held-out/text_pdf"]["model_iban_present_exact"] == 3
    assert summary["development/text_pdf"]["model_correct_ready"] == 2
    report["cases"][0]["model"]["fields"]["gross"]["candidate"] = "0.01"
    with pytest.raises(ValueError, match=r"dev-clear.*gross"):
        evaluate_saved(MANIFEST.read_bytes(), report)


def test_saved_cases_cannot_be_missing_extra_or_relabelled() -> None:
    report = json.loads((EVIDENCE / "qwen-2b.json").read_bytes())
    report["cases"].pop()
    with pytest.raises(ValueError, match="case roster"):
        evaluate_saved(MANIFEST.read_bytes(), report)


def test_security_gate_rejects_skipped_required_effect_check(tmp_path: Path) -> None:
    junit = tmp_path / "worker.xml"
    junit.write_text(
        '<testsuites><testsuite><testcase name="required_control"/></testsuite></testsuites>'
    )
    require_security_results(junit, {"required_control"})
    junit.write_text(
        '<testsuites><testsuite><testcase name="required_control"><skipped/></testcase></testsuite></testsuites>'
    )
    with pytest.raises(ValueError, match="required_control"):
        require_security_results(junit, {"required_control"})
