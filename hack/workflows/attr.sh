#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

REMOTE="$(git rev-parse --symbolic-full-name '@{u}' || git remote)"
REMOTE="$(cut -d '/' -f '3' <<< "${REMOTE}")"
REMOTE="$(head -n '1' <<< "${REMOTE}")"

git remote set-head "${REMOTE}" -a

# Only what this checkout changed since it left the default branch: a branch
# that is behind would otherwise count every newer change there as its own.
# On a push, only what the push changed (BEFORE is the previous tip).
BASE="$(git merge-base HEAD "refs/remotes/${REMOTE}/HEAD")"
if [[ -n "${BEFORE:-}" ]] && git cat-file -e "${BEFORE}^{commit}" 2> /dev/null && [[ "$(git rev-parse "${BEFORE}")" != "$(git rev-parse HEAD)" ]]
then
    BASE="${BEFORE}"
fi
DIFF="$(git diff --cached --name-status "${BASE}")"

# Files outside pkgs/ that change how every package builds or is tested; any
# other change outside pkgs/ (vendor feeds, bump, merge) builds nothing.
SHARED='^.+\t(default\.nix|util/.+|hack/workflows/(Makefile|arch\.nix)|\.github/workflows/test\.yaml)$'
NPKG="$(grep -E "${SHARED}" <<< "${DIFF:-M\tdefault.nix}" || true)"
if [ ! -z "${NPKG}" ]
then
    nix eval --show-trace --write-to ./attr.json -f ./attr.nix
else
    PKGS="$(sed -En 's|^.+\tpkgs/(.+)/[^/]+$|\1|p' <<< "${DIFF}")"
    PKGS="$(tr '/' '#' <<< "${PKGS}")"
    PKGS="$(sort -r <<< "${PKGS}")"
    PKGS="$(awk '!s0[$0]++ && split($0, a0, "#") && (!s1[a0[1]]++ || a0[2])' <<< "${PKGS}")"

    # Leave out packages marked broken (their downloads are gone).
    nix eval --show-trace --write-to ./all.json -f ./attr.nix
    jq -Rcn --slurpfile all ./all.json '[ inputs | select(. as $p | $all[0] | index($p)) ]' <<< "${PKGS}" > ./attr.json
    rm -f ./all.json
fi
