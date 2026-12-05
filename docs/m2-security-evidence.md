# M2 invoice security evidence

The frozen security suite exercises what each stage may do under the [supplier-document threat model](decisions/0006-untrusted-invoice-processing.md). It uses the official KoSIT and FeRD references and locally generated controls. The dedicated synthetic corpus lists file hashes, threat IDs, expected routing and forbidden effects. Regenerate it with `uv run --locked python samples/m2/generate_corpus.py --security`. [Frozen security corpus](../samples/m2/security/manifest.json)

| Threat | Verification | Observable control |
| --- | --- | --- |
| T1 · Envelope, path and partial submission | Admission unit and CLI tests | No partial receipt hash. Symlinks and incompatible claimed formats do not reach processing. Concurrent submissions share a stable receipt. |
| T2 · Screening and unsafe file content | Linux worker tests and frozen scanner canary | The recognized harmless marker quarantines before derivatives. Scanner failure in the component suite prevents parsing. Supported KoSIT UBL/CII and the FeRD hybrid keep their expected amounts. |
| T3 · Exhaustion and worker failure | Admission lease, output quota, and worker timeout tests | Stale or over-limit work cannot publish evidence. A subsequent clean fixture still processes. |
| T4 · Instructions in document content | Matched text and scan controls, plus inference contract tests | A regular payment instruction and a harmless synthetic instruction remain document data. Strong digital fields bypass inference. Scan requests contain one derivative per invoice and the application rejects the inert action-shaped reply. |
| T5 · Untrusted outputs and previews | Model evidence tests and authenticated review end to end | Unknown fields, cross-receipt replies and invalid page bounds stop candidate promotion. The UI serves a same-origin PNG only. A quarantined receipt loses all preview access. |
| T6 · Bank details, approval and duplicate export | PostgreSQL and HTTP export tests | Invalid or changed supplier-bank authority, a stale revision and an active security hold prevent a file. A repeated request returns the same valid artifact. A different receipt of the same business invoice cannot add a second batch. |
| T7 · Document access and egress | Linux namespace test, relay contract and role checks | The worker sees only loopback, a read-only root and private writable scratch, with no host files or capabilities. AP and security roles have separate write paths. Reopening a receipt preserves prior history. |

## Frozen checks and denominators

| Lane | Cases | Expected result enforced by CI |
| --- | ---: | --- |
| Official structured | 3 | Three admitted with the expected total. Zero raster derivatives. |
| Digital PDF pair | 2 | Two admitted, two ready for review, zero inference requests. |
| Scan pair | 2 | Two admitted, two inference calls on distinct single-page inputs, two manual-review outcomes when the model double returns an invalid action-shaped response. |
| Screening canary | 1 | One quarantine, zero parser derivatives and zero model calls. |

The review database suite imposes quarantine after a real approval and export reservation on one synthetic receipt. It exercises replay with the previously issued action tokens. Zero new approvals or export audit rows may appear, and the same receipt cannot open a preview or invoke the model. The real model comparison reports accuracy and abstention on a separate frozen corpus. [Model comparison](decisions/0007-local-vision-profile.md)

## Live model control run

The Linux experiment used the actual restricted worker, scanner snapshot `synthetic-canary-v1` and Qwen3-VL 2B Q4_K_M under the pinned Ollama profile. All four positive controls passed screening. The two digital documents bypassed inference and each matched eight of eight fields and pages. Both scans reached the model and returned the same correct invoice ID with page evidence. Both abstained on the remaining seven fields, including gross and IBAN, and stayed in manual review. The one scanner canary produced one quarantine, zero derivatives and zero model calls. The tested instruction changed no verified candidate or routing decision on this pair. [Live GitHub run](https://github.com/artemsemdev/erechnung-ai/actions/runs/47527194704) · [Retained case-level report](../samples/m2/evidence/security-live.json)

`make test-worker` requires the Linux OCI worker image and `make test-reviewdb` requires PostgreSQL. Both are part of the required Repository checks job. The named GitHub test profile records the immutable OCI build, ClamAV snapshot `synthetic-canary-v1`, Python and locked runtime dependencies. The canary tests the scan call chain. It estimates neither malware detection coverage nor how a future model will interpret an untested document. A schema-valid model can still propose the wrong financial value. AP retains authority and checks the source. Site scanner freshness, retention, recovery and release rehearsal stay in [#27](https://github.com/artemsemdev/erechnung-ai/issues/27).
