#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

# Microsoft Edge stopped publishing macOS releases in the Microsoft AutoUpdate
# feeds after 134 (2025). The Edge release API lists every channel's current
# universal macOS package with its download URL and SHA256.

CONF="${CONF:-$(dirname "${BASH_SOURCE[0]}")/conf.json}"
VARS="${VARS:-$(dirname "${BASH_SOURCE[0]}")/vars.json}"

META='https://edgeupdates.microsoft.com/api/products'

PROD="$(jq -r '."universal-darwin".prod' "${CONF}")"
case "${PROD}" in
	'EDGE01') CHAN='Stable' ;;
	'EDBT01') CHAN='Beta' ;;
	'EDDV01') CHAN='Dev' ;;
	'EDCN01') CHAN='Canary' ;;
	*) echo "unknown Edge product ${PROD}" >&2; exit 1 ;;
esac
LIVE="$(jq -r '."universal-darwin".live' "${CONF}")"

TMP0="$(mktemp)"
curl -Lfso "${TMP0}" "${META}"

REL="$(jq -c --arg chan "${CHAN}" '[.[] | select(.Product == $chan) | .Releases[] | select(.Platform == "MacOS" and .Architecture == "universal" and any(.Artifacts[]; .ArtifactName == "pkg"))] | sort_by(.ProductVersion | split(".") | map(tonumber)) | last' "${TMP0}")"
rm -fv "${TMP0}"

VERSION="$(jq -er '.ProductVersion' <<< "${REL}")"
URL="$(jq -er '.Artifacts[] | select(.ArtifactName == "pkg") | .Location' <<< "${REL}")"
SHA="$(jq -er '.Artifacts[] | select(.ArtifactName == "pkg" and .HashAlgorithm == "SHA256") | .Hash' <<< "${REL}")"
HASH="sha256-$(tr '[:upper:]' '[:lower:]' <<< "${SHA}" | xxd -r -p | base64)"

jq -nS --arg hash "${HASH}" --arg live "${LIVE}" --arg meta "${META}" --arg url "${URL}" --arg version "${VERSION}" \
	'{ "universal-darwin": { hash: $hash, live: $live, meta: $meta, url: $url, version: $version } }' > "${VARS}.tmp"
mv -fv "${VARS}.tmp" "${VARS}"
