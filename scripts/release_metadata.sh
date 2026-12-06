#!/usr/bin/env bash
set -euo pipefail
repo=${1:?Supply owner/repo}
branch=${2:?Supply the release source branch}
: "${GH_TOKEN:?Supply a GitHub read token for the dry run}"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
npm install --prefix "$work" --ignore-scripts --no-audit --no-fund release-please@17.12.0
node - "$work/node_modules/release-please" <<'JS'
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const root = process.argv[2];
const { DefaultVersioningStrategy } = require(path.join(root, "build/src/versioning-strategies/default.js"));
const { Version } = require(path.join(root, "build/src/version.js"));
const config = JSON.parse(readFileSync("release-please-config.json", "utf8"));
const strategy = new DefaultVersioningStrategy({ bumpMinorPreMajor: config["bump-minor-pre-major"] });
const change = (type) => ({ type, notes: [], breaking: false });
const version = Version.parse("0.1.0");
assert.equal(strategy.bump(version, [change("fix")]).toString(), "0.1.1");
assert.equal(strategy.bump(version, [change("feat")]).toString(), "0.2.0");
assert.deepEqual(config["changelog-sections"].find((section) => section.type === "eval"), {
  type: "eval", section: "Evaluations",
});
console.log("Maintenance patch 0.1.0 → 0.1.1; feature 0.1.0 → 0.2.0; Evaluations section enabled.");
JS
"$work/node_modules/.bin/release-please" release-pr --dry-run \
  --repo-url "$repo" --target-branch "$branch" --token "$GH_TOKEN" \
  --config-file release-please-config.json --manifest-file .release-please-manifest.json
