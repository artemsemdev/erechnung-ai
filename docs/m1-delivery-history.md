# M1 structured intake delivery history

Eleven issue PRs landed in `feat/m1-structured-intake` in dependency order. Each issue PR shows its original commits. The M1 integration branch contains one squash commit per issue. [Milestone issues](https://github.com/artemsemdev/erechnung-ai/milestone/2) · [Archived M1 integration branch](https://github.com/artemsemdev/erechnung-ai/commits/history/m1-structured-intake)

| Order | Issue | Topic branch | Pull request | Integration commit |
| --- | --- | --- | --- | --- |
| 1 | [#3 Scope](https://github.com/artemsemdev/erechnung-ai/issues/3) | `docs/3-m1-scope` | [#37](https://github.com/artemsemdev/erechnung-ai/pull/37) | `93e26d4` |
| 2 | [#4 Contracts](https://github.com/artemsemdev/erechnung-ai/issues/4) | `feat/4-intake-contracts` | [#38](https://github.com/artemsemdev/erechnung-ai/pull/38) | `546800d` |
| 3 | [#5 Intake and storage](https://github.com/artemsemdev/erechnung-ai/issues/5) | `feat/5-classify-and-store` | [#39](https://github.com/artemsemdev/erechnung-ai/pull/39) | `e95abbb` |
| 4 | [#6 Format validation](https://github.com/artemsemdev/erechnung-ai/issues/6) | `feat/6-pinned-validators` | [#40](https://github.com/artemsemdev/erechnung-ai/pull/40) | `6eafea4` |
| 5 | [#7 Normalization](https://github.com/artemsemdev/erechnung-ai/issues/7) | `feat/7-normalize-invoices` | [#41](https://github.com/artemsemdev/erechnung-ai/pull/41) | `d0ed7d8` |
| 6 | [#35 Accounting fixtures](https://github.com/artemsemdev/erechnung-ai/issues/35) | `eval/35-structured-fixtures` | [#42](https://github.com/artemsemdev/erechnung-ai/pull/42) | `4102327` |
| 7 | [#8 Business checks](https://github.com/artemsemdev/erechnung-ai/issues/8) | `feat/8-business-checks` | [#43](https://github.com/artemsemdev/erechnung-ai/pull/43) | `ee7f45d` |
| 8 | [#32 Bank holds](https://github.com/artemsemdev/erechnung-ai/issues/32) | `feat/32-supplier-bank-holds` | [#44](https://github.com/artemsemdev/erechnung-ai/pull/44) | `6f15ab7` |
| 9 | [#29 CI](https://github.com/artemsemdev/erechnung-ai/issues/29) | `chore/29-application-ci` | [#45](https://github.com/artemsemdev/erechnung-ai/pull/45) | `d71c39e` |
| 10 | [#9 CLI](https://github.com/artemsemdev/erechnung-ai/issues/9) | `feat/9-structured-intake-cli` | [#46](https://github.com/artemsemdev/erechnung-ai/pull/46) | `ebb74e6` |
| 11 | [#48 Test layers](https://github.com/artemsemdev/erechnung-ai/issues/48) | `eval/48-m1-verification` | [#49](https://github.com/artemsemdev/erechnung-ai/pull/49) | `a9bd0c5` |

The M1 acceptance PR ran 52 unit tests, 24 component tests, one reference mapping test and seven CLI end-to-end tests with the pinned KoSIT and Mustang validators. The original delivery was squash-merged as `d309173`. The history repair connects the eleven original integration commits to `main`. [M1 acceptance PR #47](https://github.com/artemsemdev/erechnung-ai/pull/47) · [Acceptance CI](https://github.com/artemsemdev/erechnung-ai/actions/runs/47466495187) · [CI on the first `main` commit](https://github.com/artemsemdev/erechnung-ai/actions/runs/47467166874)

View the original M1 commits and their connection to `main` in a local clone.

```sh
git log --graph --oneline 558467f..main
```
