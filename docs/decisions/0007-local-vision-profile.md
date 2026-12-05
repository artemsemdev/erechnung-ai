# ADR 0007 · Make scan review the default for the CPU pilot

**Status.** Accepted for M2.

## Context

Test whether local vision reduces manual work on top of the deterministic digital-text path. Measure useful evidence on matched cases, because a plausible field or a fast response alone does not help AP approve a receipt.

## Evidence

The frozen corpus has six digital PDFs and six scans, with three cases per lane in each of development and held-out. Each case has eight field-and-page checks. Explicit blanks for a missing or ambiguous value are scored separately from present-value coverage. On the two pinned models, 7 of 12 cases invoked inference: six scans and one incomplete digital PDF. Four complete digital PDFs bypassed the model and the conflicting digital PDF stayed in review. The experiment used a GitHub-hosted Azure x86_64 Linux runner and CPU-only Ollama 0.40.16, with downloaded weights mounted read-only and the runtime disconnected from network egress. The public experiment renders its frozen fixtures locally and exercises the same evidence validator and Unix inference transport as the pilot. Isolated scanner and admission authorization have their own integration suite. [Hosted experiment](https://github.com/artemsemdev/erechnung-ai/actions/runs/47524435504) · [2B predictions](../../samples/m2/evidence/qwen-2b.json) · [4B predictions](../../samples/m2/evidence/qwen-4b.json)

| Profile | Digital fields and pages | Scan fields and pages | Scan gross | Scan IBAN | Scan ready | CPU fallback p95 | Sampled peak container memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Digital text only | 48/48 | 0/48 | 0/6 | 0/6 | 0/6 | — | — |
| Qwen3-VL 2B Instruct Q4_K_M | 48/48 | 4/48 | 0/6 | 0/6 | 0/6 | 89.5 s | 4,421 MiB |
| Qwen3-VL 4B Instruct Q4_K_M | 48/48 | 4/48 | 0/6 | 0/6 | 0/6 | 152.1 s | 6,282 MiB |

Each model returned the correct invoice ID and page on two of three development scans and two of three held-out scans. Both had zero false-ready cases across the 12 documents. The p95 is nearest rank over seven attempted fallback documents, one page each, including service startup where observed. Digital text latency and total site throughput are separate measures. Memory is the maximum sampled Docker container usage. Exact model, prompt, dataset and evaluator hashes are in the prediction records.

## Decision and consequences

Use deterministic text where it provides complete evidence. Route scans to manual review by default. Keep the 2B profile available as an explicitly configured reference for further experiments. On this corpus it provided the same verified scan evidence as 4B with 1,862 MiB less sampled peak memory and a 62.6-second lower fallback p95. This profile requires the exact digest in the retained run. Re-evaluate the choice after improving amounts and IBAN on an independent corpus and measuring the intended host. A model candidate always needs source verification and independent financial authorization before export.
