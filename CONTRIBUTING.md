# Contributing

Choose an open issue whose prerequisites are resolved, or file an issue with the outcome, scope and acceptance evidence. The [roadmap](ROADMAP.md) links to the milestones and delivery board.

1. Create a short-lived branch for the issue using `feat/`, `fix/`, `eval/`, `docs/` or `chore/`. Use `main` as the PR base, or the milestone integration branch when one is in use.
2. With pre-commit installed, run `pre-commit install` once. Run `make check` before opening the PR. Repeat the reference validation when changing sample artifacts or their inputs.
3. Use a Conventional Commit PR title and link the issue. Complete Problem, Change, Eval impact, Risk and Rollback. Link the matching evaluation run for prompt, model or review-threshold changes.
4. Include an ADR in the PR for architecture changes. Update the scope or acceptance checklist when delivery expectations change.
5. Squash-merge issue PRs after their checks pass. When delivering a milestone from its integration branch, open one PR into protected `main` and use **Create a merge commit** after required checks pass. The merge retains the issue commits and their original SHAs. [Branching and release ADR](docs/adr/000-branching-strategy.md) · [M1 delivery history](docs/m1-delivery-history.md)

## Test-driven changes

1. For new behavior or a bug fix, start with a test that captures the expected outcome. Run it against the current code and confirm that it fails for the expected reason.
2. Make the smallest production change that passes the test. Refactor with the test passing, then run the relevant suites.
3. Use a unit test for business rules, a component test for interactions such as SQLite persistence, and an end-to-end test for a change to the installed CLI's user-visible contract. Record the test and outcome in the PR's **Eval impact**. [M1 test commands and evidence](docs/m1-verification.md#test-suites)

Use public reference invoices or synthetic documents in reproducible examples. Real invoices stay outside Git. The repository ignores `data/real/` and both pre-commit and CI reject files tracked there. Keep credentials, personal information and local reports outside GitHub. [Sample provenance](samples/README.md)
