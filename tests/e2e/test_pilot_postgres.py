import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import pytest

from erechnung_ai.models import Invoice, Totals
from erechnung_ai.pilot.review import (
    ReviewConflict,
    ReviewDraft,
    ReviewRepository,
    ReviewStatus,
    ReviewWorkflow,
)

pytestmark = [pytest.mark.integration, pytest.mark.reviewdb]


@pytest.fixture(scope="module")
def dsn() -> str:
    value = os.getenv("ERECHNUNG_REVIEW_TEST_DSN")
    assert value, "Set ERECHNUNG_REVIEW_TEST_DSN to an empty test database."
    ReviewRepository(value).setup()
    ReviewWorkflow(value).setup()
    return value


def draft() -> ReviewDraft:
    return ReviewDraft(
        receipt_id=uuid4().hex,
        sha256="1" * 64,
        invoice=Invoice(invoice_id="SYN-01", totals=Totals(gross=Decimal("119.00"))),
    )


def test_postgres_graph_resumes_after_restart_and_effect_replay(dsn: str) -> None:
    document = draft()
    initial = ReviewRepository(dsn).open(document)
    assert initial.revision == 1 and initial.status == ReviewStatus.PENDING
    assert ReviewWorkflow(dsn).park(initial)
    assert ReviewWorkflow(dsn).parked(document.receipt_id, initial.revision)
    repository = ReviewRepository(dsn)
    assert repository.get(document.receipt_id) == initial
    approved = repository.decide(
        document.receipt_id, 1, "ap-1", "approve-001", ReviewStatus.APPROVED, "2" * 64
    )
    assert (
        approved.status == ReviewStatus.APPROVED
        and approved.approval_context == "2" * 64
    )
    assert ReviewWorkflow(dsn).sync(approved)
    assert ReviewWorkflow(dsn).sync(approved)
    replay = ReviewRepository(dsn).decide(
        document.receipt_id, 1, "ap-1", "approve-001", ReviewStatus.APPROVED, "2" * 64
    )
    assert replay == approved
    assert [event.action for event in repository.events(document.receipt_id)] == [
        "open",
        "approve",
    ]


def test_revision_and_idempotency_reject_conflicting_changes(dsn: str) -> None:
    repository = ReviewRepository(dsn)
    document = draft()
    repository.open(document)
    corrected = document.invoice.model_copy(update={"invoice_id": "SYN-02"})
    updated = repository.edit(
        document.receipt_id, 1, "ap-1", "edit-001", corrected, "Verified source"
    )
    assert updated.revision == 2 and updated.invoice.invoice_id == "SYN-02"
    assert (
        repository.edit(
            document.receipt_id, 1, "ap-1", "edit-001", corrected, "Verified source"
        )
        == updated
    )
    with pytest.raises(ReviewConflict, match="IDEMPOTENCY_CONFLICT"):
        repository.edit(
            document.receipt_id, 2, "ap-1", "edit-001", corrected, "Different request"
        )
    with pytest.raises(ReviewConflict, match="STALE_REVISION"):
        repository.decide(
            document.receipt_id,
            1,
            "ap-1",
            "approve-002",
            ReviewStatus.APPROVED,
            "2" * 64,
        )
    assert repository.get(document.receipt_id) == updated


def test_concurrent_reviewers_can_approve_only_once(dsn: str) -> None:
    document = draft()
    ReviewRepository(dsn).open(document)

    def approve(index: int) -> str:
        try:
            ReviewRepository(dsn).decide(
                document.receipt_id,
                1,
                f"ap-{index}",
                f"approve-{index}",
                ReviewStatus.APPROVED,
                "2" * 64,
            )
        except ReviewConflict as error:
            return str(error)
        return "approved"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(approve, range(2)))
    assert sorted(outcomes) == ["REVIEW_NOT_PENDING", "approved"]
    assert len(ReviewRepository(dsn).events(document.receipt_id)) == 2


def test_audit_failure_rolls_back_the_business_write(
    dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = ReviewRepository(dsn)
    document = draft()
    before = repository.open(document)

    def failed_event(*args: object) -> None:
        raise RuntimeError("synthetic event failure")

    with monkeypatch.context() as edit:
        edit.setattr(repository, "_event", failed_event)
        with pytest.raises(RuntimeError, match="synthetic event failure"):
            repository.decide(
                document.receipt_id,
                1,
                "ap-1",
                "approve-retry",
                ReviewStatus.APPROVED,
                "2" * 64,
            )
    assert repository.get(document.receipt_id) == before
    assert len(repository.events(document.receipt_id)) == 1
    assert (
        repository.decide(
            document.receipt_id,
            1,
            "ap-1",
            "approve-retry",
            ReviewStatus.APPROVED,
            "2" * 64,
        ).status
        == ReviewStatus.APPROVED
    )


def test_admission_reprocessing_preserves_history_and_reopens_a_new_revision(
    dsn: str,
) -> None:
    repository = ReviewRepository(dsn)
    document = draft()
    repository.open(document)
    repository.decide(
        document.receipt_id, 1, "ap-1", "approve-first", ReviewStatus.APPROVED, "2" * 64
    )
    screened_again = document.model_copy(update={"security_generation": 2})
    reopened = repository.open(screened_again)
    assert reopened.revision == 2 and reopened.status == ReviewStatus.PENDING
    assert (
        reopened.approval_context is None
        and repository.open(screened_again) == reopened
    )
    assert [event.action for event in repository.events(document.receipt_id)] == [
        "open",
        "approve",
        "open",
    ]
