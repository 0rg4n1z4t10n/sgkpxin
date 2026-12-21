#!/bin/bash
# fetch-cache.sh SAFE_NAME DIR: put the newest uploaded data-SAFE_NAME artifact's json into DIR,
# when it is newer than the one already there (needs GH_TOKEN or GITHUB_TOKEN with actions: read)
set -euo pipefail
export GH_TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
NAME="data-${1}"
DIR="${2}"
ID="$(gh api "repos/${GITHUB_REPOSITORY}/actions/artifacts?name=${NAME}&per_page=1" --jq '.artifacts[] | select(.expired | not) | .id' | head -n 1)"
[ -n "${ID}" ] || exit 0
TMP="$(mktemp -d)"
gh api "repos/${GITHUB_REPOSITORY}/actions/artifacts/${ID}/zip" > "${TMP}/a.zip"
unzip -oq "${TMP}/a.zip" -d "${TMP}/x"
F="$(find "${TMP}/x" -name "${1}.json" | head -n 1)"
[ -n "${F}" ] || exit 0
mkdir -p "${DIR}"
# keep whichever has more entries
NEW="$(jq '.entries | length' "${F}")"
OLD="$( [ -f "${DIR}/${1}.json" ] && jq '.entries | length' "${DIR}/${1}.json" || echo -1)"
if [ "${NEW}" -ge "${OLD}" ]; then cp "${F}" "${DIR}/${1}.json"; echo "cache: artifact ${ID} (${NEW} entries)"; fi
