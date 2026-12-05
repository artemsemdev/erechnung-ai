# ADR 0004 · Supplier bank-detail verification before export

## Context

An invoice can carry bank details that differ from its supplier record. A valid checksum establishes IBAN structure. Verification uses a separate master-data process. Reviewers need a clear stop reason and a way to resolve it outside the invoice itself.

## Decision

Compare normalized bank details to an active, independently verified master record for the identified supplier or approved payee. When bank details are material to the invoice, a mismatch or unverifiable supplier or master record blocks approval-ready status and EXTF export. A normal invoice approval carries no authority to dismiss the hold. A designated role uses an established independent channel to verify changes in master data. Recheck the invoice against the new revision, then obtain approval on the eligible invoice revision.

Keep document text and the vision model on the data side of the trust boundary. The model returns typed field proposals, evidence and abstentions. Domain code selects the booking rule, reads the master record, decides holds and authorizes export. Recheck the active master-data revision at export to handle concurrent changes.

## Consequences

The audit event records invoice, actor, reason and master-data revision with masked bank details in shared evidence. Cases such as an unknown supplier, approved payee, multiple accounts and non-transfer payment need explicit routing. A customer designates master-data and approval owners before pilot. [Implementation #32](https://github.com/artemsemdev/erechnung-ai/issues/32)
