# Discovery brief

**Status.** Working discovery brief. The portfolio rehearsal uses public or synthetic cases. [Evidence log](field-findings.md) · [Discovery issue #3](https://github.com/artemsemdev/erechnung-ai/issues/3)

## Pilot decision

Can an accounts payable team reduce active invoice-entry time on a company-managed host while preserving source evidence, correction history and approval before accounting handoff?

The working scenario is one German company with domestic B2B suppliers. AP receives mixed invoice formats, a controller owns the approval policy, a tax adviser receives a booking batch, and an IT operator owns the host. Treat the customer workflow, volumes and roles as assumptions until verified.

## Questions to resolve

| Role | Questions | Evidence to record |
| --- | --- | --- |
| Accounts payable reviewer | How do invoices arrive? Which formats, tax cases and exceptions are frequent? Which fields are checked against the source? What causes a return to the supplier? | Current workflow, representative case mix, correction points, manual timing protocol and sample count. |
| Controller | Who may approve or re-open an invoice? What happens on a vendor or bank-detail change? Which errors block further processing? | Approval policy, required audit fields, definition of a false-ready invoice and stop criteria. |
| Geschäftsführer or sponsor | Which bottleneck would justify a pilot? Can the ERP supplier cover the outbound gap in time? Who can authorize the trial and the evidence that may be shared? | Decision owner, alternatives, pilot approval and a time-and-cost baseline. |
| Tax adviser or authorized DATEV operator | Which product, version, booking period and mapping can be verified? Which values must reconcile after import? | Availability of a test environment, agreed operator role, evidence that may be shared and the reconciliation checklist. |
| IT operator | What host, storage, network and model constraints apply? What can be backed up and restored? Who owns day-to-day operations? | Host and hardware profile, egress policy, storage and retention assumptions, recovery expectations and owner. |

## Starting scope matrix

Use this matrix as the starting point for the issue #3 decision. Pin supported document types, currencies and VAT cases before implementation, and link each accepted combination to a named fixture or test case.

| Input or handoff | Working scope | Expected disposition or evidence |
| --- | --- | --- |
| XRechnung UBL and CII | XRechnung 3.0.2 with pinned KoSIT rules | Normalize supported invoices and surface validation findings. Quarantine malformed or invalid structured input. |
| Hybrid invoice | FeRD ZUGFeRD 2.5.2 EN16931 reference baseline | Read the embedded invoice XML and check the container and profile. Track newer rules as a separate compatibility decision. |
| Plain PDF and image-only scan | Synthetic and approved reference inputs in the pilot corpus | Return candidate fields with evidence or abstention. Send ambiguous fields and failed checks to review. |
| Accounting handoff | One EUR EXTF booking-batch contract with a versioned customer mapping | Generate a file only for a current approved revision. Track actual DATEV importer qualification separately. |
| Outbound ERP CSV | One versioned CSV dialect and a bounded ZUGFeRD EN16931 profile | Release a validated artifact when the embedded values match the canonical invoice. |
| Unsupported or out-of-scope cases | Additional invoice families, tax cases and profiles pending evidence | Produce an explicit unsupported or review outcome. Document the exception owner and next action. |

## What issue #3 must leave behind

- A workflow description and support matrix with the source of each decision. Use **observed**, **simulated** or **outstanding** for the underlying evidence.
- A pilot measurement plan with the population, critical fields, sample sizes, timing method and thresholds fixed before tuning. [Evaluation plan](../evaluation.md)
- A recorded decision or owner for open questions about DATEV test access, model hardware and which profile versions enter the pilot. Use synthetic data for the portfolio rehearsal while external evidence is outstanding.
- A link from issue #3 to the agreed scope and the first end-to-end acceptance scenario. Keep any credentials or customer documents outside the public repository.
- A record of which findings changed scope. Aim for three to five interviews, including a decision owner. [Evidence log](field-findings.md)

[Frozen M1 scope and open evidence](m1-scope.md) · [Delivery scope](../scope.md) · [Acceptance plan](../acceptance.md)
