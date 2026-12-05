import base64
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from erechnung_ai.bank import SupplierMaster, VerifiedSupplier
from erechnung_ai.models import (
    DocumentFormat,
    Invoice,
    Line,
    Party,
    Payment,
    Tax,
    Totals,
    ValidationResult,
    ValidationStatus,
)
from erechnung_ai.pilot.admission import AdmissionGate, Operator, SecurityStatus
from erechnung_ai.pilot.booking import BookingMapping
from erechnung_ai.pilot.review import ReviewRecord, ReviewStatus
from erechnung_ai.pilot.security import (
    GuardDenied,
    approval_guard,
    export_guard,
    safe_preview,
)
from erechnung_ai.pilot.worker import VisualPage, WorkerReport

ROOT = Path(__file__).resolve().parents[1]
DATE = date(2026, 3, 10)


def master(*, mismatched: bool = False) -> SupplierMaster:
    iban = "DE52000000001234567891" if mismatched else "DE79000000001234567890"
    return SupplierMaster(
        revision="synthetic-other" if mismatched else "synthetic-v1",
        effective_from=date(2020, 1, 1),
        valid_through=date(2099, 1, 1),
        suppliers={"vat:DE000000001": VerifiedSupplier(accounts=(iban,))},
    )


@pytest.fixture
def review(tmp_path: Path) -> tuple[AdmissionGate, ReviewRecord, BookingMapping]:
    invoice = Invoice(
        invoice_id="SYN-01",
        issue_date=DATE,
        document_type="380",
        currency="EUR",
        seller=Party(vat_id="DE000000001"),
        buyer=Party(name="Fictional recipient"),
        totals=Totals(
            line_net=Decimal(100),
            net=Decimal(100),
            tax=Decimal(19),
            gross=Decimal(119),
            payable=Decimal(119),
        ),
        lines=(Line(net=Decimal(100), tax_category="S", tax_rate=Decimal(19)),),
        taxes=(
            Tax(
                category="S", amount=Decimal(19), rate=Decimal(19), taxable=Decimal(100)
            ),
        ),
        payments=(Payment(means_code="58", account_id="DE79000000001234567890"),),
    )
    (tmp_path / "invoice.xml").write_bytes(b"<invoice/>")
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    receipt = gate.submit(tmp_path, "invoice.xml")
    job = gate.claim(receipt.id)
    assert job is not None and receipt.sha256 is not None
    worker = WorkerReport(
        sha256=receipt.sha256,
        status=SecurityStatus.ADMITTED,
        reason="STRUCTURED_VALIDATED",
        scanner_revision="fixture",
        document_format=DocumentFormat.XRECHNUNG_UBL,
        validation=ValidationResult(
            validator="test", version="1", rules="test", status=ValidationStatus.VALID
        ),
        invoice=invoice,
    )
    gate.finish(job, worker.status, worker.reason, worker.model_dump_json().encode())
    mapping = BookingMapping.model_validate_json(
        (ROOT / "samples/m2/booking-skr03.json").read_bytes()
    )
    return (
        gate,
        ReviewRecord(receipt_id=receipt.id, sha256=receipt.sha256, invoice=invoice),
        mapping,
    )


def test_current_approval_can_export_and_mismatched_bank_master_cannot(
    review: tuple[AdmissionGate, ReviewRecord, BookingMapping],
) -> None:
    gate, record, mapping = review
    with approval_guard(gate, record, mapping, master(), DATE) as permit:
        approved = record.model_copy(
            update={
                "status": ReviewStatus.APPROVED,
                "approved_by": "ap-reviewer",
                "approval_context": permit.context,
            }
        )
    with export_guard(gate, approved, mapping, master(), DATE) as permit:
        assert (
            permit.proposal.assignment is not None
            and permit.proposal.assignment.account == "9901"
        )
    with (
        pytest.raises(GuardDenied, match="BANK_ACCOUNT_MISMATCH"),
        export_guard(gate, approved, mapping, master(mismatched=True), DATE),
    ):
        pytest.fail("A matching historic approval cannot release a new bank mismatch.")


def test_hold_or_stale_revision_blocks_approval_and_export(
    review: tuple[AdmissionGate, ReviewRecord, BookingMapping],
) -> None:
    gate, record, mapping = review
    with approval_guard(gate, record, mapping, master(), DATE) as permit:
        approved = record.model_copy(
            update={
                "status": ReviewStatus.APPROVED,
                "approved_by": "ap-reviewer",
                "approval_context": permit.context,
            }
        )
    stale = approved.model_copy(update={"revision": 2})
    with (
        pytest.raises(GuardDenied, match="APPROVAL_CONTEXT_CHANGED"),
        export_guard(gate, stale, mapping, master(), DATE),
    ):
        pytest.fail("Approval cannot be replayed against a different revision.")
    gate.reprocess(
        record.receipt_id, 1, Operator(identifier="operator", role="security")
    )
    job = gate.claim(record.receipt_id)
    assert job is not None
    gate.finish(job, SecurityStatus.QUARANTINED, "SCREENING_HIT")
    with (
        pytest.raises(GuardDenied, match="ACTIVE_SECURITY_HOLD"),
        approval_guard(gate, record, mapping, master(), DATE),
    ):
        pytest.fail("A held invoice cannot be approved.")
    with (
        pytest.raises(GuardDenied, match="ACTIVE_SECURITY_HOLD"),
        export_guard(gate, approved, mapping, master(), DATE),
    ):
        pytest.fail("A held invoice cannot be exported.")


def test_preview_only_serves_valid_screened_png_from_the_current_generation(
    tmp_path: Path,
) -> None:
    gate = AdmissionGate(tmp_path / "private" / "receipts.db")
    preview = BytesIO()
    Image.new("RGB", (6, 8), "white").save(preview, format="PNG")
    for dimensions, expected in (((6, 8), None), ((4, 8), "PREVIEW_INVALID")):
        (tmp_path / "document.pdf").write_bytes(f"%PDF-1.7 {dimensions[0]}".encode())
        receipt = gate.submit(tmp_path, "document.pdf")
        job = gate.claim(receipt.id)
        assert job is not None and receipt.sha256 is not None
        report = WorkerReport(
            sha256=receipt.sha256,
            status=SecurityStatus.ADMITTED,
            reason="VISUAL_READY",
            scanner_revision="fixture",
            document_format=DocumentFormat.SCAN,
            pages=(
                VisualPage(
                    number=1,
                    width=dimensions[0],
                    height=dimensions[1],
                    text="",
                    text_origin="ocr",
                    raster_base64=base64.b64encode(preview.getvalue()).decode(),
                ),
            ),
        )
        gate.finish(
            job, report.status, report.reason, report.model_dump_json().encode()
        )
        record = ReviewRecord(
            receipt_id=receipt.id, sha256=receipt.sha256, invoice=Invoice()
        )
        if expected is not None:
            with pytest.raises(GuardDenied, match=expected):
                safe_preview(gate, record, 1)
        else:
            assert safe_preview(gate, record, 1) == preview.getvalue()
            gate.reprocess(
                receipt.id, 1, Operator(identifier="operator", role="security")
            )
            with pytest.raises(GuardDenied, match="ACTIVE_SECURITY_HOLD"):
                safe_preview(gate, record, 1)
