# ADR 0005 · Validate the outbound ERP bridge early

## Context

The first release includes outbound ZUGFeRD from a bounded ERP CSV format. A small end-to-end proof can check the CSV contract, generation and validation independently of the visual extraction and review workflow.

## Decision

After the invoice contract and validator baseline, prioritize one representative ERP CSV mapping and one ZUGFeRD EN16931 output. Verify the PDF/A-3 container, the embedded profile and a round trip for amounts, identifiers and tax values. Use the proof to compare the bridge with the customer's ERP upgrade or an established product.

## Consequences

Acceptance for the public release covers the complete supported workflows. The early proof answers whether the ERP bridge is feasible with the available CSV. Company-specific deployment timing and tax treatment depend on the sponsor, ERP owner and adviser. Later candidates include Excel, additional ERP integrations, Peppol transport and approval-workflow replacement. [ERP contract #18](https://github.com/artemsemdev/erechnung-ai/issues/18) · [Outbound validation #19](https://github.com/artemsemdev/erechnung-ai/issues/19)
