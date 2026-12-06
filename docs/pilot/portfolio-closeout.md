# Portfolio closeout and deployment decision

**Go for the public demonstration. Defer a live customer pilot.** The release and local exercises demonstrate the workflow on public and synthetic invoices. A future site decision requires a consenting company and an authorized DATEV import. [Portfolio acceptance #33](https://github.com/artemsemdev/erechnung-ai/issues/33)

## Review the case

1. Read the [release transcript](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/walkthrough.log) for the screened KoSIT input, German AP review of a scan, approved EXTF generation, validated issuance and restored state.
2. Inspect the [synthetic booking batch](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/synthetic-extf.csv) and [round-trip PDF example](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/f5d5b77c09f9090662280daa6829c4c9.pdf). Trace the batch to its source with the [local EXTF comparison](datev-qualification.de.md) and see what happens when the observed amount is wrong.
3. Replay the full case from the checksum-verified bundle on native Linux amd64. To exercise only the outbound slice from a clone, run the [alternate ERP layout](erp-fixture-fit.md) with Java 21 and reproduce the withheld invalid batch. [Offline walkthrough](v0.1.0-walkthrough.md)

## Verified evidence

| Area | Observed result and source |
| --- | --- |
| Release integrity | The 16 published assets matched their GitHub SHA-256 digests. The SHA-256 index and the sealed bundle both verified, with source `2da3cd430ca5c4bbb714ce21058194574a2bc96c`. [Release manifest](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/manifest.json) · [SHA-256 index](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/SHA256SUMS) |
| Intake and review | The expired signature snapshot deferred an official structured invoice. Authorized retry validated the same receipt. The scripted session authenticated as an AP reviewer, corrected the scan and approved its current revision. The quarantine control stayed blocked. [Release build and replay](https://github.com/artemsemdev/erechnung-ai/actions/runs/47596831233) · [Security evidence](../m2-security-evidence.md) |
| Accounting handoff | One released EXTF row matched locally to its synthetic source and receipt. Changing the observed amount failed reconciliation. On restore, EXTF replay produced identical bytes and one membership. [Local reconciliation #26](https://github.com/artemsemdev/erechnung-ai/issues/26) · [Recorded restore](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/offline-rehearsal.json) |
| Outbound ERP | Both cases from the alternate synthetic layout passed PDF/A-3 and EN 16931 validation. An invalid currency stopped publication. The versioned profile handled the renamed source headers. [ERP proof](erp-fixture-fit.md) |
| Recovery | The Linux replay verified blocked egress, recovered four original hashes, one pending review, one quarantined document and both issued PDFs, and returned to the original instance after rejecting an invalid upgrade configuration. [Recorded recovery](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/offline-rehearsal.json) · [German operator guide](betrieb-und-einfuehrung.de.md) |
| Extraction trade-off | Gross matched on 4/4 digital PDFs with that field present and IBAN matched on 6/6 digital PDFs. Gross and IBAN remained unresolved on all six scanned cases in the tested paths. The default is manual review of scans. The paired exercise recorded zero human timing observations. [Scorecard](scorecard.md) · [Failure analysis](../failure-analysis.md) |

## Decisions that shaped the result

- The field interviews raised supplier bank-change risk and original-document traceability. The design holds unverified bank changes and preserves the local receipt used in accounting reconciliation. [Interview evidence](../discovery/field-findings.md) · [Bank-detail decision](../decisions/0004-supplier-bank-details.md)
- Structured invoices bypass the model. The isolated worker screens first, and explicit application rules bind human approval to a revision. The Qwen evaluation supports manual review as the default scan route. [Architecture](../architecture/README.md) · [Security decision](../decisions/0006-untrusted-invoice-processing.md) · [Model decision](../decisions/0007-local-vision-profile.md)
- An alternate export required a mapping change only. A site-approved file and accounting expectations would determine whether the existing mapping is sufficient or a dedicated adapter is justified. [Integration decision](../architecture/integration-assessment.md)

## Evidence required for a future site

| Decision | Required evidence |
| --- | --- |
| Qualify a DATEV importer | An authorized operator, named product and version, an observed test import, reconciled values and an original-document lookup. [German test protocol](datev-qualification.de.md) |
| Qualify an ERP source | An approved sample from the site's export, owner-confirmed identifiers and tax expectations, and a validated issuance result or a documented gap. [ERP proof](erp-fixture-fit.md) |
| Start a supervised company pilot | Written sponsor approval, named AP and IT owners, site-specific procedures, supportable scanner and restore controls, the agreed manual baseline and stop criteria. [German pilot procedure](kundenpilot.de.md) · [Pilot record template](kundenpilot-protokoll.de.md) |
| Claim time savings or rollout readiness | Observed human timings, received-row and incident reconciliation, and a recorded sponsor decision. [Executive decision brief](entscheidungsvorlage.de.md) |

The public record covers the deployment profile and cases in the [support and acceptance matrix](../acceptance.md). The real-world gates remain documented for reuse when a site and its operators can participate.
