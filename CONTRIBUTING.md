# Contributing

Choose an open issue whose prerequisites are resolved, or file an issue with the outcome, scope and acceptance evidence. The [roadmap](ROADMAP.md) links to the milestones and delivery board.

1. Create a short-lived branch from `main` using `feat/`, `fix/`, `eval/`, `docs/` or `chore/`.
2. With pre-commit installed, run `pre-commit install` once. Run `make check` before opening the PR. Repeat the reference validation when changing sample artifacts or their inputs.
3. Use a Conventional Commit PR title and link the issue. Complete Problem, Change, Eval impact, Risk and Rollback. Link the matching evaluation run for prompt, model or review-threshold changes.
4. Include an ADR in the PR for architecture changes. Update the scope or acceptance checklist when delivery expectations change.
5. Squash-merge through the protected branch after required checks pass. Use the [branching and release ADR](docs/adr/000-branching-strategy.md) for patches to a shipped release line.

Use public reference invoices or synthetic documents in reproducible examples. Real invoices stay outside Git. The repository ignores `data/real/` and both pre-commit and CI reject files tracked there. Keep credentials, personal information and local reports outside GitHub. [Sample provenance](samples/README.md)
