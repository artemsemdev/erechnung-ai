#!/usr/bin/env bash
set -euo pipefail

version=${1:?Usage: build_offline_bundle.sh vX.Y.Z OUTPUT_DIRECTORY}
bundle=${2:?Supply a new output directory}
platform=${PLATFORM:-linux/amd64}
uv=${UV:-uv}
trivy=${TRIVY:-trivy}
postgres=postgres:18-alpine@sha256:0115267ab5a509022df9319c77be365cef335adb71556c75f60f5360ee247e71
case "$platform" in linux/amd64|linux/arm64) ;; *) exit 2 ;; esac
[[ "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.-]+)?$ ]]
mkdir -m 700 "$bundle"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
scanner=${SCANNER_CONTEXT:-$work/scanner}
if [ -z "${SCANNER_CONTEXT:-}" ]; then
  "$uv" run --locked python scripts/make_test_scanner_snapshot.py "$scanner"
fi
make fetch-validators UV="$uv"
app="erechnung-app:$version"
worker="erechnung-worker:$version"
db="erechnung-postgres:$version"
docker build --platform "$platform" --build-context validators=.local/validators \
  -f deploy/offline/Dockerfile --tag "$app" .
docker build --platform "$platform" --build-context validators=.local/validators --build-context scanner="$scanner" \
  -f deploy/sandbox/Dockerfile --tag "$worker" .
docker build --platform "$platform" --build-arg "POSTGRES_SOURCE=$postgres" \
  -f deploy/offline/postgres.Dockerfile --tag "$db" .
cp deploy/offline/compose.yml deploy/offline/scanner.Dockerfile scripts/offline_bundle.py scripts/serve_review_socket.py \
  scripts/smoke_offline_bundle.sh scripts/offline_rehearsal.py \
  scripts/make_test_scanner_snapshot.py \
  docs/pilot/betrieb-und-einfuehrung.de.md "$bundle/"
for profile in app worker postgres; do
  "$trivy" image --disable-telemetry --image-src docker --timeout 5m --format cyclonedx \
    --output "$bundle/$profile.cdx.json" "erechnung-$profile:$version"
done
docker image save "$app" "$worker" "$db" | gzip -n > "$bundle/images.tar.gz"
"$uv" run --locked python - "$version" "$platform" "$scanner" "$work/manifest-input.json" "$postgres" <<'PY'
import json
import subprocess
import sys
from pathlib import Path
from erechnung_ai.validators import KOSIT_CONFIG, KOSIT_JAR, MUSTANG_JAR, MUSTANG_RULES, KOSIT_RULES

version, platform, scanner, output, postgres = sys.argv[1:]
images = {}
for profile in ('app', 'worker', 'postgres'):
    tag = f'erechnung-{profile}:{version}'
    info = subprocess.check_output(['docker','image','inspect','--format','{{.Id}}\t{{.Os}}/{{.Architecture}}',tag], text=True).strip().split('\t')
    if info[1] != platform:
        raise SystemExit(f'Unexpected image platform for {tag}.')
    images[tag] = info[0]
snapshot = json.loads((Path(scanner) / 'snapshot.json').read_bytes())
model = json.loads(Path('samples/m2/evidence/qwen-2b.json').read_bytes())
manifest = {
    'schema_version': 1, 'source_revision': subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip(),
    'version': version, 'platform': platform, 'images': images, 'postgres_source': postgres,
    'validators': [{'name': item.filename, 'url': item.url, 'sha256': item.digest} for item in (KOSIT_JAR,KOSIT_CONFIG,MUSTANG_JAR)],
    'validator_rules': {'kosit': KOSIT_RULES, 'mustang': MUSTANG_RULES}, 'scanner': snapshot,
    'inference': {'default': 'manual_scan_review', 'optional_model': model['model'], 'digest': model['model_digest'],
                  'distribution': 'Preload separately on approved media. Use the private socket; no model weights in the default package.'},
}
Path(output).write_text(json.dumps(manifest), encoding='utf-8')
PY
python3 scripts/offline_bundle.py seal "$bundle" --metadata "$work/manifest-input.json"
python3 scripts/offline_bundle.py verify "$bundle"
