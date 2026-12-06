#!/usr/bin/env bash
set -euo pipefail

version=${1:?Supply the release image tag}
reports=${2:?Supply the scan report directory}
mkdir -p "$reports"

for profile in app worker postgres; do
  report="$reports/$profile-trivy.json"
  trivy image --disable-telemetry --image-src docker --timeout 7m --scanners vuln --format json \
    --output "$report" "erechnung-$profile:$version"
  if ! jq -e '[.Results[]?.Vulnerabilities[]? | select(.Severity == "CRITICAL" and ((.FixedVersion // "") | length > 0))] | length == 0' "$report"; then
    echo "The $profile image contains a critical vulnerability with a published fix. See $report." >&2
    exit 1
  fi
done
