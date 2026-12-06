#!/usr/bin/env bash
set -euo pipefail
version=0.69.3
checksum=1816b632dfe529869c740c0913e36bd1629cb7688bd5634f4a858c1d57c88b75
storage=$(mktemp -d "${RUNNER_TEMP:-/tmp}/erechnung-trivy.XXXXXX")
archive="$storage/trivy.tar.gz"
curl --fail --silent --show-error --location --retry 3 --max-time 120 \
  "https://github.com/aquasecurity/trivy/releases/download/v$version/trivy_${version}_Linux-64bit.tar.gz" \
  --output "$archive"
printf '%s  %s\n' "$checksum" "$archive" | sha256sum --check
tar -xzf "$archive" -C "$storage" trivy
rm -- "$archive"
if [ -n "${GITHUB_PATH:-}" ]; then printf '%s\n' "$storage" >> "$GITHUB_PATH"; fi
