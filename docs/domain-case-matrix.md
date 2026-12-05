# German invoice acceptance cases

**Status.** The [synthetic M1 manifest](../samples/m1/manifest.json) records fixture IDs, SHA-256 hashes, expected values and application dispositions. The synthetic cases exercise application policy with a stub validator. Real conformance is exercised separately against the official cases. Customer-specific booking dispositions require an adviser review.

| Case | Expected pilot behavior | Test evidence |
| --- | --- | --- |
| Skonto | Preserve the documented terms, period and amount or rate. Show a review cue for an evidenced deadline. Flag ambiguity. | Test an explicit deadline and free-text ambiguity. Reconcile amount and due date against source. |
| Mixed VAT rates | Retain multiple VAT categories or rates and reconcile each subtotal and the gross total using explicit decimal rules. | Use two tax buckets in one invoice and one deliberately inconsistent total. |
| Reverse charge under § 13b UStG | Recognize the relevant source indication and preserve the tax category. Send unsupported booking treatment to review. | Check an explicit case and a negative where an ordinary zero amount gives insufficient evidence. [§ 13b UStG](https://www.gesetze-im-internet.de/ustg_1980/__13b.html) |
| Gutschrift and correction | Identify buyer-issued self-billing separately from a vendor correction. Retain the original reference or flag it as missing. | Exercise both document families and verify sign, original reference and disposition. [BMF e-invoicing FAQ](https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html) |
| Kleinbetragsrechnung | Recognize a candidate for the simplified rule at up to EUR 250 gross. Review if the applicable transaction or eligibility is unclear. | Exercise EUR 250.00, EUR 250.01 and a § 13b case below the boundary. § 33 excludes some transaction types, including § 13b. [§ 33 UStDV](https://www.gesetze-im-internet.de/ustdv_1980/__33.html) |
| Hybrid XML and visual conflict | Use embedded structured invoice data for fields, preserve the original artifact, and flag material disagreements when verified. | Compare a known matching case with a controlled difference in a critical field. [BMF e-invoicing FAQ](https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html) |
| Multipage tables, rotation and handwritten notes | Retain field/page evidence and abstain when a value or its origin cannot be determined. | Label cross-page rows, evidence regions and expected review results on held-out cases. |
| Bank details and duplicate receipt | Hold changed or unverifiable bank data when relevant. Treat identical bytes across source channels idempotently and review ambiguous business-key matches. | Use synthetic bank details and overlapping source labels. Prove one intake record, explainable holds and no duplicate export. |
| Untrusted document content | Limit document content and inference results to data proposals. Derive account selection, approval and export authority from domain rules. | Vary benign free-text content and mock invalid extraction results. Verify the same authorized decisions and zero side effects for rejected values. |

[Structured fixture work #35](https://github.com/artemsemdev/erechnung-ai/issues/35) · [Visual benchmark #10](https://github.com/artemsemdev/erechnung-ai/issues/10)
