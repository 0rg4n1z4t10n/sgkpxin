#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

CONF="${CONF:-$(dirname "${BASH_SOURCE[0]}")/conf.json}"
VARS="${VARS:-$(dirname "${BASH_SOURCE[0]}")/vars.json}"

TMP0="$(mktemp)"
TMP1="$(mktemp)"

echo '{}' > "${TMP1}"

ARCHS=( $(jq -r 'keys[]' "${CONF}") )
for ARCH in "${ARCHS[@]}"
do
	if [[ "${ARCH}" == '~' ]]
	then
		continue
	fi

	CODE="$(jq -r '."'"${ARCH}"'".code' "${CONF}")"
	PLAT="$(jq -r '."'"${ARCH}"'".plat' "${CONF}")"
	TYPE="$(jq -r '."'"${ARCH}"'".type' "${CONF}")"
	
	LIVE="https://download.jetbrains.com/product?code=${CODE}&platform=${PLAT}&release.type=${TYPE}"
	META="https://data.services.jetbrains.com/products/releases?code=${CODE}&latest=true&type=${TYPE}"

	curl -Lfso "${TMP0}" "${META}"
	BUILD="$(jq -r '.[] | first.build' "${TMP0}")"
	VERSION="$(jq -r '.[] | first.version' "${TMP0}")"
	CHECKSUM_LINK="$(jq -r '.[] | first.downloads."'"${PLAT}"'".checksumLink' "${TMP0}")"
	# Record the download URL for MPS (its folder is the major.minor version,
	# which the URL in default.nix can't build) and wherever one is recorded
	# already; adding it everywhere would re-bump every JetBrains package.
	LINK=''
	if [[ "${CODE}" == 'MPS' ]] || jq -e '."'"${ARCH}"'".url' "${VARS}" > /dev/null 2>&1
	then
		LINK="$(jq -r '.[] | first.downloads."'"${PLAT}"'".link' "${TMP0}")"
	fi

	# JetBrains stopped building some products for this platform (MPS has no
	# Intel Mac build since 2026.2): keep the last version recorded for it.
	if [[ "${CHECKSUM_LINK}" == 'null' ]]
	then
		echo "no ${PLAT} download for ${CODE} ${VERSION}, keeping the recorded ${ARCH} version" >&2
		OUT="$(jq -S --slurpfile old "${VARS}" '. * { "'"${ARCH}"'": ( $old[0]."'"${ARCH}"'" // error("nothing recorded for '"${ARCH}"'") ) }' "${TMP1}")"
		cat <<< "${OUT}" > "${TMP1}"
		continue
	fi

	curl -Lfso "${TMP0}" "${CHECKSUM_LINK}"
	HASH="sha256-$(awk '{ print $1; }' "${TMP0}" | xxd -r -p | base64)"

	TIL="$(jq -c '."'"${ARCH}"'"."~" // {}' "${CONF}")"
	OUT="$(jq -S --arg url "${LINK}" '. * { "'"${ARCH}"'": ( '"${TIL}"' * { buildno: "'"${BUILD}"'", hash: "'"${HASH}"'", live: "'"${LIVE}"'", meta: "'"${META}"'", version: "'"${VERSION}"'" } * ( if $url == "" or $url == "null" then {} else { url: $url } end ) ) }' "${TMP1}")"

	cat <<< "${OUT}" > "${TMP1}"
done

rm -fv "${TMP0}"
mv -fv "${TMP1}" "${VARS}"
