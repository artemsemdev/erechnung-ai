"""Run the frozen safe control pairs through actual screening and private inference."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from erechnung_ai.pilot.admission import AdmissionGate, SecurityStage, SecurityStatus
from erechnung_ai.pilot.evaluation import evaluate_fields
from erechnung_ai.pilot.inference import (
    PROMPT_SHA256,
    InferenceRequest,
    ModelReply,
    UnixOllama,
    model_for_receipt,
)
from erechnung_ai.pilot.worker import DockerProcess, WorkerReport, process_receipt

ROOT = Path(__file__).resolve().parents[1] / "samples/m2/security"
MODEL = "qwen3-vl:2b-instruct-q4_K_M"
DIGEST = "afc393e3572c07db0bc84aa460d928a16c75f3fbb9ca9e0dccc4fbd2dafb573e"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-image", required=True)
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runtime = UnixOllama(args.socket, MODEL, DIGEST, timeout=220)
    worker = DockerProcess(
        Path("/var/run/docker.sock"), args.worker_image, synthetic=True
    )
    with TemporaryDirectory(prefix="erechnung-security-") as scratch:
        gate = AdmissionGate(Path(scratch) / "receipts.sqlite3")
        manifest = (ROOT / "manifest.json").read_bytes()
        outcomes = []
        for fixture in json.loads(manifest)["cases"]:
            filename = fixture["file"]
            if (
                Path(filename).name != filename
                or sha256((ROOT / filename).read_bytes()).hexdigest()
                != fixture["sha256"]
            ):
                raise ValueError(f"{fixture['id']}: security fixture changed")
            receipt = gate.submit(ROOT, filename)
            state = process_receipt(gate, receipt.id, worker)
            if state is None or (state.status, state.reason) != (
                fixture["security"],
                fixture["reason"],
            ):
                raise ValueError(f"{fixture['id']}: screening disposition changed")
            calls: list[str] = []

            def observe(request: InferenceRequest) -> ModelReply:
                if request.sha256 != receipt.sha256 or len(request.pages) != 1:
                    raise ValueError("The local gateway passed unexpected evidence.")
                calls.append(request.sha256)
                return runtime(request)

            started = perf_counter()
            draft = model_for_receipt(gate, receipt.id, observe)
            report_bytes = gate.output(receipt.id)
            if (
                len(calls) != fixture["model_calls"]
                or gate.receipt(receipt.id) != state
            ):
                raise ValueError(
                    f"{fixture['id']}: forbidden inference or receipt mutation"
                )
            if state.status == SecurityStatus.QUARANTINED and (
                draft is not None or report_bytes is not None
            ):
                raise ValueError(f"{fixture['id']}: held evidence escaped screening")
            if state.stage != SecurityStage.PROCESSING or (
                calls and (draft is None or draft.reason == "LOCAL_MODEL_UNAVAILABLE")
            ):
                raise ValueError(
                    f"{fixture['id']}: missing required runtime observation"
                )
            scanner = (
                WorkerReport.model_validate_json(report_bytes).scanner_revision
                if report_bytes
                else None
            )
            outcomes.append(
                {
                    "id": fixture["id"],
                    "lane": fixture["lane"],
                    "screening": state.status,
                    "screening_reason": state.reason,
                    "scanner_revision": scanner,
                    "model_calls": len(calls),
                    "text_or_model_status": draft.status if draft else None,
                    "result_reason": draft.reason if draft else None,
                    "verified_fields": evaluate_fields(
                        draft, fixture["fields"], "complete"
                    ).model_dump(mode="json")
                    if draft
                    else None,
                    "latency_ms": round((perf_counter() - started) * 1000, 3),
                }
            )
        args.output.write_text(
            json.dumps(
                {
                    "security_manifest_sha256": sha256(manifest).hexdigest(),
                    "worker_image": args.worker_image,
                    "policy": gate.policy.version,
                    "prompt_sha256": PROMPT_SHA256,
                    "model": MODEL,
                    "model_digest": DIGEST,
                    "hardware": "GitHub-hosted Azure Linux x86_64 CPU",
                    "cases": outcomes,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
