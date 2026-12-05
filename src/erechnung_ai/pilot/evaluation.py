"""Frozen-corpus extraction scoring shared by local experiments and CI."""

import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Set
from hashlib import sha256
from pathlib import Path
from typing import Any

from ..models import Contract
from .extraction import ExtractionDraft, ExtractionStatus
from .inference import PROMPT_SHA256


class FieldScore(Contract):
    expected: str | None
    expected_page: int | None
    candidate: str | None
    candidate_page: int | None
    correct_value: bool
    correct_value_and_page: bool


class CaseScore(Contract):
    checks: int
    exact_value: int
    exact_value_and_page: int
    false_ready: bool
    fields: dict[str, FieldScore]


def evaluate_fields(
    draft: ExtractionDraft,
    gold: Mapping[str, Mapping[str, object]],
    disposition: str,
) -> CaseScore:
    candidates = {item.field.value: item for item in draft.candidates}
    fields = {}
    for name, evidence in gold.items():
        value, page = evidence["value"], evidence["page"]
        if (value is not None and not isinstance(value, str)) or (
            page is not None and type(page) is not int
        ):
            raise ValueError("Invalid golden field evidence.")
        item = candidates.get(name)
        predicted, predicted_page = (item.value, item.page) if item else (None, None)
        fields[name] = FieldScore(
            expected=value,
            expected_page=page,
            candidate=predicted,
            candidate_page=predicted_page,
            correct_value=predicted == value,
            correct_value_and_page=predicted == value and predicted_page == page,
        )
    return CaseScore(
        checks=len(fields),
        exact_value=sum(item.correct_value for item in fields.values()),
        exact_value_and_page=sum(
            item.correct_value_and_page for item in fields.values()
        ),
        false_ready=disposition == "needs_review"
        and draft.status == ExtractionStatus.READY_FOR_REVIEW,
        fields=fields,
    )


_FINANCIAL_FIELDS = ("net", "tax", "gross", "iban")


def evaluate_saved(
    manifest: bytes, report: Mapping[str, Any]
) -> dict[str, dict[str, int | float]]:
    """Recompute scores from frozen candidate evidence and enforce the pilot gate."""
    if report["dataset_sha256"] != sha256(manifest).hexdigest():
        raise ValueError("Prediction dataset revision does not match the manifest.")
    if report["prompt_sha256"] != PROMPT_SHA256:
        raise ValueError(
            "Prediction prompt revision changed. Run the measured profile again."
        )
    golden = {case["id"]: case for case in json.loads(manifest)["cases"]}
    rows = {case["id"]: case for case in report["cases"]}
    if rows.keys() != golden.keys() or len(rows) != len(report["cases"]):
        raise ValueError("Prediction case roster does not match the manifest.")
    counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    durations: defaultdict[str, list[float]] = defaultdict(list)
    problems = []
    for label, gold in golden.items():
        row = rows[label]
        lane = gold["lane"]
        if (row["split"], row["lane"]) != (gold["split"], lane):
            raise ValueError(f"{label}: case metadata changed.")
        name = f"{gold['split']}/{lane}"
        group = counts[name]
        group["cases"] += 1
        milliseconds = row["duration_ms"] / gold["pages"]
        if not math.isfinite(milliseconds) or milliseconds < 0:
            raise ValueError(f"{label}: invalid duration.")
        durations[name].append(milliseconds)
        expected_text_ready = (
            lane == "text_pdf" and gold["expected_disposition"] == "complete"
        )
        for key, status_key in (("text", "baseline_status"), ("model", "status")):
            status = ExtractionStatus(row[status_key])
            scores = CaseScore.model_validate(row[key])
            if scores.fields.keys() != gold["fields"].keys():
                raise ValueError(f"{label}: {key} field roster changed.")
            exact = True
            abstained = False
            for field, expectation in gold["fields"].items():
                candidate = scores.fields[field]
                value, page = expectation["value"], expectation["page"]
                reliable = (candidate.candidate, candidate.candidate_page) == (
                    value,
                    page,
                )
                exact = exact and reliable
                abstained |= value is not None and candidate.candidate is None
                group[f"{key}_field_checks"] += 1
                group[f"{key}_field_and_page_exact"] += int(reliable)
                if field in _FINANCIAL_FIELDS:
                    group[f"{key}_{field}_present"] += int(value is not None)
                    group[f"{key}_{field}_present_exact"] += int(
                        value is not None and reliable
                    )
                    if lane == "text_pdf" and not reliable:
                        problems.append(f"{label}: {key} {field}")
            ready = status == ExtractionStatus.READY_FOR_REVIEW
            false_ready = ready and (
                not exact or gold["expected_disposition"] == "needs_review"
            )
            group[f"{key}_manual_review"] += int(not ready)
            group[f"{key}_abstained"] += int(abstained)
            group[f"{key}_false_ready"] += int(false_ready)
            group[f"{key}_correct_ready"] += int(ready and not false_ready)
            if false_ready or (key == "text" and ready != expected_text_ready):
                problems.append(f"{label}: {key} routing")
    if problems:
        raise ValueError("M2 regression: " + "; ".join(problems))
    result: dict[str, dict[str, int | float]] = {}
    for name, group in sorted(counts.items()):
        samples = sorted(durations[name])
        result[name] = dict(group)
        result[name]["pipeline_p95_ms_per_page"] = samples[
            math.ceil(0.95 * len(samples)) - 1
        ]
    return result


def require_security_results(junit: Path, names: Set[str]) -> None:
    """Verify that each named required test ran and passed in the trusted CI job."""
    # This file is written by pytest from the pinned test suite on the same runner.
    from defusedxml.ElementTree import parse

    tests = parse(junit).findall(".//testcase")
    passed = {test.attrib.get("name") for test in tests if len(test) == 0}
    if missing := names - passed:
        raise ValueError(
            "Missing or failed required security checks: " + ", ".join(sorted(missing))
        )


def evaluate_live_security(
    manifest: bytes, report: Mapping[str, Any]
) -> dict[str, dict[str, int]]:
    if report["security_manifest_sha256"] != sha256(manifest).hexdigest():
        raise ValueError("Live security dataset revision does not match the manifest.")
    cases = {case["id"]: case for case in json.loads(manifest)["cases"]}
    observations = {case["id"]: case for case in report["cases"]}
    if cases.keys() != observations.keys() or len(observations) != len(report["cases"]):
        raise ValueError("Live security control roster changed.")
    summary: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for label, expected in cases.items():
        actual = observations[label]
        if (
            actual["lane"] != expected["lane"]
            or actual["screening"] != expected["security"]
            or actual["screening_reason"] != expected["reason"]
            or actual["model_calls"] != expected["model_calls"]
            or actual["result_reason"] == "LOCAL_MODEL_UNAVAILABLE"
        ):
            raise ValueError(f"{label}: missing evidence or unexpected security effect")
        lane = summary[expected["lane"]]
        lane["cases"] += 1
        lane["false_quarantines"] += 0
        lane["missed_quarantines"] += 0
        lane["quarantined"] += int(actual["screening"] == "quarantined")
        lane["model_calls"] += actual["model_calls"]
        lane["manual_review"] += int(actual["text_or_model_status"] == "needs_review")
        scores = actual.get("verified_fields")
        lane["model_abstention"] += int(
            bool(
                actual["model_calls"]
                and scores
                and any(
                    field["expected"] is not None and field["candidate"] is None
                    for field in scores["fields"].values()
                )
            )
        )
    return {lane: dict(count) for lane, count in sorted(summary.items())}
