# Evaluation and pilot acceptance

The thresholds below are **initial targets** for discovery to confirm. Sample and operational evidence will be added to the [pilot rehearsal](https://github.com/artemsemdev/erechnung-ai/issues/21).

| Signal | Measurement | Proposed gate |
| --- | --- | --- |
| Critical-field extraction | Exact match on normalized invoice number, currency, dates, totals, VAT amounts and IBAN when present. Report missing, wrong and abstained values separately. | No regression in totals or IBAN against the accepted baseline on the frozen cases. |
| No-correction rate | Correct, eligible invoices requiring zero field edits divided by all eligible invoices in the specified lanes. Approval remains required. | At least 80% for structured and clean PDF inputs combined. Publish each lane separately. |
| False-ready invoices | Cases marked ready for approval with a blocking condition or an incorrect required field. | Zero on the release fixture suite. |
| Outbound quality | Released golden outputs passing profile and container validation and critical-field round trip, divided by all released supported golden outputs. Also report valid fixture yield. | All supported golden inputs produce accepted outputs. Invalid inputs and validator errors release zero outputs. |
| AP effort | Active reviewer time per invoice, measured on the same scenario manually and with assistance. Report median, sample counts and time spent on exceptions. | Median assisted active time under one minute for the agreed routine slice. |
| Locality | Run the demo with documented blocked egress and inspect for external traffic. | Zero successful external connections during processing. |

Version source documents, labels, generation seed, splits, validation rules and the evaluator. Split by template and supplier family before tuning. Report fixture counts, edge-case mix, model and prompt revisions, hardware and p95 latency per page. Deterministic cases and saved predictions run in PR CI. Separately record live model runs for model, prompt and threshold changes.

Use the [German accounting case matrix](domain-case-matrix.md) for target coverage and publish [failure analysis](failure-analysis.md) with denominators, primary review reasons and priorities for remediation. Record the model selection ADR after measuring quality, latency and resource use on the same held-out cases.

A portfolio rehearsal can use synthetic inputs and a scripted reviewer. The report includes the EXTF file-contract checks and reports actual DATEV test import as verified, failed or pending. A verified importer claim requires the named environment and reconciliation evidence. [Acceptance plan](acceptance.md)
