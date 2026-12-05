# System architecture

**Status.** Target design for the pilot. The current repository provides the fixture and delivery foundation.

## Context and trust boundaries

```mermaid
flowchart LR
    Vendor["Supplier documents"] --> AP["AP reviewer"]
    AP --> API
    ERP["ERP CSV"] --> API
    IT["IT operator"] --> Runtime
    subgraph Local["Company-managed host"]
      API["FastAPI and review UI"] --> Runtime["LangGraph orchestration"]
      Runtime --> PG["PostgreSQL: domain state and checkpoints"]
      Runtime --> Files["Local storage: originals and draft outputs"]
      Runtime --> Validators["KoSIT and Mustang adapters"]
      Runtime --> Model["Local Qwen inference endpoint"]
    end
    API --> Accounting["Tax adviser / DATEV file import"]
    API --> Outbound["Validated ZUGFeRD file"]
```

One application owns the domain contracts and status transitions. Validators and the inference runtime have bounded interfaces. They work from bytes or local references, and their outputs are interpreted by policy code. The database and review interface provide the audit context.

## Processing paths

- **Intake.** Store original bytes and SHA-256, establish an ingestion receipt, and classify by content. Identical bytes use the existing receipt. A probable business duplicate becomes a review reason.
- **Structured validation.** Select the correct profile, pin the rules, retain status and rule IDs, and map validated fields to EN 16931 business terms. Preserve the authoritative XML for hybrid files.
- **Visual extraction.** Prefer a text layer when evidence is sufficient. Route low-signal pages to the local vision model with a bounded JSON schema. Store source page, field evidence and abstention reasons.
- **Review and approval.** Business checks use decimals and explicit rounding. Decisions carry an invoice revision and the actor. Export membership and decision events are durable and idempotent.
- **Outbound.** Convert ERP CSV to canonical values, generate PDF/A-3 with CII, validate the artifact, and cross-check extracted values against the canonical invoice before release.

## Operational qualities

| Attribute | Pilot verification |
| --- | --- |
| Confidentiality | Demonstrate a full local run with egress blocked. Prevent customer invoice material from reaching hosted traces, CI and public issues. |
| Integrity | Test original-byte hashes, malformed-document routing, duplicate prevention, stale approval and export replay. |
| Reliability | Rehearse restart while waiting for review, restore of originals and state, and validator/model timeout recovery. |
| Explainability | Retain source references, rule codes, mapping versions and an audit event per financial decision. |
| Maintainability | Version schemas, tool artifacts and rules. Keep release evidence reproducible from fixtures and a lockfile once application dependencies are introduced. |

[Architecture decisions](../decisions/README.md) · [Evaluation](../evaluation.md)
