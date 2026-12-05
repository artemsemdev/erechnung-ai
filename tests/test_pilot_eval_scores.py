from erechnung_ai.pilot.evaluation import evaluate_fields
from erechnung_ai.pilot.extraction import (
    Candidate,
    ExtractionDraft,
    ExtractionStatus,
    FieldName,
)


def test_score_counts_exact_value_and_page_separately_and_no_unearned_readiness() -> (
    None
):
    draft = ExtractionDraft(
        sha256="1" * 64,
        status=ExtractionStatus.READY_FOR_REVIEW,
        reason="FIXTURE",
        candidates=(
            Candidate(
                field=FieldName.GROSS,
                value="119.00",
                page=2,
                quote="Gesamtbetrag: 119,00 EUR",
            ),
        ),
    )
    observed = evaluate_fields(
        draft,
        {
            "gross": {"value": "119.00", "page": 1},
            "iban": {"value": None, "page": None},
        },
        "needs_review",
    )
    assert (
        observed.checks == 2
        and observed.exact_value == 2
        and observed.exact_value_and_page == 1
    )
    assert observed.false_ready
    assert observed.fields["gross"].candidate_page == 2
    assert observed.fields["iban"].correct_value_and_page
