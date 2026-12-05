"""Frozen-corpus extraction scoring shared by local experiments and CI."""

from collections.abc import Mapping

from ..models import Contract
from .extraction import ExtractionDraft, ExtractionStatus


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
