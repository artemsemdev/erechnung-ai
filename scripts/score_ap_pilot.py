"""Score paired synthetic manual and assisted form-entry replays."""

import argparse
import json
import platform
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Any
from urllib.parse import parse_qsl, urlencode

ROOT = Path(__file__).resolve().parents[1]
CASE_IDS = ("dev-clear", "hold-ambiguous", "hold-annotation")
REPETITIONS = 101


def replay(gold: dict[str, Any], proposals: dict[str, Any]) -> dict[str, Any]:
    timings = []
    entered = corrections = confirmations = 0
    for _run in range(REPETITIONS):
        start = perf_counter_ns()
        values = {}
        entered = corrections = confirmations = 0
        for name, field in gold.items():
            value = field["value"]
            candidate = proposals.get(name, {})
            if candidate.get("candidate") is not None:
                if (candidate["candidate"], candidate["candidate_page"]) == (
                    value,
                    field["page"],
                ):
                    confirmations += 1
                    values[name] = candidate["candidate"]
                    continue
                corrections += 1
            if value is not None:
                values[name] = value
                entered += 1
        decoded = dict(parse_qsl(urlencode(values)))
        timings.append(perf_counter_ns() - start)
        if decoded != {
            name: field["value"]
            for name, field in gold.items()
            if field["value"] is not None
        }:
            raise ValueError("The replay changed a reviewed field.")
    return {
        "entered_fields": entered,
        "confirmed_prefills": confirmations,
        "incorrect_prefills_corrected": corrections,
        "median_scripted_form_us": round(median(timings) / 1000, 3),
        "timed_repetitions": REPETITIONS,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = ROOT / "samples/m2"
    manifest = (root / "manifest.json").read_bytes()
    baseline = json.loads((root / "evidence/qwen-2b.json").read_bytes())
    if baseline["dataset_sha256"] != sha256(manifest).hexdigest():
        raise ValueError("Baseline evidence came from a different fixture version.")
    labels = {case["id"]: case for case in json.loads(manifest)["cases"]}
    predicted = {case["id"]: case for case in baseline["cases"]}
    offline_path = ROOT / "samples/m3/evidence/offline-rehearsal.json"
    operations = json.loads(offline_path.read_bytes())
    cases = []
    for case in CASE_IDS:
        fields = labels[case]["fields"]
        cases.append(
            {
                "id": case,
                "lane": labels[case]["lane"],
                "split": labels[case]["split"],
                "manual": replay(fields, {}),
                "assisted": replay(fields, predicted[case]["text"]["fields"]),
                "unresolved": sorted(
                    name for name, field in fields.items() if field["value"] is None
                ),
            }
        )
    result = {
        "session": "scripted_synthetic",
        "machine": platform.machine(),
        "runtime": platform.python_version(),
        "human_active_review_observations": 0,
        "dataset_sha256": baseline["dataset_sha256"],
        "offline_evidence_sha256": sha256(offline_path.read_bytes()).hexdigest(),
        "scripted_application_review_seconds": operations["scripted_review_seconds"],
        "cases": cases,
    }
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
