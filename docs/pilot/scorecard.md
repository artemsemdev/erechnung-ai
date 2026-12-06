# M3 pilot scorecard and decisions

**Portfolio result.** The v0.1.0 release passed exact-source verification, image scanning, clean archive load and the repeated Linux amd64 rehearsal. The table retains the measured public and synthetic cases. [Release workflow](https://github.com/artemsemdev/erechnung-ai/actions/runs/47596831233) · [Portfolio closeout](portfolio-closeout.md)

**Customer pilot decision.** Deferred. The portfolio verifies the export and local reconciliation. A named external importer, site configuration and human timing observations are requirements for a future pilot. [Local EXTF proof](datev-qualification.de.md) · [Future pilot procedure](kundenpilot.de.md)

| Acceptance signal | Observed on the declared fixtures | Decision |
| --- | --- | --- |
| Structured path | Three official KoSIT/FeRD controls preserved their expected amounts inside the restricted worker. | Pass on the tested structured formats. |
| Ready without digital field corrections | Four of four complete digital PDFs had correct values and pages. Both deliberately incomplete or ambiguous PDFs routed to review. | Meets the 80% target on the complete digital PDF slice. |
| Critical-field quality | Digital gross matched on four of four present values. Digital IBAN matched on six of six PDFs. On six scans the baseline and both models left gross and IBAN unresolved. | Scans remain manual by default. |
| False-ready | Zero false-ready decisions and eight manual-review routes on the 12 frozen extraction fixtures. | Pass on the declared corpus. |
| Outbound validation | Two of two synthetic ERP invoices passed both PDF/A-3 and XML validation with a business-value round trip. Invalid input and unavailable tooling were withheld in installed-CLI tests. | Pass on the supported ERP profile. |
| Recovery and authorization | Four original hashes, one pending review and one quarantine recovered. EXTF replay returned the same bytes with one stored membership. | Pass on the Linux rehearsal. |

Sources and reproduction are in the [extraction analysis](../failure-analysis.md), [fixed benchmark manifest](../../samples/m2/manifest.json), [M3 offline evidence](../../samples/m3/evidence/offline-rehearsal.json), and [M3 issuance contract](../architecture/outbound-issuance.md).

## Fields re-entered in the fixture exercise

The manual condition enters every known field. The assisted condition confirms a matching prefill and enters missing known values. Both conditions leave an unresolved value open. [Replay script](../../scripts/score_ap_pilot.py)

| Scenario | Manual fields entered | Assisted fields entered | Review outcome |
| --- | ---: | ---: | --- |
| Routine digital PDF `dev-clear` | 8 | 0 | All known values were already prefilled in the assisted condition. |
| Conflicting gross `hold-ambiguous` | 7 | 0 | Gross remains unresolved in both conditions. |
| Scan with annotation `hold-annotation` | 8 | 8 | Both conditions require the same eight entries. |

The raw record retains timing from 101 scripted repeats per case and the authenticated HTTP sequence. Human review time remains unmeasured. A future pilot can time reading and field entry, track corrections and exceptions, and reconcile the handoff. [Paired measurement record](../../samples/m3/evidence/ap-scorecard.json) · [Pilot procedure](kundenpilot.de.md)

## Why scans default to manual review

In the frozen CPU comparison, Qwen recovered invoice IDs on four of six scans. Gross amounts and IBANs remained unresolved on all six in the baseline and both models. Digital PDFs with complete evidence used the deterministic path. The smaller model remains available as an opt-in experimental profile. [Model decision and pinned run](../decisions/0007-local-vision-profile.md) · [Failure analysis](../failure-analysis.md)
