"""Compare a provisioned local model to digital text on the frozen public corpus."""

import argparse
import json
import platform
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any

from erechnung_ai.classify import classify
from erechnung_ai.pilot.admission import SecurityStatus
from erechnung_ai.pilot.evaluation import evaluate_fields
from erechnung_ai.pilot.extraction import extract_text
from erechnung_ai.pilot.inference import PROMPT_SHA256, UnixOllama, extract_with_model
from erechnung_ai.pilot.worker import WorkerReport, render_visual

ROOT = Path(__file__).resolve().parents[1] / "samples/m2"


def _fixture(case: dict[str, Any]) -> WorkerReport:
    filename = case["file"]
    if not isinstance(filename, str) or not re.fullmatch(r"[a-z0-9-]+\.pdf", filename):
        raise ValueError("The evaluator accepts named public corpus fixtures only.")
    original = (ROOT / filename).read_bytes()
    digest = sha256(original).hexdigest()
    if digest != case["sha256"]:
        raise ValueError(f"Fixture changed: {filename}")
    doc = classify(original, pilot=True)
    if doc.finding is not None or not doc.visual_text:
        raise ValueError(f"Fixture has no visual evidence: {filename}")
    with TemporaryDirectory() as directory:
        sample = Path(directory) / "fixture.pdf"
        sample.write_bytes(original)
        pages = render_visual(sample, doc.visual_text)
    return WorkerReport(
        sha256=digest,
        status=SecurityStatus.ADMITTED,
        reason="VISUAL_READY",
        scanner_revision="frozen-public-corpus",
        document_format=doc.format,
        pages=pages,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--memory-log", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = (ROOT / "manifest.json").read_bytes()
    suite = json.loads(manifest)
    runtime = UnixOllama(args.socket, args.model, args.digest, timeout=220)
    rows = []
    for case in suite["cases"]:
        report = _fixture(case)
        baseline = extract_text(report)
        start = perf_counter()
        result = extract_with_model(report, runtime)
        duration_ms = round((perf_counter() - start) * 1000, 3)
        rows.append(
            {
                "id": case["id"],
                "split": case["split"],
                "lane": case["lane"],
                "duration_ms": duration_ms,
                "status": result.status,
                "reason": result.reason,
                "baseline_status": baseline.status,
                "baseline_reason": baseline.reason,
                "text": evaluate_fields(
                    baseline, case["fields"], case["expected_disposition"]
                ).model_dump(mode="json"),
                "model": evaluate_fields(
                    result, case["fields"], case["expected_disposition"]
                ).model_dump(mode="json"),
            }
        )
        print(case["id"], result.reason, f"{duration_ms} ms", flush=True)
    memory: list[float] = []
    if args.memory_log and args.memory_log.is_file():
        for line in args.memory_log.read_text().splitlines():
            sample = re.match(r"([0-9.]+)([KMG]iB)\s*/", line)
            if sample:
                memory.append(
                    float(sample[1])
                    * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024}[sample[2]]
                )
    summary = {
        "model": args.model,
        "model_digest": args.digest,
        "prompt_sha256": PROMPT_SHA256,
        "dataset_sha256": sha256(manifest).hexdigest(),
        "evaluator_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "machine": platform.machine(),
        "platform": platform.platform(),
        "sampled_peak_runtime_mib": max(memory) if memory else None,
        "cases": rows,
    }
    args.output.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if not any(
        row["baseline_status"] == "needs_fallback"
        and row["reason"] != "LOCAL_MODEL_UNAVAILABLE"
        for row in rows
    ):
        raise SystemExit("The local runtime produced no usable transport evidence.")


if __name__ == "__main__":
    main()
