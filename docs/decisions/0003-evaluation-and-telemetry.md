# ADR 0003 · Local telemetry and reproducible evaluation

## Context

Customer financial data belongs on the pilot host. Hosted experiments can help compare extraction changes on approved datasets.

## Decision

Use local audit events and redacted operational metrics in deployment. Disable hosted tracing there and test outbound connectivity with egress blocked. Use versioned public or synthetic cases for fixture-based CI. Offer optional hosted LangSmith experiments for explicitly permitted cases and keep the baseline evaluator runnable offline after provisioning.

## Consequences

A PR can show reproducible case-level regressions without giving a hosted service access to customer documents. Live model runs must record runtime, hardware and revision because results depend on that environment. [LangSmith data plane](https://docs.langchain.com/langsmith/data-plane)
