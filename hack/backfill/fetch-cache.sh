#!/bin/bash
# fetch-cache.sh SAFE_NAME DIR: put into DIR the json of whichever recent data-SAFE_NAME artifact holds
# the most entries, when it holds more than the one already there (needs GH_TOKEN/GITHUB_TOKEN, actions: read)
set -euo pipefail
export GH_TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
NAME="data-${1}"
DIR="${2}"
mkdir -p "${DIR}"
BEST="$( [ -f "${DIR}/${1}.json" ] && jq '.entries | length' "${DIR}/${1}.json" || echo -1)"
for ID in $(gh api "repos/${GITHUB_REPOSITORY}/actions/artifacts?name=${NAME}&per_page=8" --jq '.artifacts[] | select(.expired | not) | .id'); do
    TMP="$(mktemp -d)"
    gh api "repos/${GITHUB_REPOSITORY}/actions/artifacts/${ID}/zip" > "${TMP}/a.zip" || continue
    unzip -oq "${TMP}/a.zip" -d "${TMP}/x" || continue
    F="$(find "${TMP}/x" -name "${1}.json" | head -n 1)"
    [ -n "${F}" ] || continue
    N="$(jq '.entries | length' "${F}")"
    if [ "${N}" -gt "${BEST}" ]; then cp "${F}" "${DIR}/${1}.json"; BEST="${N}"; echo "cache: artifact ${ID} (${N} entries)"; fi
done
