"""Structured, model-free processing through one local entry point."""

from datetime import date

from .bank import SupplierMaster, bank_check
from .classify import MAX_DOCUMENT_BYTES, classify
from .models import (
    BankCheck,
    Disposition,
    DocumentFormat,
    Finding,
    IntakeResult,
    Invoice,
    Severity,
    ValidationResult,
    ValidationStatus,
)
from .normalize import NormalizationError, normalize
from .policy import business_key, check_invoice
from .store import IntakeStore
from .validators import Validator

STRUCTURED = {
    DocumentFormat.XRECHNUNG_UBL,
    DocumentFormat.XRECHNUNG_CII,
    DocumentFormat.ZUGFERD,
}


def _disposition(findings: tuple[Finding, ...]) -> Disposition:
    if any(finding.severity == Severity.ERROR for finding in findings):
        return Disposition.BLOCKED
    if any(finding.severity == Severity.REVIEW for finding in findings):
        return Disposition.NEEDS_REVIEW
    return Disposition.ACCEPTED


class StructuredIntake:
    def __init__(
        self,
        store: IntakeStore,
        validator: Validator,
        supplier_master: SupplierMaster | None = None,
    ) -> None:
        self.store = store
        self.validator = validator
        self.supplier_master = supplier_master

    def ingest(
        self, payload: bytes, source: str, *, on_date: date | None = None
    ) -> IntakeResult:
        if len(payload) > MAX_DOCUMENT_BYTES:
            raise ValueError("Input exceeds the configured intake size limit.")
        classified = classify(payload)
        validation: ValidationResult | None = None
        invoice: Invoice | None = None
        bank: BankCheck | None = None
        findings: list[Finding] = []
        unsupported = False
        if classified.finding is not None:
            findings.append(classified.finding)
            unsupported = classified.finding.severity != Severity.ERROR
        elif classified.format not in STRUCTURED:
            findings.append(
                Finding(code="VISUAL_EXTRACTION_DEFERRED", severity=Severity.REVIEW)
            )
            unsupported = True
        elif classified.xml is None:
            findings.append(
                Finding(code="STRUCTURED_PAYLOAD_MISSING", severity=Severity.ERROR)
            )
        else:
            validation = self.validator.validate(classified.format, payload)
            findings.extend(validation.findings)
            if validation.status != ValidationStatus.VALID:
                findings.append(
                    Finding(
                        code=f"VALIDATION_{validation.status.value.upper()}",
                        severity=Severity.ERROR,
                    )
                )
            else:
                try:
                    invoice = normalize(classified.format, classified.xml)
                except NormalizationError as error:
                    findings.append(Finding(code=error.code, severity=Severity.ERROR))
        if invoice is not None:
            bank, bank_findings = bank_check(
                invoice, self.supplier_master, on_date or date.today()
            )
            findings.extend(check_invoice(invoice))
            findings.extend(bank_findings)
            if classified.format == DocumentFormat.ZUGFERD:
                findings.append(
                    Finding(
                        code="HYBRID_RENDER_UNCHECKED",
                        severity=Severity.WARNING,
                        detail="Fields come from embedded XML. This run did not compare the visual PDF.",
                    )
                )

        def build(digest: str, seen: bool, duplicate_candidate: bool) -> IntakeResult:
            recorded = tuple(findings)
            if duplicate_candidate:
                recorded += (
                    Finding(
                        code="BUSINESS_DUPLICATE_CANDIDATE",
                        severity=Severity.REVIEW,
                        field="invoice.invoice_id",
                    ),
                )
            return IntakeResult(
                receipt_id=f"sha256:{digest}",
                original_sha256=digest,
                already_received=seen,
                format=classified.format,
                profile=classified.profile,
                disposition=Disposition.UNSUPPORTED
                if unsupported
                else _disposition(recorded),
                findings=recorded,
                validation=validation,
                invoice=invoice,
                bank_check=bank,
            )

        return self.store.record(
            payload, source, business_key(invoice) if invoice else None, build
        )
