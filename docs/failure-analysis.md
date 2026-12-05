# Extraction failure analysis

**Status.** Report structure established. No extraction accuracy, review load or model benchmark has been measured for this report yet. The categories below are planned coverage.

| Failure class | What to reproduce | What to record |
| --- | --- | --- |
| Rotation or poor image quality | Rotated, skewed or low-contrast page with labeled fields | Page, extraction result, abstention, review or false-ready outcome |
| Handwritten annotations | Printed fields coexist with handwritten changes | Whether the model found the printed value, the annotation or insufficient evidence |
| Multipage table | Line items and totals span pages | Missing or duplicated lines, affected subtotal and source pages |
| Ambiguous party or payment details | Multiple candidate entities or a value with insufficient evidence | Evidence for the candidate, fields left open and whether policy held the invoice |
| Incorrect tax or document classification | Mixed VAT, reverse charge, correction or self-billing case | Parser/model output, expected classification and downstream booking disposition |
| System or policy hold | Model unavailable, invalid extraction or a supplier master mismatch | Failure stage, retry/backpressure behavior and the effect on approval or export |

## Report an experiment

Record benchmark ID and exact version, fixture split, commit, evaluator, rule versions, prompt and model revision, quantization, runtime and hardware. Compare deterministic extraction and at least two viable model configurations on the same held-out cases. Record peak memory, p95 latency per page and field accuracy with counts for each lane.

Report total evaluated invoices, abstentions, invoices sent to review, one primary review reason per invoice, and false-ready cases. Report overlapping failure flags separately. Distinguish extraction errors from correct policy holds. Time active reviewer work separately from wait time.

For each material failure, link the reproducible fixture or a permitted de-identified trace, record expected and observed behavior, then prioritise corrective work by risk, recurrence and reviewer effort. Link the rollout decision to the unresolved critical cases. Use LangSmith references only for approved datasets. [Evaluation plan](evaluation.md) · [Failure analysis #34](https://github.com/artemsemdev/erechnung-ai/issues/34)
