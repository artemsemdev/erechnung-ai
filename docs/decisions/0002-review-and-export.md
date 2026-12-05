# ADR 0002 · Durable review and approval-bound export

## Context

Review can pause for hours. Workers and users may retry after a restart. Approval and export must apply to the exact data the reviewer saw.

## Decision

Use LangGraph interrupts and a PostgreSQL checkpointer for resume. Store domain decisions and audit events independently of checkpoint mechanics. Bind approval to the invoice revision and require the current approval on export. Persist export membership with a uniqueness constraint and stable idempotency key before retrying external effects.

## Consequences

The application can reject stale approvals and show what changed. The persistence proof must exercise restart and concurrent review. Graph nodes may replay on resume, which makes the transaction boundaries and side effects part of acceptance. [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) · [DATEV Buchungsstapel](https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch)
