# M3 pilot scorecard and decisions

**Portfolio candidate.** Proceed to the v0.1.0 tag gate. The synthetic and public inputs completed the supported AP and outbound paths on the Linux amd64 rehearsal profile. Publication requires the tag workflow's exact-source verification, image scan, clean archive load and repeated offline rehearsal. [Acceptance plan](../acceptance.md) · [Offline rehearsal](offline-rehearsal.md)

**Customer pilot.** Pending. The application issued and replayed the EXTF file under its file-contract checks. The named DATEV import, reconciliation and supervised customer observations are open. Hardware, tax and active-time results need the agreed site profile and an authorized operator. [DATEV qualification #26](https://github.com/artemsemdev/erechnung-ai/issues/26) · [Customer pilot #33](https://github.com/artemsemdev/erechnung-ai/issues/33)

| Acceptance signal | Observed on the declared fixtures | Decision |
| --- | --- | --- |
| Structured path | Three official KoSIT/FeRD controls preserved their expected amounts inside the restricted worker. | Pass on the tested structured formats. |
| Ready without digital field corrections | Four of four complete digital PDFs had correct values and pages. Both deliberately incomplete or ambiguous PDFs routed to review. | Meets the 80% target on the complete digital PDF slice. |
| Critical-field quality | Digital gross matched on four of four present values. Digital IBAN matched on six of six PDFs. On six scans the baseline and both models left gross and IBAN unresolved. | Scans remain manual by default. |
| False-ready | Zero on the 12 frozen extraction fixtures. | Pass on the declared corpus. |
| Outbound validation | Two of two synthetic ERP invoices passed both PDF/A-3 and XML validation with a business-value round trip. Invalid input and unavailable tooling were withheld in installed-CLI tests. | Pass on the supported ERP profile. |
| Recovery and authorization | Four original hashes, one pending review and one quarantine recovered. EXTF replay returned the same bytes with one stored membership. | Pass on the Linux rehearsal. |
| AP active time | Zero human timing observations. | The one-minute target remains unverified for customer work. |

Sources and reproduction are in the [extraction analysis](../failure-analysis.md), [fixed benchmark manifest](../../samples/m2/manifest.json), [M3 offline evidence](../../samples/m3/evidence/offline-rehearsal.json), and [M3 issuance contract](../architecture/outbound-issuance.md).

## Matched review exercise

The simulated protocol enters every known field from the same labeled invoice in the manual condition. The assisted condition confirms a matching prefill and supplies a missing known value. A deliberately unresolvable value stays open. Each condition replays the same three cases 101 times. Timings are local script execution from field selection through form normalization. They measure neither reading time nor human input speed. The deployed scripted review took 0.507 seconds for its authenticated request sequence from start through the EXTF response. Source preflight and UI verification run independently from this microbenchmark. [Replay script](../../scripts/score_ap_pilot.py) · [Paired measurement record](../../samples/m3/evidence/ap-scorecard.json)

| Scenario | Manual fields entered | Assisted fields entered | Median scripted manual / assisted form time |
| --- | ---: | ---: | ---: |
| Routine digital PDF `dev-clear` | 8 | 0 | 14.625 / 14.416 µs |
| Conflicting gross `hold-ambiguous` | 7 | 0 | 10.625 / 11.208 µs |
| Scan with annotation `hold-annotation` | 8 | 8 | 12.958 / 13.083 µs |

The scripted digital path reduces field re-entry on these fixtures. The scan requires the same eight entries with either condition. The conflicting gross remains unresolved in both. Collect active reviewer time, corrections after review, supplier-specific exceptions and handoff reconciliation in the authorized pilot before making a savings or readiness claim.
