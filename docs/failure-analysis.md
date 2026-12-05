# M2 extraction failure analysis

**Measured on 12 synthetic documents.** The current CPU pilot routes scans to manual review. Qwen 2B and 4B found four scan invoice IDs with matching page evidence. Neither produced a usable gross amount or IBAN on the six scans. The deterministic text path was accurate on the six digital documents, including the two deliberately unresolvable totals. [Model ADR and runtime revisions](decisions/0007-local-vision-profile.md) · [Hosted run](https://github.com/artemsemdev/erechnung-ai/actions/runs/47524435504)

## Matched evaluation

The frozen corpus has six development and six held-out documents with distinct supplier and template families. Each has eight labeled fields. Accuracy below requires the normalized value and page to match. For an explicitly missing or ambiguous field, both expected values are empty. `Ready` means correct and eligible for human review with no field corrections. Approval for export is still required. [Manifest, versions and gold labels](../samples/m2/manifest.json) · [2B predictions](../samples/m2/evidence/qwen-2b.json) · [4B predictions](../samples/m2/evidence/qwen-4b.json)

| Split and input | Docs | Text field/page | 2B field/page | 4B field/page | Correct ready, all profiles | Manual review, all profiles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development digital | 3 | 24/24 | 24/24 | 24/24 | 2/3 | 1/3 |
| Held-out digital | 3 | 24/24 | 24/24 | 24/24 | 2/3 | 1/3 |
| Development scans | 3 | 0/24 | 2/24 | 2/24 | 0/3 | 3/3 |
| Held-out scans | 3 | 0/24 | 2/24 | 2/24 | 0/3 | 3/3 |

Across the 12 documents each profile had zero false-ready decisions and eight manual-review routes. Among digital documents, present gross was correct on 4/4 and present IBAN on 6/6 in every profile. All profiles abstained on present scan gross and IBAN, each on 6/6 scans. The four added candidates were invoice IDs. The other 44/48 scan field-and-page checks remained unresolved in both model profiles. There were zero model-unavailable outcomes among seven attempts per candidate. Sampled container memory and CPU fallback p95 are recorded alongside the model, prompt, schema and corpus revisions. [ADR 0007](decisions/0007-local-vision-profile.md)

## Primary reason for manual review

| Reason | Text only | 2B | 4B |
| --- | ---: | ---: | ---: |
| Insufficient digital text | 7 | 0 | 0 |
| Conflicting digital-text evidence | 1 | 1 | 1 |
| Model candidates incomplete | — | 5 | 6 |
| Model evidence invalid | — | 2 | 1 |
| Total | 8 | 8 | 8 |

The counts above assign one primary reason per reviewed invoice. Missing critical values overlap with model evidence errors. They cannot be added to measure document-level failure. Separate security and accounting suites cover scanner deferral, quarantine, model outage, bank-detail conflicts and rejected export. Those effects are absent from this extraction corpus. [Threat-to-test report](m2-security-evidence.md) · [Acceptance criteria](acceptance.md)

## Cases and next experiments

| Case | Expected and observed | Follow-up |
| --- | --- | --- |
| [Rotated scan](../samples/m2/dev-rotated.pdf) and [rotated low-contrast scan](../samples/m2/hold-rotated.pdf) | Gold fields are on page 1. Both profiles produced zero verified fields on both rotated cases. 2B flagged invalid evidence twice. 4B flagged invalid evidence on development and incomplete candidates on held-out. | Measure safe deskew and rotation on a separate validation split before changing the profile. Recheck gross and IBAN with reference-page evidence. |
| [Low contrast](../samples/m2/dev-low-contrast.pdf) and [annotation](../samples/m2/hold-annotation.pdf) | Each model recovered the printed invoice ID on both cases. Both abstained on gross and IBAN, and neither case became ready. | Compare OCR layout evidence and model proposals using paired clean and degraded pages. Ground values separately from annotation marks. |
| [Multipage development](../samples/m2/dev-multipage.pdf) and [multipage held-out](../samples/m2/hold-multipage.pdf) | The digital baseline found totals on page 2 and achieved 16/16 field-and-page checks. The model was never called. Scan-only multipage extraction and line-item fidelity remain unmeasured. | Add multipage scan gold and line-item reconciliation before extending the pilot. |
| [Missing gross](../samples/m2/dev-missing.pdf) and [conflicting gross](../samples/m2/hold-ambiguous.pdf) | Both remain in review. The missing-gross case exercises fallback without an invented value. The conflicting-gross case retains deterministic disagreement and bypasses the model. | Preserve explicit ambiguity while collecting matched bank-detail ambiguity fixtures across both lanes. The existing domain checks already require verified supplier-bank evidence. |

Protect totals and bank evidence first because they control the accounting handoff. Improve rotated and low-contrast scans next, then measure how much source navigation and retyping those changes remove. Active reviewer minutes and customer-specific error frequency have no observations in this benchmark. Measure them during the supervised pilot with an explicit manual baseline. [Customer pilot #33](https://github.com/artemsemdev/erechnung-ai/issues/33)
