# Invoice lifecycle and EXTF release

A receipt moves through screening before the reviewer can act on its evidence. Review decisions are attached to a revision. EXTF issuance is a separate transaction that rechecks approval and security before storing or returning an artifact.

![Invoice lifecycle. Captured bytes pass a worker check before review. Security holds go back through screening under operator control. Approval gates the EXTF transaction, and stale evidence blocks export.](invoice-lifecycle.svg)

| Transition | Exact state or guard | Where to verify |
| --- | --- | --- |
| Capture and claim | `admission / admitted` records the original and hash. A worker claims that generation. Identical bytes reuse the existing receipt. | [Admission store](../../src/erechnung_ai/pilot/admission.py) · [Capture and lease tests](../../tests/test_pilot_admission.py) |
| Accept or hold a worker result | The eligible result is `processing / admitted`. `quarantined`, `deferred` and `review_required` block derived evidence. Unsupported envelopes or content use `unsupported`. An expired lease can defer before the processing stage. | [Worker result](../../src/erechnung_ai/pilot/worker.py) · [Restricted Linux tests](../../tests/e2e/test_pilot_worker_linux.py) |
| Reprocess and reopen | The security operator can requeue an eligible original. The gate increments the generation and clears worker output. Successful processing of that generation permits a fresh `pending` review revision. | [Review service](../../src/erechnung_ai/pilot/review_service.py) · [Review store](../../src/erechnung_ai/pilot/review.py) |
| Review and approve | The reviewer can edit a record into a new `pending` revision or reject the current `pending` revision. Approval first checks live worker evidence, bank verification, invoice rules and the booking proposal. A bank mismatch leaves the draft pending and hides approval. | [Review routes](../../src/erechnung_ai/pilot/review_ui.py) · [Approval boundaries](../../tests/test_pilot_approval.py) |
| Approve and hand off | `approved` is tied to a fingerprint covering the receipt, original hash, revision, generation, rules and scanner evidence, invoice, bank result and booking proposal. An edit clears the approval. | [Approval context](../../src/erechnung_ai/pilot/security.py) · [Durable review tests](../../tests/e2e/test_pilot_postgres.py) |
| Store or replay EXTF | Recheck actor, revision, evidence, approval fingerprint and export profile. The first export stores one membership and the file bytes. A permitted retry returns those bytes. A denied export leaves the review record as it was. | [EXTF transaction](../../src/erechnung_ai/pilot/datev.py) · [Export tests](../../tests/e2e/test_pilot_datev.py) |

The diagram's screening and export nodes describe operations. Stored states are the admission status and the review status listed above. The detailed artifact retains the pinned source references. [Archify source](invoice-lifecycle.lifecycle.json) · [System overview](README.md)
