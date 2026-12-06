# System architecture

**Status.** The v0.1.0 release includes screened intake, review, EXTF and validated ZUGFeRD issuance. The offline profile runs on a company-managed Linux amd64 host. [Release walkthrough](../pilot/v0.1.0-walkthrough.md)

## Context and trust boundaries

![Pilot target architecture with screened intake, an intake hold path, human approval before DATEV, and outbound ZUGFeRD validation.](pilot.svg)

One application owns the domain contracts and status transitions. Validators and the inference runtime have bounded interfaces. The database and review interface provide the audit context.

## Incoming document security (M2)

![M2 trust boundaries. Bounded admission retains the original locally. A restricted worker scans before parsing and can quarantine or defer. Evidence reaches human review directly or through an optional private visual model. Approval gates export.](invoice-security.svg)

The scanner and document worker take one bounded file and have no network egress. A file on intake hold cannot reach rendering, OCR or inference. Supported validated XML takes the deterministic path to review. An optional private model receives only bounded visual evidence and produces typed candidates. An active hold or stale approval blocks export. [ADR 0006](../decisions/0006-untrusted-invoice-processing.md) · [Security test evidence](../m2-security-evidence.md) · [German operator guide](../pilot/betrieb-und-einfuehrung.de.md#störung-und-wiederanlauf)

## Processing paths

- **Intake.** Store original bytes and SHA-256, establish an ingestion receipt, and classify by content. Identical bytes use the existing receipt. A probable business duplicate becomes a review reason.
- **Structured validation.** Select the correct profile, pin the rules, retain status and rule IDs, and map validated fields to EN 16931 business terms. Preserve the authoritative XML for hybrid files.
- **Visual extraction.** Prefer a text layer when evidence is sufficient. Send scans to human review by default. The opt-in model experiment checks candidate values and evidence against a bounded schema. [Model decision](../decisions/0007-local-vision-profile.md)
- **Review and approval.** Business checks use decimals and explicit rounding. Decisions carry an invoice revision and the actor. Export membership and decision events are durable and idempotent.
- **Supplier and booking controls.** Use explicit, versioned rules for recurring suppliers. Account selection, verified supplier master data, bank-detail holds and final approval are governed by domain code. The local model only proposes fields with evidence for visual input. [Bank-detail decision](../decisions/0004-supplier-bank-details.md)
- **Outbound.** Convert ERP CSV to canonical values, generate PDF/A-3 with CII, validate the artifact, and cross-check extracted values against the canonical invoice before release. [ERP CSV contract](erp-csv-contract.md) · [Issuance and validation](outbound-issuance.md)

Follow the [invoice lifecycle and EXTF release](invoice-lifecycle.md) for reprocessing, revision-bound approval and export replay.

## Operational qualities

| Attribute | Pilot verification |
| --- | --- |
| Confidentiality | Demonstrate a full local run with egress blocked. Prevent customer invoice material from reaching hosted traces, CI and public issues. |
| Integrity | Test original-byte hashes, malformed-document routing, duplicate prevention, stale approval and export replay. |
| Reliability | Rehearse restart while waiting for review, restore of originals and state, and validator/model timeout recovery. |
| Explainability | Retain source references, rule codes, mapping versions and an audit event per financial decision. |
| Maintainability | Version schemas, tool artifacts and rules. Replay the release from pinned images, a lockfile and identified fixtures. |

[Architecture decisions](../decisions/README.md) · [Evaluation](../evaluation.md)

## What to generalize after three deployments

Compare ERP column maps, exception rules, user roles and connector maintenance across three actual customer deployments. Move recurring mapping differences into versioned configuration with fixture-based validation. Extract a connector interface once two supported integrations need the same lifecycle and error contract. A read-only MCP interface is a candidate if multiple deployments need authorized invoice-status queries. Customer-specific tax and approval policy stays explicit at each installation. The alternate synthetic layout demonstrates the existing mapping boundary. [Integration decision](integration-assessment.md) · [Synthetic ERP proof](../pilot/erp-fixture-fit.md)

## Update the diagrams

Edit the Archify JSON for the [overview](pilot.architecture.json), [trust boundaries](invoice-security.architecture.json), or [invoice lifecycle](invoice-lifecycle.lifecycle.json). From the repository root, render and validate them with Node.js 18+, Chrome or Chromium, and the pinned [Archify v3.3.4 release](https://github.com/tt-a1i/archify/releases/tag/v3.3.4). Keep the source ranges pinned to the revision they describe.

```sh
archify_tmp="$(mktemp -d)"
gh release download v3.3.4 --repo tt-a1i/archify --pattern archify.zip --dir "$archify_tmp"
unzip -q "$archify_tmp/archify.zip" -d "$archify_tmp"
for item in architecture:pilot architecture:invoice-security lifecycle:invoice-lifecycle; do
  kind=${item%%:*}
  diagram=${item#*:}
  ARCHIFY_UPDATE_CHECK_DISABLED=1 node "$archify_tmp/archify/bin/archify.mjs" finalize "$kind" \
    "docs/architecture/$diagram.$kind.json" "$archify_tmp/$diagram.html" \
    --quality showcase --repo-root "$PWD" &&
  node "$archify_tmp/archify/bin/export-svg.mjs" \
    "$archify_tmp/$diagram.html" "$archify_tmp/$diagram.svg" light &&
  sed -E 's/[[:blank:]]+$//' "$archify_tmp/$diagram.svg" > "docs/architecture/$diagram.svg"
done
```

Open the HTML files in the temporary directory to inspect components, sources and routes interactively. Commit each changed JSON and SVG together after reviewing the diagram at README width.
