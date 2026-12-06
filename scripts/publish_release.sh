#!/usr/bin/env bash
set -euo pipefail

repo=${1:?Supply owner/repository}
tag=${2:?Supply verified tag}
assets=${3:?Supply a verified artifact directory}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

find_release() {
  gh api "repos/$repo/releases" --paginate --slurp | jq -c --arg tag "$tag" '.[][] | select(.tag_name==$tag)'
}

verify_remote() {
  local info=$1 sums=$2 name checksum expected
  while read -r checksum name; do
    expected=$(jq -er --arg name "$name" '.assets[] | select(.name==$name) | .digest' <<< "$info")
    test "$expected" = "sha256:$checksum"
  done < "$sums"
  test "$(jq '.assets|length' <<< "$info")" = "$(( $(wc -l < "$sums") + 1 ))"
}

(cd "$assets" && sha256sum --check SHA256SUMS)
release=$(find_release)
if [ -n "$release" ] && [ "$(jq -r '.draft' <<< "$release")" = false ]; then
  gh release download "$tag" -R "$repo" --pattern SHA256SUMS --dir "$work"
  index_digest=$(sha256sum "$work/SHA256SUMS" | cut -d ' ' -f1)
  test "$(jq -er '.assets[] | select(.name=="SHA256SUMS") | .digest' <<< "$release")" = "sha256:$index_digest"
  verify_remote "$release" "$work/SHA256SUMS"
  echo "Verified the published assets for $tag."
  exit 0
fi
if [ -z "$release" ]; then
  gh release create "$tag" -R "$repo" --verify-tag --draft --title "$tag" --notes-file "$assets/RELEASE-NOTES.md"
fi
for path in "$assets"/*; do
  gh release upload "$tag" "$path" -R "$repo" --clobber
done
release=$(find_release)
test "$(jq -r '.draft' <<< "$release")" = true
verify_remote "$release" "$assets/SHA256SUMS"
index_digest=$(sha256sum "$assets/SHA256SUMS" | cut -d ' ' -f1)
test "$(jq -er '.assets[] | select(.name=="SHA256SUMS") | .digest' <<< "$release")" = "sha256:$index_digest"
gh release edit "$tag" -R "$repo" --draft=false
