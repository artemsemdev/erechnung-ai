# M1 scope and success criteria

This scope authorizes a CPU-only portfolio demonstration with public and synthetic evidence. The two field interviews inform the workflow and priorities. Customer operating limits and approval authority need agreement during qualification. [Field findings](field-findings.md) · [Customer pilot #33](https://github.com/artemsemdev/erechnung-ai/issues/33)

| Case | M1 disposition | Evidence or responsible role |
| --- | --- | --- |
| XRechnung 3.0.2 UBL 2.1 or CII, EUR commercial invoice | Accept when format, arithmetic and applicable bank checks pass. Preserve validator warnings. | The pinned KoSIT pair uses the same business case and a synthetic supplier master. |
| ZUGFeRD 2.5.2 EN16931 hybrid | Validate the container and structured profile. Use embedded CII as the field source and report whether the visual rendering was checked. Missing commercial evidence can lead to review. | Use the FeRD reference PDF and distinguish format conformance from booking readiness. |
| Known transfer with changed, missing or unverifiable bank data | Block and report the reason without approving an invoice-supplied bank update. | Exercise synthetic matching, mismatched and stale records. The future customer assigns the master-data owner. |
| Duplicate, malformed input or unavailable validation | Return the existing receipt for identical bytes. Route business-key candidates to review. Block malformed files and report tool failure separately. | Reproduce retry, concurrency, missing tool and timeout from the normal entry point. |
| PDF and scan, other profiles or unsupported accounting cases | Route visual input and unsupported profiles explicitly. Preserve available structured fields for accounting review where supported by the parser. | Apply the [accounting case matrix](../domain-case-matrix.md). Finance owns booking and tax treatment for exceptions. |

## Measurement decisions

The M1 gate exercises both KoSIT representations and the FeRD hybrid, plus practical negative and boundary cases. Critical comparison fields are source format/profile, invoice ID and date, currency, VAT breakdown, invoice totals and IBAN evidence. Require the exact expected outcome per fixture, no unexpected acceptance on blocking cases, one stored record per byte-identical input, and no inference runtime. Record the platform and actual validation durations with the demo result.

The wider [evaluation plan](../evaluation.md) defines proposed M2 metrics. Set cohort size, thresholds and the user's active-time baseline before tuning or comparison. No measured customer ROI is implied by the M1 suite.

## External decisions

| Open evidence | Responsibility and portfolio decision |
| --- | --- |
| Business sponsorship and permission to use customer documents | Customer sponsor and AP lead. Use approved public and synthetic cases for the portfolio. |
| Named DATEV test environment, receipt links and reconciliation | An authorized operator or tax adviser in [#26](https://github.com/artemsemdev/erechnung-ai/issues/26). M1 produces a local intake result. |
| ERP CSV contract and actual outgoing deadline | Customer ERP owner and sponsor in [#18](https://github.com/artemsemdev/erechnung-ai/issues/18). Use a synthetic, bounded CSV for the subsequent early proof. |
| Supplier-master owner and supported bookkeeping cases | Customer AP controller and tax adviser. Run the structured demo with a synthetic master and route unsupported cases to review. |
| Hardware for visual extraction | Customer IT operator and the benchmark in [#12](https://github.com/artemsemdev/erechnung-ai/issues/12). M1 targets the available Java 21 and Python toolchain on CPU. |

[Discovery issue #3](https://github.com/artemsemdev/erechnung-ai/issues/3) · [Acceptance plan](../acceptance.md)
