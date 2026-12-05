# M2 reviewable AP pilot delivery history

Each implementation issue has a topic branch and a pull request. The M2 integration branch keeps one squash commit per issue. The milestone merge connects that sequence to `main`. [M2 issues](https://github.com/artemsemdev/erechnung-ai/milestone/3) · [Archived integration branch](https://github.com/artemsemdev/erechnung-ai/commits/history/m2-reviewable-ap-pilot)

| Order | Issue | Topic branch | Pull request |
| --- | --- | --- | --- |
| 1 | [#54 Admission and quarantine](https://github.com/artemsemdev/erechnung-ai/issues/54) | `feat/54-secure-admission` | [#62](https://github.com/artemsemdev/erechnung-ai/pull/62) |
| 2 | [#10 PDF and scan benchmark](https://github.com/artemsemdev/erechnung-ai/issues/10) | `eval/10-pdf-scan-corpus` | [#63](https://github.com/artemsemdev/erechnung-ai/pull/63) |
| 3 | [#55 Isolated worker](https://github.com/artemsemdev/erechnung-ai/issues/55) | `feat/55-isolated-worker` | [#64](https://github.com/artemsemdev/erechnung-ai/pull/64) |
| 4 | [#15 Deterministic booking](https://github.com/artemsemdev/erechnung-ai/issues/15) | `feat/15-booking-rules` | [#65](https://github.com/artemsemdev/erechnung-ai/pull/65) |
| 5 | [#13 Durable review](https://github.com/artemsemdev/erechnung-ai/issues/13) | `feat/13-durable-review` | [#66](https://github.com/artemsemdev/erechnung-ai/pull/66) |
| 6 | [#11 Digital-text baseline](https://github.com/artemsemdev/erechnung-ai/issues/11) | `feat/11-text-layer` | [#67](https://github.com/artemsemdev/erechnung-ai/pull/67) |
| 7 | [#57 Review security holds](https://github.com/artemsemdev/erechnung-ai/issues/57) | `feat/57-review-security-holds` | [#68](https://github.com/artemsemdev/erechnung-ai/pull/68) |
| 8 | [#56 Bounded model gateway](https://github.com/artemsemdev/erechnung-ai/issues/56) | `feat/56-bounded-model` | [#69](https://github.com/artemsemdev/erechnung-ai/pull/69) |
| 9 | [#12 Measured local models](https://github.com/artemsemdev/erechnung-ai/issues/12) | `eval/12-local-qwen-comparison` | [#70](https://github.com/artemsemdev/erechnung-ai/pull/70) |
| 10 | [#14 German AP review](https://github.com/artemsemdev/erechnung-ai/issues/14) | `feat/14-ap-review-screen` | [#71](https://github.com/artemsemdev/erechnung-ai/pull/71) |
| 11 | [#16 DATEV handoff](https://github.com/artemsemdev/erechnung-ai/issues/16) | `feat/16-approval-bound-datev-export` | [#72](https://github.com/artemsemdev/erechnung-ai/pull/72) |
| 12 | [#58 Security regression](https://github.com/artemsemdev/erechnung-ai/issues/58) | `eval/58-invoice-security-regressions` | [#73](https://github.com/artemsemdev/erechnung-ai/pull/73) |
| 13 | [#17 Required evidence gate](https://github.com/artemsemdev/erechnung-ai/issues/17) | `eval/17-frozen-pilot-gate` | [#74](https://github.com/artemsemdev/erechnung-ai/pull/74) |
| 14 | [#34 Failure analysis](https://github.com/artemsemdev/erechnung-ai/issues/34) | `docs/34-m2-failure-analysis` | [#75](https://github.com/artemsemdev/erechnung-ai/pull/75) |

See the [verification guide](m2-verification.md) for reproduction and the [failure analysis](failure-analysis.md) for measured outcomes. In a clone of the repository, inspect the milestone graph with `git log --graph --oneline 1b37fb8..main`.
