# ADR 000 · Branching and release strategy

**Status.** Accepted.

## Context

One maintainer delivers an on-premises product in small, reviewable increments. Pull requests already run CI. A customer may need a patch on an installed release line while an upgrade is being scheduled. The branch model has to support that patch without adding day-to-day branch management.

## Decision

Use trunk-based development with protected `main`, short-lived branches and on-demand release branches. The GitHub ruleset requires a PR and a passing `Repository checks` job. Squash issue PRs to one commit each. For a milestone PR, use a merge commit so the issue commits and their original SHAs remain visible in the history of `main`. GitHub deletes the head branch after merge. [Main ruleset](https://github.com/artemsemdev/erechnung-ai/rules/28794598) · [M1 delivery history](../m1-delivery-history.md)

| Branch | Use |
| --- | --- |
| `main` | Integration and release baseline. Land changes through a reviewed PR with green required checks. |
| `feat/*`, `fix/*`, `eval/*`, `docs/*`, `chore/*` | Branch from `main` or the active milestone integration branch. Aim for one reviewable outcome in 1–3 days. Examples include `feat/scan-extraction`, `fix/iban-check`, `eval/degraded-scans`, `docs/runbook` and `chore/deps`. |
| Milestone integration branch | Merge issue PRs in dependency order. Run the full acceptance suite on the milestone PR into `main` and record evidence against the accepted commit. |
| `release/1.2` | Create from the matching shipped tag, such as `v1.2.0`, when an installed release line needs maintenance. Land the fix and tests on `main` first. Cherry-pick with `-x` onto a short branch from `release/1.2`, open a PR to that line and run its checks before tagging `v1.2.1`. |

Use a Conventional Commit PR title so the squash commit explains the change and Release Please can consume it. Use `feat:`, `fix:`, `perf:` and `eval:` for feature, fix, performance and evaluation changes, with `docs:` and `chore:` for supporting work. Link each PR to an issue in its [delivery milestone](../../ROADMAP.md). Record architecture decisions in the same PR as the change they govern.

Use the five-part [PR template](../../.github/PULL_REQUEST_TEMPLATE.md). A prompt, model or review-threshold change carries a before/after comparison against the same frozen cases. Link the LangSmith experiment for approved hosted evaluations and attach comparable offline results when the evaluation runs locally. Report sample counts, totals and IBAN accuracy separately and record the prompt, model, evaluator and threshold revisions. [Evaluation plan](../evaluation.md)

## Release flow

The release plan uses SemVer with `0.x` releases before the first stable version. Release Please derives a proposed version and changelog from conventional commits. The maintainer reviews and commits the generated release metadata in a release PR, then pushes the annotated `vX.Y.Z` tag from the passing release commit. Configure an Evaluations changelog section for `eval:` changes and verify changelog entries and versioning against a milestone merge when implementing release automation. [Release Please configuration](https://github.com/googleapis/release-please/blob/main/docs/manifest-releaser.md)

The tag workflow builds the matching Docker images and offline bundle, scans the image with Trivy, and publishes the GitHub Release with notes, digests, checksums and SBOM after verification. A maintainer-pushed tag gives the workflow an explicit trigger and keeps the tagged release tied to the reviewed commit. GitHub restricts recursive workflow events created through `GITHUB_TOKEN`. [GitHub workflow triggers](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)

## CI and document data

- **Active baseline.** The required CI workflow runs on every PR and on pushes to `main`. It checks fixture integrity and enforces the `data/real/` path guard through `make check`. The pre-commit hook uses the same command. Dependabot tracks GitHub Actions.
- **Application CI.** Add Ruff, one Python type checker, unit tests, mocked LangGraph tests and the fast local hooks with the application. Use Gitleaks for secrets, `pip-audit` for locked dependencies and Dependabot for dependency updates. Scan release images with Trivy.
- **Eval gate.** Keep a required check reporting for every PR and use path rules within the workflow to decide whether to run the evaluator. Include `prompts/`, `src/graph/`, model and review-threshold configuration, evaluator code, and fixtures or validation rules that can change the result. A relevant change must run the applicable checks. Totals and IBAN accuracy each meet the accepted baseline on matched cases. Once outbound issuance is available, all supported golden invoices pass profile, container and value checks, and invalid cases stay withheld. Whole-workflow path filters can leave required checks pending. [GitHub path filtering guidance](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow#using-filters-to-target-specific-paths-for-pull-request-or-push-events)
- **Invoice data.** Only public reference invoices and synthetic fixtures may enter Git. Real invoices stay in customer-managed storage outside Git. The repository ignores `data/`, including `data/real/`. The staging and CI check rejects tracked paths under `data/real/`. Hosted LangSmith datasets use approved public or synthetic cases. Store the dataset identifier and exact version in the evaluation configuration. Keep hosted dataset exports and customer traces outside Git. Local fixture evaluation stays reproducible after provisioning. [LangSmith dataset versioning](https://docs.langchain.com/langsmith/manage-datasets#version-a-dataset) · [Local telemetry decision](../decisions/0003-evaluation-and-telemetry.md)

## Implementation order

The [application checks issue](https://github.com/artemsemdev/erechnung-ai/issues/29) gates the first structured slice. The [evaluation issue](https://github.com/artemsemdev/erechnung-ai/issues/17) adds the extraction gate and [outbound issuance](https://github.com/artemsemdev/erechnung-ai/issues/19) adds the outbound validation cases. The [release automation issue](https://github.com/artemsemdev/erechnung-ai/issues/30) follows offline packaging and gates the portfolio release.

## Consequences

The default path has one integration branch and a reproducible record of why a change merged, how its impact was measured and how to roll it back. Each active maintenance line adds a backport and a second verification run, which the maintainer takes on when a supported installation requires it.
