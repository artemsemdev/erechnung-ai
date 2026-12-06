# What changed after the first two interviews

**Evidence.** Two real interviews in November 2026 supplied by the maintainer. B1 worked in accounts payable at an industrial SME with an existing ERP. S1 advised SMEs on tax and accounting. This public summary uses role codes and paraphrases. Process descriptions, past incidents and operational estimates are participant-reported. Pilot measurements and customer approval are pending.

| What we heard | Previous assumption | Delivery decision |
| --- | --- | --- |
| B1 described printable PDFs moving through a physical approval process. Delays affected cash-discount deadlines and month-end work. | Manual entry was the principal cost. | Measure active work and waiting time separately. Show a documented Skonto deadline in review. Defer replacing approval routing until the pilot identifies who owns that change. |
| B1 described a supplier bank-change incident and duplicate payment cases. | Valid syntax and routine review were sufficient initial controls. | Require an independently verified supplier master record for bank-detail changes. Add a hard hold and prove it with synthetic cases before the M1 demo. Treat cross-channel duplicates as a separate intake problem. |
| B1 reported uncertainty over the existing ERP's outbound e-invoice capability. | Outbound could wait until the entire inbound workflow was complete. | Pull forward a bounded ERP CSV to ZUGFeRD proof as soon as the contract and validators are ready. Validate company-specific timing and ERP options with the sponsor. |
| S1 described repeated downstream corrections in reverse-charge and credit cases, plus the need to trace a line back to its original document. | A well-formed export file was a sufficient demonstration. | Freeze an edge-case matrix, require a stable reference in the booking handoff, and verify traceability in the named DATEV importer. |
| B1 described visual handling of hybrid invoices. S1 emphasized source retention and procedure documentation. | A readable visual artifact and a technical runbook would suffice. | Retain embedded structured data and source bytes, cover conflicting visual and XML values in acceptance, and include a customer-specific Verfahrensdokumentation draft in handover. |
| B1 valued explainable suggestions, and S1 emphasized responsibility for reviewed bookings. | The visual extraction model might also help determine accounts. | Keep booking rules and all approval decisions explicit. Use the model for bounded field proposals on visual documents. |

## Remaining fieldwork

B1 and S1 cover AP and tax-adviser perspectives. The discovery target is three to five interviews, including a Geschäftsführer or controller who can own the pilot decision. Ask them to verify the current ERP export capability, decision date, operator ownership, acceptable data handling and the baseline used for benefits. A potential introduction is a lead. A company qualifies once its sponsor approves the trial, permitted data and publication boundaries.

**Questions for the next interview**

- Welche Rechnung ist zuletzt zu spät freigegeben worden? Wo ist sie liegen geblieben, und wer konnte die Verzögerung auflösen?
- Wie wird eine geänderte Bankverbindung geprüft? Wer pflegt und genehmigt die Stammdaten?
- Können wir mit freigegebenen Beispieldaten zeigen, welche CSV-Datei das ERP ausgibt und wie die Kanzlei Buchung und Originalbeleg abgleicht?
- Woran würde die Geschäftsführung nach zehn Arbeitstagen erkennen, ob der Vorschlagsbetrieb fortgesetzt werden soll?

[Discovery decisions #3](https://github.com/artemsemdev/erechnung-ai/issues/3) · [Portfolio decision](../pilot/portfolio-closeout.md) · [Future pilot procedure](../pilot/kundenpilot.de.md)
