# Delivery roadmap

The public portfolio is complete. The [delivery board](https://github.com/users/artemsemdev/projects/4/views/3) records work by milestone. The [closeout](docs/pilot/portfolio-closeout.md) links the evidence and the prerequisites for any future deployment.

| Order | Milestone | Work and exit evidence |
| --- | --- | --- |
| 0 | [M0 · Project foundation](https://github.com/artemsemdev/erechnung-ai/milestone/1) | Publish the repository and delivery plan [#1](https://github.com/artemsemdev/erechnung-ai/issues/1). Establish reference invoices and validator evidence [#2](https://github.com/artemsemdev/erechnung-ai/issues/2). |
| 1 | [M1 · Structured intake](https://github.com/artemsemdev/erechnung-ai/milestone/2) | Confirm AP scope [#3](https://github.com/artemsemdev/erechnung-ai/issues/3). Define the contract, [application checks #29](https://github.com/artemsemdev/erechnung-ai/issues/29), [accounting fixtures #35](https://github.com/artemsemdev/erechnung-ai/issues/35) and [bank-detail holds #32](https://github.com/artemsemdev/erechnung-ai/issues/32). Demonstrate intake with zero model calls [#9](https://github.com/artemsemdev/erechnung-ai/issues/9). |
| 2 | [M2 · Reviewable AP pilot](https://github.com/artemsemdev/erechnung-ai/milestone/3) | Establish the [security boundary for supplier documents](docs/decisions/0006-untrusted-invoice-processing.md) before visual extraction. Compare text and local vision on labeled fixtures. Ship resumable German review, customer booking rules, fixture-verified EXTF [#16](https://github.com/artemsemdev/erechnung-ai/issues/16), repeatable evaluation [#17](https://github.com/artemsemdev/erechnung-ai/issues/17) and [failure analysis #34](https://github.com/artemsemdev/erechnung-ai/issues/34). |
| 3 | [M3 · Outbound and handover](https://github.com/artemsemdev/erechnung-ai/milestone/4) | Validate generated ZUGFeRD [#19](https://github.com/artemsemdev/erechnung-ai/issues/19). Package deployment [#20](https://github.com/artemsemdev/erechnung-ai/issues/20), rehearse offline recovery [#27](https://github.com/artemsemdev/erechnung-ai/issues/27) and verify tag-based publishing [#30](https://github.com/artemsemdev/erechnung-ai/issues/30) before the v0.1.0 handover [#22](https://github.com/artemsemdev/erechnung-ai/issues/22). |
| 4 | [M4 · Portfolio closeout](https://github.com/artemsemdev/erechnung-ai/milestone/6) | Reconcile the published EXTF locally [#26](https://github.com/artemsemdev/erechnung-ai/issues/26), validate an alternate synthetic ERP export [#88](https://github.com/artemsemdev/erechnung-ai/issues/88), and publish the verified case and deployment decision [#33](https://github.com/artemsemdev/erechnung-ai/issues/33). |
| 5 | [M5 · Portfolio demonstration](https://github.com/artemsemdev/erechnung-ai/milestone/7) | Run the synthetic case in one command [#95](https://github.com/artemsemdev/erechnung-ai/issues/95). Trace screening, review and export guards [#96](https://github.com/artemsemdev/erechnung-ai/issues/96). Use both to publish real interface captures and scoped results [#97](https://github.com/artemsemdev/erechnung-ai/issues/97). |
| Decision record | [Integration discovery](https://github.com/artemsemdev/erechnung-ai/milestone/5) | Compare extension options and retain the versioned file path. A future adapter or connector requires evidence from a named site. [Integration decision](docs/architecture/integration-assessment.md) |

After discovery, the schema and intake can progress in parallel. Prioritize a small ERP-to-ZUGFeRD proof after the invoice contract and validators are ready. It can run independently of the visual extraction work. Durable review and preparation of the offline bundle can advance while extraction and outbound generation are developed. The complete offline rehearsal depends on the EXTF generator, the outbound generator and the bundle.

## Security work in M2

1. Implement bounded admission, quarantine and auditable reprocessing. [#54](https://github.com/artemsemdev/erechnung-ai/issues/54)
2. Isolate screening and parsers before text, rendering or OCR work enters the pilot. [#55](https://github.com/artemsemdev/erechnung-ai/issues/55) · [Text baseline #11](https://github.com/artemsemdev/erechnung-ai/issues/11)
3. Bound model input and output before evaluating Qwen. In parallel, integrate safe evidence and authorization guards once the worker and durable state are ready. [Inference #56](https://github.com/artemsemdev/erechnung-ai/issues/56) · [Review guards #57](https://github.com/artemsemdev/erechnung-ai/issues/57)
4. Run security regression checks through the completed review and export path before declaring M2 readiness. [Security evidence #58](https://github.com/artemsemdev/erechnung-ai/issues/58) · [Required evaluator #17](https://github.com/artemsemdev/erechnung-ai/issues/17)

The M3 handover packages the worker configuration and offline scanner updates, then rehearses blocked egress, quarantine persistence and recovery on the supported deployment. [Package #20](https://github.com/artemsemdev/erechnung-ai/issues/20) · [Offline rehearsal #27](https://github.com/artemsemdev/erechnung-ai/issues/27)

## When to revisit deployment

A consenting company, a named DATEV test operator, and a site-approved ERP sample can reopen the corresponding deployment questions. The portfolio closes on the published release, local checks and documented limits. [Evidence required for a future site](docs/pilot/portfolio-closeout.md#evidence-required-for-a-future-site)
