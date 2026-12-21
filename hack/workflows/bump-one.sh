#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

# Commits one package's new version to `bump/<pkg>`: a bump commit with the new
# vars.json and a vers.json that marks the new version as "HEAD", then a vers
# commit that replaces "HEAD" with the bump commit's hash (a commit can't hold
# its own hash). Pushes the branch, opens a pull request when GitHub lets the
# token do so, and starts the test workflow on the branch.
#
# Usage: bump-one.sh <pkg>     (e.g. jetbrains-goland, jetbrains-pycharm#community)
# Environment: REMOTE, GH_TOKEN, RETEST, SUMMARY (see bump.sh)

PKG="${1}"
SUMMARY="${SUMMARY:-/dev/null}"
RETEST="${RETEST:-0}"
REMOTE="${REMOTE:-origin}"

cd "$(dirname "${BASH_SOURCE[0]}")"

PTH="${PKG//\#//}"
BRANCH="bump/${PTH}"
BASE="$(git symbolic-ref --short "refs/remotes/${REMOTE}/HEAD" | cut -d '/' -f '2-')"

git checkout -d "refs/remotes/${REMOTE}/HEAD"

TEMP="$(mktemp -d)/vers.json"
VERS="../../pkgs/${PTH}/vers.json"

PKG="${PKG}" nix eval --impure --show-trace --write-to "${TEMP}" -f './vers.nix'
jq -S '.' "${TEMP}" > "${VERS}"

# Keep an existing branch that already carries this exact update, even when the
# default branch moved on: re-pushing it would only restart its tests. Rebuild
# it when the shared Nix code or the package's own Nix code changed
# since, so it's tested with that, and when something else (a backfill) changed
# the package on the default branch, so the branch merges cleanly.
OLD="$(git ls-remote "${REMOTE}" "refs/heads/${BRANCH}" | cut -f '1')"

# Someone added commits on top of the bump (a fix to the package, say): a
# rebuild would drop them, so the branch is left alone until it merges.
if [[ -n "${OLD}" ]] && git fetch -q "${REMOTE}" "${OLD}" \
    && [[ "$(git log -1 --format='%s' "${OLD}")" != "vers ${PKG} at "* ]]
then
    git checkout -- ":/pkgs/${PTH}"
    echo "- \`${PKG}\`: \`${BRANCH}\` has commits on top of the bump, left as is" >> "${SUMMARY}"
    exit 0
fi

if [[ -n "${OLD}" ]] && git fetch -q "${REMOTE}" "${OLD}" \
    && git diff --quiet "${OLD}" "refs/remotes/${REMOTE}/HEAD" -- ':/util' ':/default.nix' \
        ":/pkgs/${PKG%%#*}" ':(exclude,glob)**/vars.json' ':(exclude,glob)**/vers.json' \
    && git diff --quiet "$(git merge-base "${OLD}" "refs/remotes/${REMOTE}/HEAD")" "refs/remotes/${REMOTE}/HEAD" -- ":/pkgs/${PKG%%#*}" \
    && git diff --quiet "${OLD}" -- ":/pkgs/${PTH}/vars.json" \
    && [[ "$(git show "${OLD}:pkgs/${PTH}/vers.json" | jq -cS 'map_values(keys)')" == "$(jq -cS 'map_values(keys)' "${VERS}")" ]]
then
    git checkout -- ":/pkgs/${PTH}"
    if [[ "${RETEST}" == '1' ]]
    then
        gh workflow run 'test.yaml' --ref "${BRANCH}"
        echo "- \`${PKG}\`: \`${BRANCH}\` already up to date, test started again" >> "${SUMMARY}"
    else
        echo "- \`${PKG}\`: \`${BRANCH}\` already up to date" >> "${SUMMARY}"
    fi
    exit 0
fi

VER="$(jq -r 'to_entries | map({ key, value: .value | last(to_entries[] | select(.value == "HEAD").key) }) | group_by(.value) | map("\(.[0].value)@\(map(.key | sub("-darwin"; "")) | join(","))") | join(" ")' "${VERS}")"

git add -v ":/pkgs/${PTH}"
git commit -m "bump ${PKG} to ${VER}"

HASH="$(git rev-parse 'HEAD')"

sed -E 's/(": ")HEAD(")/\1'"${HASH}"'\2/g' "${VERS}" > "${TEMP}"
jq -S '.' "${TEMP}" > "${VERS}"

git add -v ":/pkgs/${PTH}"
git commit -m "vers ${PKG} at ${HASH} as ${VER}"

rm -fv "${TEMP}"

git push -f "${REMOTE}" "HEAD:refs/heads/${BRANCH}"

PR_S="$(gh pr view "${BRANCH}" --json 'state' --jq '.state' || true)"
if [[ "${PR_S}" != 'OPEN' ]]
then
    # Needs "Allow GitHub Actions to create and approve pull requests" in the
    # repository settings. Without it the branch is still tested and merged,
    # just without a pull request to look at.
    gh pr create -B "${BASE}" -H "${BRANCH}" -t "${BRANCH}" -b "bump ${PKG} to ${VER}" || true
fi

gh workflow run 'test.yaml' --ref "${BRANCH}"

echo "- \`${PKG}\` ${VER}: pushed \`${BRANCH}\`, test started" >> "${SUMMARY}"
