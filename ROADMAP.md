# Delivery roadmap

The [GitHub Project](https://github.com/users/artemsemdev/projects/4) tracks issue status and prerequisites. The [scope](docs/scope.md) defines what each milestone must deliver.

| Order | Milestone | Work and exit evidence |
| --- | --- | --- |
| 0 | [M0 · Project foundation](https://github.com/artemsemdev/erechnung-ai/milestone/1) | Publish the repository and delivery plan [#1](https://github.com/artemsemdev/erechnung-ai/issues/1). Establish reference invoices and validator evidence [#2](https://github.com/artemsemdev/erechnung-ai/issues/2). |
| 1 | [M1 · Structured intake](https://github.com/artemsemdev/erechnung-ai/milestone/2) | Confirm AP scope [#3](https://github.com/artemsemdev/erechnung-ai/issues/3). Define the invoice contract and build intake, validators and checks. Demonstrate validated and quarantined inputs with zero model calls [#9](https://github.com/artemsemdev/erechnung-ai/issues/9). |
| 2 | [M2 · Reviewable AP pilot](https://github.com/artemsemdev/erechnung-ai/milestone/3) | Use labeled PDF/scan fixtures to compare text extraction and local vision. Ship resumable review, customer booking rules and approval-bound DATEV export [#16](https://github.com/artemsemdev/erechnung-ai/issues/16), with a repeatable extraction evaluation [#17](https://github.com/artemsemdev/erechnung-ai/issues/17). |
| 3 | [M3 · Outbound and handover](https://github.com/artemsemdev/erechnung-ai/milestone/4) | Validate generated ZUGFeRD [#19](https://github.com/artemsemdev/erechnung-ai/issues/19). Demonstrate offline deployment and recovery, rehearse the AP workflow and ship the portfolio handover [#22](https://github.com/artemsemdev/erechnung-ai/issues/22). |
| Later | [Integration discovery](https://github.com/artemsemdev/erechnung-ai/milestone/5) | Select the next integration after the pilot [#23](https://github.com/artemsemdev/erechnung-ai/issues/23). Candidates include Peppol, ERP connectors and Excel import. |

After discovery, the schema and intake can progress in parallel. Once the structured slice is usable, durable review can advance alongside the PDF benchmark. ERP mapping can start after the contract is in place. The pilot rehearsal depends on the accounting, evaluation and offline evidence.

## How to pick up work

Open a task once its prerequisite issues are resolved. Work through a PR linked to the issue and include the acceptance evidence. Where the next step requires a tax adviser, reviewer or specific hardware, record the owner and evidence still needed.
