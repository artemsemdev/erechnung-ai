#!/usr/bin/env bash
set -euo pipefail

bundle=$(cd "${1:?Supply the offline bundle directory}" && pwd)
python3 "$bundle/offline_bundle.py" verify "$bundle"
docker image load --input "$bundle/images.tar.gz" >/dev/null
export BUNDLE_VERSION=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$bundle/manifest.json")
export HOST_UID=$(id -u) HOST_GID=$(id -g)
if stat -c '%g' /var/run/docker.sock >/dev/null 2>&1; then
  export DOCKER_GID=$(stat -c '%g' /var/run/docker.sock)
else
  export DOCKER_GID=$(stat -f '%g' /var/run/docker.sock)
fi
export PILOT_STATE=$(mktemp -d)
project="erechnung-smoke-$$"
stack=(docker compose --project-name "$project" --file "$bundle/compose.yml")
fixture_worker=""
cleanup() {
  "${stack[@]}" down --volumes >/dev/null 2>&1 || true
  if [ -n "$fixture_worker" ]; then docker image rm "$fixture_worker" >/dev/null 2>&1 || true; fi
  rm -rf -- "$PILOT_STATE"
}
trap cleanup EXIT
python3 - "$bundle/manifest.json" <<'PY'
import json,subprocess,sys
for tag,digest in json.load(open(sys.argv[1]))['images'].items():
    data = subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag], text=True).strip()
    if data != digest:
        raise SystemExit(f'Loaded OCI image differs: {tag}')
PY
"${stack[@]}" config --quiet
"${stack[@]}" run --no-deps --rm --entrypoint /app/.venv/bin/python operator /opt/operations/offline_operations.py prepare
"${stack[@]}" up -d --wait --wait-timeout 60 database review
for service in database review; do
  container=$("${stack[@]}" ps -q "$service")
  test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$container")" = none
done
for attempt in {1..25}; do
  if code=$(curl --silent --output /dev/null --write-out '%{http_code}' --unix-socket "$PILOT_STATE/review.sock" http://localhost/); then
    test "$code" = 401
    echo 'Verified image digests, network-none services, and authenticated review startup.'
    if [ -n "${2:-}" ]; then
      if python3 -c 'import json,os,sys,time; snap=json.load(open(sys.argv[1]))["scanner"]; sys.exit(not (snap["synthetic"] and (os.getenv("ERECHNUNG_REFRESH_FIXTURE")=="1" or time.time()-snap["updated_at"]>7*86400)))' "$bundle/manifest.json"; then
        scanner="$PILOT_STATE/fixture-signatures"
        python3 "$bundle/make_test_scanner_snapshot.py" "$scanner"
        fixture_worker="erechnung-rehearsal-worker:$project"
        docker build --pull=false --network=none --build-context "scanner=$scanner" \
          --build-arg "WORKER_BASE=erechnung-worker:$BUNDLE_VERSION" --tag "$fixture_worker" \
          --file "$bundle/scanner.Dockerfile" "$scanner"
        export ERECHNUNG_REHEARSAL_WORKER=$(docker image inspect --format '{{.Id}}' "$fixture_worker")
      fi
      python3 "$(dirname "$0")/offline_rehearsal.py" "$bundle" "$PILOT_STATE" "$project" "$2"
    fi
    exit 0
  fi
  sleep 1
done
"${stack[@]}" logs review >&2
exit 1
