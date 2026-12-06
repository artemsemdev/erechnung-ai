# Portfolio scope and deliverables

**Decision to support.** Can a German mid-sized business reduce manual invoice entry on one company-managed host while preserving review evidence and an explicit accounting approval?

**Pilot scenario.** A small accounts payable team receives supplier invoices across structured and visual formats. A controller needs to see which invoices require action and why. A tax adviser receives a file for DATEV. One IT operator maintains the host. The scenario starts from stated assumptions. Interview notes, measurements and DATEV test-import evidence must carry their source and date. [Discovery brief](discovery/README.md) · [Discovery issue](https://github.com/artemsemdev/erechnung-ai/issues/3)

The structured intake phase includes a hard hold on unverified bank changes. Run a bounded ERP-to-ZUGFeRD proof once the contract and validators are ready. Each booking row must trace back to its original document.

## What ships

| Stage | What is delivered | How it is accepted |
| --- | --- | --- |
| M0 · Project foundation | Public repository and roadmap, planning board, architecture decisions, starter CI, pinned reference invoices and a repeatable validator check. | An independent reader can find the delivery order, run fixture checks and reproduce the reference validation. |
| M1 · Structured intake | Local upload or drop folder, preserved and hashed originals, XRechnung UBL 2.1 and CII intake, ZUGFeRD EN16931 hybrid intake, normalized invoice data and explainable validation status. | A fresh run reads both XML syntaxes and the hybrid fixture without an inference service. Corrupted structured input and failed validators produce an explicit blocked outcome. Repeated intake creates one document record. |
| M2 · Reviewable AP pilot | Text-layer extraction, manual scan review, an optional local Qwen experiment, field evidence, correction UI, durable approval, rules-based draft booking and DATEV EXTF Buchungsstapel export. A frozen evaluation set and regression report accompany the pilot. | A reviewer corrects and approves a flagged invoice after restarting the service. Missing evidence remains visible. Unapproved or stale revisions cannot export. A synthetic batch matches the pinned file contract and expected rows. |
| M3 · Outbound and handover | ERP CSV mapping, validated ZUGFeRD PDF/A-3 output, offline single-host bundle, backup/restore runbook, release artifacts and a short public case walkthrough. | The supported outbound corpus passes profile and container validation and business-value round-trip checks. The demo runs after disconnecting egress, and a restore drill recovers original documents and pending review. The report records counts, failures, the portfolio release decision and the current customer pilot status. |
| M4 · Portfolio closeout | Local EXTF reconciliation, a validated alternate synthetic ERP layout, the public case and a deployment decision. | Local reconciliation matches one released row to its original and rejects a wrong amount. The alternate layout issues two validated PDFs and withholds an invalid batch. The decision records the release evidence and the criteria for a future site. |

## Business scope

| Area | Pilot boundary |
| --- | --- |
| Customer | One company per deployment. German domestic B2B supplier invoices. EUR-first, with an explicit document-type and VAT support matrix. Cases outside that matrix get a visible review or unsupported result. |
| Inbound | XRechnung 3.0.2 UBL/CII and ZUGFeRD EN16931 as the structured baseline. Plain PDF and image-only PDF are extraction inputs. Support for further profiles, credit notes and complex tax cases depends on fixture coverage. |
| Accounting | Versioned configuration for ledger account, counter-account, tax key and cost center, with SKR03/SKR04 examples. The demonstrated boundary is local file export and reconciliation to its source. Import qualification, automated posting, bank payments and DATEV certification require separate evidence and scope. |
| Approval controls | Independently verify supplier bank-detail changes. Block approval-ready status and export while a material mismatch or unverifiable supplier is unresolved. Review includes German explanations, source evidence and keyboard access. |
| Outbound | Versioned ERP CSV contract and one ZUGFeRD EN16931 profile to start. Excel, ERP connectors, Peppol transport and B2G delivery are follow-ups. |
| Deployment | One documented Linux host using Docker Compose. Structured path is CPU-only. Model size, hardware and latency are recorded when benchmarked. Retention and deletion are documented with operator responsibilities. The product does not claim GoBD or tax compliance. |
| Data | Public fixtures and generated synthetic documents support CI and the demo. Access, retention, encryption and external processing for any future customer data need a pilot agreement. |

Use the [accounting case matrix](domain-case-matrix.md) to agree supported and explicitly reviewed cases, including Skonto, mixed VAT, reverse charge and credit documents. [Failure analysis](failure-analysis.md) records where the workflow needs correction and how much review work it creates.

## What the walkthrough must show

1. Import an official XRechnung invoice. Show its validation status, original hash and field references. Repeat the import and observe that it resolves to the same record.
2. Import a scan with an ambiguous field. Open the source region, correct the value, restart while review is pending, then approve and inspect the resulting audit event.
3. Generate an EXTF batch for the approved revision. Demonstrate that a stale approval or a second request produces no duplicate booking row. Reconcile the released EXTF with the synthetic source and check the wrong-amount control.
4. Generate a hybrid invoice from synthetic ERP rows. Inspect its PDF, embedded XML and validation output. Submit invalid input and confirm that the generator withholds the file.
5. Replay the flow on the documented host with egress disabled after provisioning. Recover a pending invoice from backup and show the measured scorecard and remaining limitations.

The handover includes the demo input set, setup and recovery instructions, a versioned support matrix, evaluation results, and release artifacts with checksums and a software bill of materials.

## Decisions for a future customer pilot

| Decision | Owner or evidence needed | Fallback if evidence is missing |
| --- | --- | --- |
| Representative invoice mix and human effort baseline | AP reviewer and controller | Label the rehearsal as simulated and publish fixture coverage. |
| Booking mappings and actual DATEV import | Tax adviser or authorized DATEV test operator | Use the public file-contract evidence and local comparison as technical preparation. |
| Supported model configuration and hardware budget | IT operator and benchmark evidence | Ship the structured workflow on CPU and document visual-path constraints. |
| ZUGFeRD 2.6.0 support | Matching release rules and a wider positive/negative compatibility matrix | Keep the 2.5.2 reference baseline and report newer smoke cases separately. |

## Delivery contract

- Every issue names a demonstrable outcome, a bounded scope, acceptance criteria and native prerequisites where applicable.
- A release gate requires observable evidence with fixture or run identifiers and component/rule versions. Simulated evidence is labeled as such. Missing external DATEV acceptance stays visible.
- Keep process decisions in the domain record. A graph checkpoint supports resume; the audit event records who acted, when, on which revision and with what result.
- Track metrics per document lane and record their denominators. An invoice can need zero corrections and still require accounting approval. [Evaluation plan](evaluation.md)

[Acceptance plan](acceptance.md) · [Sequenced work](../ROADMAP.md) · [Delivery by phase](https://github.com/users/artemsemdev/projects/4/views/3)
