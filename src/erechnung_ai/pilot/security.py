"""Active security and business gates for review, evidence, and export."""

import base64
import json
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from hmac import compare_digest

from pydantic import ValidationError

from ..bank import SupplierMaster, bank_check
from ..models import Severity
from ..policy import check_invoice
from .admission import AdmissionGate, Receipt
from .booking import BookingMapping, BookingProposal, propose_booking
from .review import ReviewRecord, ReviewStatus
from .worker import WorkerReport


class GuardDenied(RuntimeError):
    """A stable, non-sensitive reason that an action must stop."""


@dataclass(frozen=True)
class ApprovalPermit:
    context: str
    proposal: BookingProposal


@contextmanager
def _secure_document(
    gate: AdmissionGate, record: ReviewRecord
) -> Iterator[tuple[Receipt, WorkerReport]]:
    with gate.protected_output(record.receipt_id) as active:
        if active is None:
            raise GuardDenied("ACTIVE_SECURITY_HOLD")
        receipt, raw = active
        if (
            receipt.sha256 != record.sha256
            or receipt.generation != record.security_generation
        ):
            raise GuardDenied("SECURITY_REVISION_CHANGED")
        try:
            result = WorkerReport.model_validate_json(raw)
        except ValidationError as error:
            raise GuardDenied("WORKER_EVIDENCE_INVALID") from error
        if result.sha256 != record.sha256 or result.status != receipt.status:
            raise GuardDenied("WORKER_EVIDENCE_INVALID")
        yield receipt, result


@contextmanager
def approval_guard(
    gate: AdmissionGate,
    record: ReviewRecord,
    mapping: BookingMapping,
    master: SupplierMaster | None,
    on_date: date,
) -> Iterator[ApprovalPermit]:
    with _secure_document(gate, record) as (receipt, result):
        bank, bank_findings = bank_check(record.invoice, master, on_date)
        if bank.status not in {"verified", "not_required"}:
            raise GuardDenied(
                bank_findings[0].code if bank_findings else "BANK_REVIEW_REQUIRED"
            )
        for finding in record.findings:
            if (
                finding.severity == Severity.ERROR
                or finding.code == "BUSINESS_DUPLICATE_CANDIDATE"
            ):
                raise GuardDenied(finding.code)
        for finding in check_invoice(record.invoice):
            if finding.severity != Severity.WARNING:
                raise GuardDenied(finding.code)
        proposal = propose_booking(record.invoice, mapping, record.booking_override)
        if proposal.assignment is None:
            raise GuardDenied(proposal.reason)
        claims = {
            "receipt": record.receipt_id,
            "original": record.sha256,
            "revision": record.revision,
            "generation": receipt.generation,
            "policy": receipt.policy,
            "scanner": result.scanner_revision,
            "invoice": record.invoice.model_dump(mode="json"),
            "bank": bank.model_dump(mode="json"),
            "proposal": proposal.model_dump(mode="json"),
        }
        context = sha256(
            json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        yield ApprovalPermit(context, proposal)


@contextmanager
def export_guard(
    gate: AdmissionGate,
    record: ReviewRecord,
    mapping: BookingMapping,
    master: SupplierMaster | None,
    on_date: date,
) -> Iterator[ApprovalPermit]:
    if record.status != ReviewStatus.APPROVED or not record.approval_context:
        raise GuardDenied("APPROVAL_REQUIRED")
    with approval_guard(gate, record, mapping, master, on_date) as permit:
        if not compare_digest(record.approval_context, permit.context):
            raise GuardDenied("APPROVAL_CONTEXT_CHANGED")
        yield permit


def safe_preview(gate: AdmissionGate, record: ReviewRecord, page: int) -> bytes:
    """Return only a bounded local PNG for the active screened review revision."""
    with _secure_document(gate, record) as (_, result):
        item = next(
            (candidate for candidate in result.pages if candidate.number == page), None
        )
        if item is None:
            raise GuardDenied("PREVIEW_UNAVAILABLE")
        try:
            decoded = base64.b64decode(item.raster_base64, validate=True)
        except ValueError as error:
            raise GuardDenied("PREVIEW_INVALID") from error
        if (
            len(decoded) < 33
            or not decoded.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            or struct.unpack_from(">II", decoded, 16) != (item.width, item.height)
            or not decoded.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
        ):
            raise GuardDenied("PREVIEW_INVALID")
        return decoded
