# ADR 0001 · Deterministic document routing

## Context

Structured invoices already contain typed data. Visual documents need extraction, and layout, OCR and model failures can misstate high-impact fields.

## Decision

Classify from content. Parse structured XML with format-specific validation and versioned rules. Treat a malformed invoice attachment as structured input that needs triage. For visual documents, test a local text-layer baseline before invoking Qwen through a constrained local endpoint. The canonical representation records field provenance and missing values.

## Consequences

The structured path is testable on CPU and repeatable under artifact pins. The visual path needs a labeled benchmark and calibrated abstention. Validation of the input profile and local booking eligibility will remain separate domain decisions. Evaluate Qwen3-VL on a fixed corpus before selecting production hardware. [Qwen model card](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct)
