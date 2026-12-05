# System architecture

**Status.** Target design for the pilot. M1 delivers the local structured intake path. Visual extraction and the security controls in ADR 0006 are planned for M2.

## Context and trust boundaries

![Pilot target architecture with screened intake, an intake hold path, human approval before DATEV, and outbound ZUGFeRD validation.](pilot.svg)

One application owns the domain contracts and status transitions. Validators and the inference runtime have bounded interfaces. The database and review interface provide the audit context.

## Incoming document security (M2)

![Planned M2 trust boundaries. Bounded admission retains the original locally. The unprivileged worker scans before parsing, can quarantine or defer, and passes visual evidence through a private extraction runtime and a candidate validator. Human approval gates export.](invoice-security.svg)

The scanner and document workers take one bounded file and have no network egress. A file on intake hold cannot reach rendering, OCR or inference. Supported validated XML takes the deterministic path to review. The visual lane provides bounded text or raster evidence to the private model only when fallback is needed. The model's output goes through schema and provenance checks. An active hold or a stale approval blocks export. [ADR 0006](../decisions/0006-untrusted-invoice-processing.md) · [M2 sequence](../../ROADMAP.md#security-work-in-m2) · [German operator guide](../pilot/betrieb-und-einfuehrung.de.md#störung-und-wiederanlauf)

## Processing paths

- **Intake.** Store original bytes and SHA-256, establish an ingestion receipt, and classify by content. Identical bytes use the existing receipt. A probable business duplicate becomes a review reason.
- **Structured validation.** Select the correct profile, pin the rules, retain status and rule IDs, and map validated fields to EN 16931 business terms. Preserve the authoritative XML for hybrid files.
- **Visual extraction.** Prefer a text layer when evidence is sufficient. Route low-signal pages to the local vision model with a bounded JSON schema. Store source page, field evidence and abstention reasons.
- **Review and approval.** Business checks use decimals and explicit rounding. Decisions carry an invoice revision and the actor. Export membership and decision events are durable and idempotent.
- **Supplier and booking controls.** Use explicit, versioned rules for recurring suppliers. Account selection, verified supplier master data, bank-detail holds and final approval are governed by domain code. The local model only proposes fields with evidence for visual input. [Bank-detail decision](../decisions/0004-supplier-bank-details.md)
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

## What to generalize after three deployments

Compare ERP column maps, exception rules, user roles and connector maintenance across three actual customer deployments. Move recurring mapping differences into versioned configuration with fixture-based validation. Extract a connector interface once two supported integrations need the same lifecycle and error contract. A read-only MCP interface is a candidate if multiple deployments need authorized invoice-status queries. Customer-specific tax and approval policy stays explicit at each installation. [Follow-on integrations #23](https://github.com/artemsemdev/erechnung-ai/issues/23)

## Update the diagrams

Edit the Archify JSON for the [overview](pilot.architecture.json) or [trust boundaries](invoice-security.architecture.json). From the repository root, render and validate both with Node.js 18+, Chrome or Chromium, and the pinned [Archify v3.3.4 release](https://github.com/tt-a1i/archify/releases/tag/v3.3.4). Keep the source ranges pinned to the revision they describe.

```sh
archify_tmp="$(mktemp -d)"
gh release download v3.3.4 --repo tt-a1i/archify --pattern archify.zip --dir "$archify_tmp"
unzip -q "$archify_tmp/archify.zip" -d "$archify_tmp"
for diagram in pilot invoice-security; do
  ARCHIFY_UPDATE_CHECK_DISABLED=1 node "$archify_tmp/archify/bin/archify.mjs" finalize architecture \
    "docs/architecture/$diagram.architecture.json" "$archify_tmp/$diagram.html" \
    --quality showcase --repo-root "$PWD" &&
  node "$archify_tmp/archify/bin/export-svg.mjs" \
    "$archify_tmp/$diagram.html" "$archify_tmp/$diagram.svg" light &&
  sed -E 's/[[:blank:]]+$//' "$archify_tmp/$diagram.svg" > "docs/architecture/$diagram.svg"
done
```

Open the HTML files in the temporary directory to inspect components, sources and routes interactively. Commit each changed JSON and SVG together after reviewing the diagram at README width.
