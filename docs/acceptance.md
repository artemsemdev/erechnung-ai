# Acceptance and release evidence

These checks define what a reviewer should be able to reproduce at each milestone. Implementation and observed results are tracked in the linked issues. Use the [evaluation plan](evaluation.md) for metric definitions and proposed numerical thresholds.

## Acceptance matrix

| Phase | Scenario | Expected result and evidence |
| --- | --- | --- |
| M0 · Foundation | Clean clone and reference validation | CI verifies the vendored fixture hashes. The sample guide gives the commands, pinned versions and observed KoSIT and Mustang results. [Reference invoices](../samples/README.md) |
| M1 · Structured intake | Submit the KoSIT UBL and CII cases separately, then the FeRD hybrid | The normal local entry point reports format, profile, original SHA-256, rule versions and findings. The two XML representations preserve equivalent critical business values. Expected non-blocking warnings remain visible. [#9](https://github.com/artemsemdev/erechnung-ai/issues/9) |
| M1 · Structured intake | Reimport identical bytes, submit malformed structured content and simulate a validator timeout | A repeat submission returns the same receipt and leaves one intake record. Malformed input and validator failure receive distinct blocking reasons. The structured suite completes without an inference service. [#9](https://github.com/artemsemdev/erechnung-ai/issues/9) |
| M2 · Reviewable AP pilot | Correct a flagged scan after restarting the service | Store field evidence and the review state across restart. Record the actor, reason and invoice revision on approval. Reject a stale revision. [#13](https://github.com/artemsemdev/erechnung-ai/issues/13) · [#14](https://github.com/artemsemdev/erechnung-ai/issues/14) |
| M2 · Reviewable AP pilot | Generate or retry a DATEV EXTF batch | The golden file matches the pinned contract and expected rows. Approval is required, and retrying an export does not duplicate booking rows. [#16](https://github.com/artemsemdev/erechnung-ai/issues/16) |
| M2 · Reviewable AP pilot | Run the frozen PDF and scan evaluation | Report per-lane counts, accuracy, abstention and latency. Critical-field regressions fail the gate. Publish the dataset and evaluator revision and the tested model/runtime configuration. [#17](https://github.com/artemsemdev/erechnung-ai/issues/17) |
| M3 · Outbound and handover | Produce and validate ZUGFeRD from ERP CSV | Supported inputs yield a valid container and profile with matching critical business values. Bad input and validator errors withhold the output. [#19](https://github.com/artemsemdev/erechnung-ai/issues/19) |
| M3 · Outbound and handover | Replay the pilot offline and recover from a named restore point | With egress disabled after provisioning, show intake, review, accounting file export and outbound issuance. Compare recovered hashes and pending review, and capture rollback evidence. [#27](https://github.com/artemsemdev/erechnung-ai/issues/27) |
| M4 · Customer pilot qualification | Import an EXTF fixture in a named DATEV test environment | Record the importer product and version, fixture hash, operator role, accepted rows, reconciliation results and errors or warnings. [#26](https://github.com/artemsemdev/erechnung-ai/issues/26) |

## What goes into the handover

Publish the artifact version or commit, fixture IDs, reproduction command, expected and observed behavior, and a link to the run or report. For an operational rehearsal, include hardware, software versions and recovery point. For an external test, identify the environment and operator role and publish only shareable evidence.

- **Portfolio v0.1.0.** Requires a passing reproducible demo, extraction evaluation, EXTF file-contract checks, validated outbound invoices and offline recovery evidence. The scorecard labels simulated sessions and reports the current DATEV qualification status. [Decision #21](https://github.com/artemsemdev/erechnung-ai/issues/21) · [Release #22](https://github.com/artemsemdev/erechnung-ai/issues/22)
- **Customer pilot readiness.** The decision also requires confirmed customer scope, an authorized operator, and a reconciled import in the named DATEV environment. Pending importer evidence leaves customer readiness pending. [Qualification #26](https://github.com/artemsemdev/erechnung-ai/issues/26)

[Discovery brief](discovery/README.md) · [Delivery scope](scope.md) · [Delivery by phase](https://github.com/users/artemsemdev/projects/4/views/3)
