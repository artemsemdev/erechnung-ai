# Delivery roadmap

The [delivery board](https://github.com/users/artemsemdev/projects/4/views/3) groups issues by milestone and status. The [scope](docs/scope.md) defines the deliverables and the [acceptance plan](docs/acceptance.md) records the required evidence.

| Order | Milestone | Work and exit evidence |
| --- | --- | --- |
| 0 | [M0 · Project foundation](https://github.com/artemsemdev/erechnung-ai/milestone/1) | Publish the repository and delivery plan [#1](https://github.com/artemsemdev/erechnung-ai/issues/1). Establish reference invoices and validator evidence [#2](https://github.com/artemsemdev/erechnung-ai/issues/2). |
| 1 | [M1 · Structured intake](https://github.com/artemsemdev/erechnung-ai/milestone/2) | Confirm AP scope [#3](https://github.com/artemsemdev/erechnung-ai/issues/3). Define the invoice contract, application checks [#29](https://github.com/artemsemdev/erechnung-ai/issues/29), intake and validation. Demonstrate validated and quarantined inputs with zero model calls [#9](https://github.com/artemsemdev/erechnung-ai/issues/9). |
| 2 | [M2 · Reviewable AP pilot](https://github.com/artemsemdev/erechnung-ai/milestone/3) | Compare text extraction and local vision on labeled fixtures. Ship resumable review, customer booking rules, fixture-verified EXTF generation [#16](https://github.com/artemsemdev/erechnung-ai/issues/16) and repeatable extraction evaluation [#17](https://github.com/artemsemdev/erechnung-ai/issues/17). |
| 3 | [M3 · Outbound and handover](https://github.com/artemsemdev/erechnung-ai/milestone/4) | Validate generated ZUGFeRD [#19](https://github.com/artemsemdev/erechnung-ai/issues/19). Package deployment [#20](https://github.com/artemsemdev/erechnung-ai/issues/20), rehearse offline recovery [#27](https://github.com/artemsemdev/erechnung-ai/issues/27) and verify tag-based publishing [#30](https://github.com/artemsemdev/erechnung-ai/issues/30) before the v0.1.0 handover [#22](https://github.com/artemsemdev/erechnung-ai/issues/22). |
| Alongside M2–M3 | [M4 · Customer pilot qualification](https://github.com/artemsemdev/erechnung-ai/milestone/6) | Confirm an authorized DATEV test operator during discovery. Once the EXTF artifact exists, verify and reconcile an import in the named environment [#26](https://github.com/artemsemdev/erechnung-ai/issues/26). This evidence is required for customer pilot readiness. |
| Later | [Integration discovery](https://github.com/artemsemdev/erechnung-ai/milestone/5) | Select the next integration after the portfolio release [#23](https://github.com/artemsemdev/erechnung-ai/issues/23). Candidates include Peppol, ERP connectors and Excel import. |

After discovery, the schema and intake can progress in parallel. The PDF benchmark and ERP mapping can start after the invoice contract is in place. Durable review and preparation of the offline bundle can advance while extraction and outbound generation are developed. The complete offline rehearsal depends on the EXTF generator, the outbound generator and the bundle.

## How to pick up work

Take a task once its prerequisites are resolved and its artifact and acceptance criteria are clear. Open a focused PR linked to the issue and attach the acceptance evidence. Keep one implementation task in progress when working solo. Record the owner and evidence needed for external dependencies.
