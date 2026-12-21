#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

# Finds new versions from the vendor feeds and hands every changed package to
# bump-one.sh, which commits it to its own `bump/<pkg>` branch, pushes it and
# starts the test workflow there. The test workflow merges the branch once every
# build passes.
#
# Environment:
#   GH_TOKEN  token for gh (the workflow's GITHUB_TOKEN is enough)
#   RETEST    "1" to start tests for bump branches that did not change
#   SUMMARY   file that receives a Markdown report (defaults to /dev/null)

export SUMMARY="${SUMMARY:-/dev/null}"
export RETEST="${RETEST:-0}"

cd "$(dirname "${BASH_SOURCE[0]}")"

make -BC ./ attr.json

# A dead vendor feed must not stop the other packages from being bumped.
FEED_LOG="$(mktemp)"
FEED_FAILED=
if ! make -k -BC ../pkgs/ all > "${FEED_LOG}" 2>&1
then
    cat "${FEED_LOG}"
    FEED_FAILED="$(sed -En 's|.*\*\*\* \[[^]]*pkgs/([^]]+)/vars\.json\] Error.*|\1|p' "${FEED_LOG}" | sort -u)"
    {
        echo '### Vendor feeds that failed'
        echo
        sed -En 's|.*\*\*\* \[[^]]*pkgs/([^]]+)/vars\.json\] Error ([0-9]+).*|- `\1` (exit \2)|p' "${FEED_LOG}" | sort -u
        echo
    } >> "${SUMMARY}"
else
    cat "${FEED_LOG}"
fi
rm -f "${FEED_LOG}"

REMOTE="$(git rev-parse --symbolic-full-name '@{u}' || git remote)"
REMOTE="$(cut -d '/' -f '3' <<< "${REMOTE}")"
REMOTE="$(head -n '1' <<< "${REMOTE}")"
export REMOTE

git remote set-head "${REMOTE}" -a

STATUS="$(git status --porcelain='v1' --untracked-files='all')"

PKGS="$(sed -En 's|^...pkgs/(.+)/[^/]+$|\1|p' <<< "${STATUS}")"
PKGS="$(tr '/' '#' <<< "${PKGS}")"
PKGS="$(sort -r <<< "${PKGS}")"
PKGS="$(awk '!s0[$0]++ && split($0, a0, "#") && (!s1[a0[1]]++ || a0[2])' <<< "${PKGS}")"

{
    echo '### Bumps'
    echo
} >> "${SUMMARY}"

FAILED=()
for PKG in $(cat <<< "${PKGS}")
do
    if ! jq -e 'any(. == "'"${PKG}"'")' ./attr.json
    then
        continue
    fi

    # A separate process keeps `set -e` in force for each package, and one
    # failing package can't stop the others.
    if ! ./bump-one.sh "${PKG}"
    then
        FAILED+=( "${PKG}" )
        echo "- \`${PKG}\`: bump failed, see the log" >> "${SUMMARY}"
    fi
done

git checkout -d "refs/remotes/${REMOTE}/HEAD"

# A bump branch whose package has nothing new any more (merged, or retired from
# the feeds) is stale: delete it, which also closes its pull request. Keep the
# branches of packages whose feed failed this time, and backfill branches.
for REF in $(git ls-remote --heads "${REMOTE}" 'bump/*' | cut -f '2')
do
    BRANCH="${REF#refs/heads/}"
    PTH="${BRANCH#bump/}"
    case "${BRANCH}" in
        bump/backfill/*) continue ;;
    esac
    if grep -qxF "${PTH//\//#}" <<< "${PKGS}" || grep -qxF "${PTH}" <<< "${FEED_FAILED}"
    then
        continue
    fi
    if git push "${REMOTE}" --delete "${BRANCH}"
    then
        echo "- \`${BRANCH}\`: nothing new for it any more, deleted" >> "${SUMMARY}"
    fi
done

if [[ -z "${PKGS}" ]]
then
    echo '- no new versions' >> "${SUMMARY}"
fi

if [[ "${#FAILED[@]}" -gt 0 ]]
then
    echo "failed to bump: ${FAILED[*]}" >&2
    exit 1
fi
