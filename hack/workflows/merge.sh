#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

# Merges a tested `bump/*` branch into the default branch with a real merge
# commit (never squash or rebase: vers.json records the branch's commit
# hashes), pushes it and deletes the branch. An open pull request for the
# branch is marked merged by GitHub on its own. Retries when another merge
# lands first.
#
# Usage: merge.sh <branch> [<tested commit>]
#
# With a commit, merges exactly that commit (the one the tests ran on), even
# if the branch moved on since, and leaves a moved branch in place.

BRANCH="${1}"
SHA="${2:-}"
REMOTE="${REMOTE:-origin}"

case "${BRANCH}" in
    bump/*) ;;
    *) echo "refusing to merge ${BRANCH}: only bump/* branches are merged automatically" >&2; exit 1 ;;
esac

git remote set-head "${REMOTE}" -a
BASE="$(git symbolic-ref --short "refs/remotes/${REMOTE}/HEAD" | cut -d '/' -f '2-')"

for TRY in 1 2 3 4 5 6 7 8 9 10
do
    git fetch "${REMOTE}" "+refs/heads/${BASE}:refs/remotes/${REMOTE}/${BASE}" "+refs/heads/${BRANCH}:refs/remotes/${REMOTE}/${BRANCH}"
    git checkout -B "${BASE}" "refs/remotes/${REMOTE}/${BASE}"

    PR_N="$(gh pr view "${BRANCH}" --json 'number,state' --jq 'select(.state == "OPEN").number' || true)"
    MSG="Merge branch '${BRANCH}'"
    if [[ -n "${PR_N}" ]]
    then
        MSG="Merge pull request #${PR_N} from ${GITHUB_REPOSITORY:-${REMOTE}}/${BRANCH}"
    fi

    git merge --no-ff --no-edit -m "${MSG}" "${SHA:-refs/remotes/${REMOTE}/${BRANCH}}"

    if git push "${REMOTE}" "HEAD:refs/heads/${BASE}"
    then
        if [[ -z "${SHA}" ]] || [[ "$(git rev-parse "refs/remotes/${REMOTE}/${BRANCH}")" == "${SHA}" ]]
        then
            git push "${REMOTE}" --delete "${BRANCH}" || true
        fi
        exit 0
    fi

    sleep "$(( TRY * 5 + RANDOM % 10 ))"
done

echo "could not push the merge of ${BRANCH} to ${BASE}" >&2
exit 1
