"""Assert frozen extraction and security evidence in the required repository check."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from erechnung_ai.pilot.admission import AdmissionGate, SecurityStatus
from erechnung_ai.pilot.evaluation import (
    evaluate_fields,
    evaluate_live_security,
    evaluate_saved,
    require_security_results,
)
from erechnung_ai.pilot.extraction import extract_text
from erechnung_ai.pilot.inference import PROMPT_SHA256
from erechnung_ai.pilot.worker import DockerProcess, WorkerReport, process_receipt

ROOT = Path(__file__).resolve().parents[1] / "samples/m2"
MODELS = {
    "qwen-2b": (
        "qwen3-vl:2b-instruct-q4_K_M",
        "afc393e3572c07db0bc84aa460d928a16c75f3fbb9ca9e0dccc4fbd2dafb573e",
    ),
    "qwen-4b": (
        "qwen3-vl:4b-instruct-q4_K_M",
        "84f7ed8042fa7cdbd902f7dcb7d0370e032095047cc3244179f263b77b5bc318",
    ),
}
WORKER_CHECKS = {
    "test_frozen_security_corpus_checks_stage_authority",
    "test_real_scanner_quarantines_harmless_signal_before_parsing",
    "test_real_profile_has_no_host_files_or_network",
}
REVIEW_CHECKS = {
    "test_german_review_entry_point_applies_role_revision_and_safe_preview",
    "test_approved_extf_bytes_persist_once_and_new_holds_prevent_download",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-image", required=True)
    parser.add_argument("--worker-junit", type=Path, required=True)
    parser.add_argument("--review-junit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require_security_results(args.worker_junit, WORKER_CHECKS)
    require_security_results(args.review_junit, REVIEW_CHECKS)
    manifest = (ROOT / "manifest.json").read_bytes()
    security_manifest = (ROOT / "security/manifest.json").read_bytes()
    live = json.loads((ROOT / "evidence/security-live.json").read_bytes())
    if (live["model"], live["model_digest"]) != MODELS["qwen-2b"] or live[
        "prompt_sha256"
    ] != PROMPT_SHA256:
        raise ValueError("Live security runtime or prompt revision changed")
    security = evaluate_live_security(security_manifest, live)
    benchmark = Path(__file__).with_name("evaluate_m2_models.py").read_bytes()
    summaries = {}
    for key, model in MODELS.items():
        evidence = json.loads((ROOT / "evidence" / f"{key}.json").read_bytes())
        if (evidence["model"], evidence["model_digest"]) != model:
            raise ValueError(f"{key}: pinned model revision changed")
        if evidence["evaluator_sha256"] != sha256(benchmark).hexdigest():
            raise ValueError(f"{key}: benchmark evaluator revision changed")
        summaries[key] = {
            "model": model[0],
            "digest": model[1],
            "machine": evidence["machine"],
            "platform": evidence["platform"],
            "sampled_peak_runtime_mib": evidence["sampled_peak_runtime_mib"],
            "by_split_and_lane": evaluate_saved(manifest, evidence),
        }

    worker = DockerProcess(
        Path("/var/run/docker.sock"), args.worker_image, synthetic=True
    )
    with TemporaryDirectory(prefix="erechnung-gate-") as scratch:
        gate = AdmissionGate(Path(scratch) / "receipts.sqlite3")
        rows = []
        for fixture in json.loads(manifest)["cases"]:
            name = fixture["file"]
            if (
                Path(name).name != name
                or sha256((ROOT / name).read_bytes()).hexdigest() != fixture["sha256"]
            ):
                raise ValueError(f"{fixture['id']}: frozen fixture changed")
            receipt = gate.submit(ROOT, name)
            state = process_receipt(gate, receipt.id, worker)
            if state is None or state.status != SecurityStatus.ADMITTED:
                raise ValueError(
                    f"{fixture['id']}: supported public fixture failed screening"
                )
            output = gate.output(receipt.id)
            if output is None:
                raise ValueError(f"{fixture['id']}: missing screened worker result")
            report = WorkerReport.model_validate_json(output)
            expected = "scan" if fixture["lane"] == "scan" else "plain_pdf"
            if (
                report.document_format != expected
                or len(report.pages) != fixture["pages"]
            ):
                raise ValueError(f"{fixture['id']}: unexpected worker routing")
            started = perf_counter()
            draft = extract_text(report)
            elapsed_ms = (perf_counter() - started) * 1000
            score = evaluate_fields(
                draft, fixture["fields"], fixture["expected_disposition"]
            ).model_dump(mode="json")
            rows.append(
                {
                    "id": fixture["id"],
                    "split": fixture["split"],
                    "lane": fixture["lane"],
                    "status": draft.status,
                    "baseline_status": draft.status,
                    "duration_ms": elapsed_ms,
                    "text": score,
                    "model": score,
                }
            )
    deterministic = evaluate_saved(
        manifest,
        {
            "dataset_sha256": sha256(manifest).hexdigest(),
            "prompt_sha256": PROMPT_SHA256,
            "cases": rows,
        },
    )
    result = {
        "dataset_sha256": sha256(manifest).hexdigest(),
        "prompt_sha256": PROMPT_SHA256,
        "benchmark_evaluator_sha256": sha256(benchmark).hexdigest(),
        "gate_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "worker_image": args.worker_image,
        "worker_policy": gate.policy.version,
        "scanner_snapshot": "synthetic-canary-v1",
        "security_tests": sorted(WORKER_CHECKS | REVIEW_CHECKS),
        "security_manifest_sha256": sha256(security_manifest).hexdigest(),
        "live_security_outcomes": security,
        "frozen_predictions": summaries,
        "current_text": {
            group: {
                key.removeprefix("text_"): value
                for key, value in values.items()
                if not key.startswith("model_")
            }
            for group, values in deterministic.items()
        },
    }
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for name, group in result["current_text"].items():
        print(
            name,
            f"{group['field_and_page_exact']}/{group['field_checks']} field and page checks",
        )


if __name__ == "__main__":
    main()
