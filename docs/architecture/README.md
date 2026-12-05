# System architecture

**Status.** Target design for the pilot. M1 delivers the local structured intake path. Visual extraction and the security controls in ADR 0006 are planned for M2.

## Context and trust boundaries

![Pilot target architecture showing the offline-capable host boundary, the inbound approval gate and the outbound validation gate.](pilot.svg)

One application owns the domain contracts and status transitions. Validators and the inference runtime have bounded interfaces. They work from bytes or local references, and their outputs are interpreted by policy code. The database and review interface provide the audit context. M2 plans to admit supplier bytes through a restricted intake boundary, screen and parse them in isolated workers, and pass approved derivatives to the local extraction runtime. [Untrusted invoice decision](../decisions/0006-untrusted-invoice-processing.md)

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

## Update the diagram

Edit the [Archify source](pilot.architecture.json). From the repository root, render and validate it with Node.js 18+, Chrome or Chromium, and the pinned [Archify v3.3.4 release](https://github.com/tt-a1i/archify/releases/tag/v3.3.4). The example uses GitHub CLI and `unzip` to fetch and unpack the renderer.

```sh
archify_tmp="$(mktemp -d)"
gh release download v3.3.4 --repo tt-a1i/archify --pattern archify.zip --dir "$archify_tmp"
unzip -q "$archify_tmp/archify.zip" -d "$archify_tmp"
ARCHIFY_UPDATE_CHECK_DISABLED=1 node "$archify_tmp/archify/bin/archify.mjs" finalize architecture \
  docs/architecture/pilot.architecture.json "$archify_tmp/pilot.html" --quality showcase
node "$archify_tmp/archify/bin/export-svg.mjs" "$archify_tmp/pilot.html" "$archify_tmp/pilot.svg" light
cp "$archify_tmp/pilot.svg" docs/architecture/pilot.svg
```

Open `pilot.html` from the temporary directory to inspect components and trace connections interactively. Commit the JSON and SVG together after reviewing the rendered diagram at README width.
