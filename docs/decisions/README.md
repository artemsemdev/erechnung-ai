# Architecture decisions

| Record | Status | Decision |
| --- | --- | --- |
| [ADR 000](../adr/000-branching-strategy.md) | Accepted | Use protected trunk-based development with on-demand maintenance branches. |
| [ADR 0001](0001-deterministic-document-routing.md) | Accepted for pilot design | Route structured input through deterministic parsing and versioned validation. |
| [ADR 0002](0002-review-and-export.md) | Accepted for pilot design | Persist resumable review and approval-bound exports on one host. |
| [ADR 0003](0003-evaluation-and-telemetry.md) | Accepted for pilot design | Keep customer telemetry local and replay evaluations from frozen fixtures. |
| [ADR 0004](0004-supplier-bank-details.md) | Accepted for pilot design | Require independent verification for changed supplier bank details. |
| [ADR 0005](0005-early-outbound-proof.md) | Accepted for pilot design | Verify the ERP-to-ZUGFeRD bridge early using a bounded input. |
| [ADR 0006](0006-untrusted-invoice-processing.md) | Accepted for M2 | Screen and isolate untrusted invoices before parsing or inference, and enforce security holds at review and export. |
| [ADR 0007](0007-local-vision-profile.md) | Accepted for M2 | Default scans to human review and retain a measured 2B experiment profile. |
