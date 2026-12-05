"""Translate screened authoring evidence into the review application's domain state."""

from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal, InvalidOperation

from ..models import (
    Evidence,
    Finding,
    Invoice,
    Line,
    Party,
    Payment,
    Severity,
    Tax,
    Totals,
)
from .admission import AdmissionGate, Receipt
from .extraction import ExtractionDraft, FieldName, extract_text
from .inference import InferenceRequest, ModelReply, model_for_receipt
from .review import ReviewDraft, ReviewRecord, ReviewRepository, ReviewWorkflow
from .security import GuardDenied
from .worker import WorkerReport


def _visual_draft(receipt: Receipt, extracted: ExtractionDraft) -> ReviewDraft:
    by_field = {item.field: item for item in extracted.candidates}

    def value(key: FieldName) -> str | None:
        return by_field[key].value if key in by_field else None

    def money(key: FieldName) -> Decimal | None:
        raw = value(key)
        return Decimal(raw) if raw is not None else None

    assert receipt.sha256 is not None
    issue = value(FieldName.ISSUE_DATE)
    account = value(FieldName.IBAN)
    return ReviewDraft(
        receipt_id=receipt.id,
        sha256=receipt.sha256,
        security_generation=receipt.generation,
        invoice=Invoice(
            invoice_id=value(FieldName.INVOICE_ID),
            issue_date=date.fromisoformat(issue) if issue else None,
            document_type=value(FieldName.DOCUMENT_TYPE),
            currency=value(FieldName.CURRENCY),
            seller=Party(
                name=value(FieldName.SUPPLIER), vat_id=value(FieldName.VAT_ID)
            ),
            totals=Totals(
                net=money(FieldName.NET),
                tax=money(FieldName.TAX),
                gross=money(FieldName.GROSS),
            ),
            payments=(Payment(account_id=account),) if account else (),
            evidence={
                item.field.value: Evidence(page=item.page, box=item.box)
                for item in extracted.candidates
            },
        ),
        findings=(Finding(code=extracted.reason, severity=Severity.REVIEW),),
    )


def open_review(
    gate: AdmissionGate,
    repository: ReviewRepository,
    graph: ReviewWorkflow,
    receipt_id: str,
    generation: int,
    runtime: Callable[[InferenceRequest], ModelReply] | None = None,
) -> ReviewRecord:
    with gate.protected_output(receipt_id) as active:
        if active is None:
            raise GuardDenied("ACTIVE_SECURITY_HOLD")
        receipt, raw = active
        if receipt.generation != generation or receipt.sha256 is None:
            raise GuardDenied("SECURITY_REVISION_CHANGED")
        report = WorkerReport.model_validate_json(raw)
        if report.sha256 != receipt.sha256 or report.status != receipt.status:
            raise GuardDenied("WORKER_EVIDENCE_INVALID")
    if report.invoice is not None:
        draft = ReviewDraft(
            receipt_id=receipt.id,
            sha256=receipt.sha256,
            security_generation=receipt.generation,
            invoice=report.invoice,
            findings=report.validation.findings if report.validation else (),
        )
    else:
        result = (
            model_for_receipt(gate, receipt_id, runtime)
            if runtime
            else extract_text(report)
        )
        if result is None:
            raise GuardDenied("SECURITY_REVISION_CHANGED")
        draft = _visual_draft(receipt, result)
    with gate.protected_output(receipt_id) as current:
        if current is None or current[0].generation != generation:
            raise GuardDenied("SECURITY_REVISION_CHANGED")
        record = repository.open(draft)
    graph.sync(record)
    return record


def corrected_invoice(
    invoice: Invoice, fields: Mapping[str, str], *, visual: bool
) -> Invoice:
    """Apply an explicit, typed correction entered by the authenticated reviewer."""
    issue = fields.get("issue_date", "").strip()
    account = fields.get("iban", "").strip()
    method = fields.get("payment", "").strip()
    updated = invoice.model_copy(
        update={
            "invoice_id": fields.get("invoice_id", "").strip() or None,
            "issue_date": date.fromisoformat(issue) if issue else None,
            "seller": invoice.seller.model_copy(
                update={
                    "name": fields.get("seller_name", "").strip() or None,
                    "vat_id": fields.get("seller_vat", "").strip() or None,
                }
            ),
            "buyer": invoice.buyer.model_copy(
                update={"name": fields.get("buyer_name", "").strip() or None}
            ),
            "payments": (
                Payment(means_code=method or None, account_id=account or None),
            )
            if method or account
            else (),
        }
    )
    if visual and fields.get("single_line") == "yes":
        try:
            net, tax, gross, rate = (
                Decimal(fields[name].strip().replace(",", "."))
                for name in ("net", "tax", "gross", "rate")
            )
        except (KeyError, InvalidOperation) as error:
            raise ValueError("INVALID_REVIEW_VALUES") from error
        # The reviewer confirms this bounded single-line case against the visual evidence.
        updated = updated.model_copy(
            update={
                "currency": "EUR",
                "document_type": "380",
                "totals": Totals(
                    line_net=net, net=net, tax=tax, gross=gross, payable=gross
                ),
                "lines": (Line(net=net, tax_category="S", tax_rate=rate),),
                "taxes": (Tax(category="S", rate=rate, taxable=net, amount=tax),),
            }
        )
    return Invoice.model_validate(updated.model_dump())
