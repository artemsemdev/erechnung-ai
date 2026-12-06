# Maintainer release process

Release Please 17.12.0 proposes a release version and changelog in read-only mode. Commit the reviewed metadata from a maintainer branch. The tag and publishing workflow own the release transition. The manifest declares the version that has been reviewed for publication. [Release Please CLI](https://github.com/googleapis/release-please/blob/v17.12.0/docs/cli.md)

| Conventional commit | Effect |
| --- | --- |
| `feat` | Feature entry and minor bump under the configured pre-1.0 strategy. |
| `fix` or `perf` | Fix or performance entry and patch bump. |
| `eval` | Visible Evaluations entry. It does not by itself create a feature-level bump. |
| `docs` and `chore` | Documentation or maintenance entries in the proposed notes. |

```sh
GH_TOKEN="$(gh auth token)" bash scripts/release_metadata.sh artemsemdev/erechnung-ai main
```

Review and commit the changelog, manifest, Python project version and lockfile using the maintainer identity. Once that PR is green and on `main`, the maintainer creates and pushes an annotated version tag from the exact reviewed commit.

```sh
git tag -a v0.1.0 -m 'erechnung-ai v0.1.0'
python3 scripts/verify_release_tag.py v0.1.0
git push origin refs/tags/v0.1.0
```

The tag workflow requires a stable version, annotation, matching project and manifest versions, and a commit in `main` history. The builder gets repository read permission. It builds the sealed images, produces CycloneDX reports, runs Trivy against the local images and rejects a fixable critical finding. The complete scan reports accompany the release. It reloads the package and runs the offline AP and recovery rehearsal. The publisher alone receives `contents: write`. It verifies uploaded digests while the release is a draft and only then publishes it. Retrying an existing published tag verifies its assets and preserves the single release. [Trivy image scanning](https://trivy.dev/docs/latest/guide/references/configuration/cli/trivy_image/)

The v0.1.0 preflight flagged the Go runtime embedded in the base PostgreSQL image's `gosu` binary. The package rebuilds the exact upstream `gosu` 1.20 commit with checksum-verified Go dependencies and a digest-pinned Go 1.26.11 builder. The image verifies that it can still switch to the `postgres` user. The same Trivy policy and offline restore exercise run against the rebuilt image. [Preflight report](https://github.com/artemsemdev/erechnung-ai/actions/runs/47595478990) · [Go security report](https://pkg.go.dev/vuln/GO-2026-4337) · [gosu 1.20 source and build metadata](https://github.com/tianon/gosu/releases/tag/1.20)

For a maintenance patch, branch from an approved older version when a supported installation needs a backport. The maintainer applies the reviewed fix and prepares version metadata on that line. Dry-run the `release-pr` calculation against that branch and verify a local annotated tag with `--main refs/heads/release/X.Y`. A maintenance release outside `main` history needs an explicit workflow reference for that supported line before a public tag is pushed.
