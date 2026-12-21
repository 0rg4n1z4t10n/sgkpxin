#!/bin/bash
set -ETeux -o 'pipefail'
shopt -s 'inherit_errexit' 2> /dev/null || trap '<<< ${__:=${?#0}} ; ${__:+exit ${__}}' DEBUG

# Merges every bump/* branch (backfill branches included) whose newest test
# run passed but which wasn't merged, for example because its merge job was
# cancelled or lost a race. Merging only needs a passing `warden` check on the
# branch's head commit.
#
# Environment: GH_TOKEN, GITHUB_REPOSITORY, SUMMARY (see bump.sh)

SUMMARY="${SUMMARY:-/dev/null}"
REMOTE="${REMOTE:-origin}"

cd "$(dirname "${BASH_SOURCE[0]}")"

git remote set-head "${REMOTE}" -a

for REF in $(git ls-remote --heads "${REMOTE}" 'bump/*' | cut -f '2')
do
    BRANCH="${REF#refs/heads/}"
    SHA="$(git ls-remote "${REMOTE}" "${REF}" | cut -f '1')"

    # The newest warden check of this commit decides.
    WARDEN="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?check_name=warden&per_page=100" \
        --jq '[.check_runs[] | select(.status == "completed")] | sort_by(.completed_at) | last | .conclusion // ""')"
    BUSY="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?per_page=100" \
        --jq '[.check_runs[] | select(.status != "completed")] | length')"

    if [[ "${BUSY}" != '0' ]]
    then
        continue
    fi

    if [[ "${WARDEN}" != 'success' ]]
    then
        # A build that was cancelled (GitHub drops long-queued jobs, or a newer
        # run replaced it) isn't a failure: test the commit again, at most a
        # few times. A real build failure stays until a new commit fixes it.
        CANCELLED="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?per_page=100" \
            --jq '[.check_runs[] | select((.name | test("\\(")) and .conclusion == "cancelled")] | length')"
        FAILED="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?per_page=100" \
            --jq '[.check_runs[] | select((.name | test("\\(")) and .conclusion == "failure")] | length')"
        RUNS="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?check_name=warden&filter=all&per_page=100" \
            --jq '.total_count')"
        if [[ -n "${WARDEN}" ]] && [[ "${CANCELLED}" != '0' ]] && [[ "${FAILED}" == '0' ]] && [[ "${RUNS}" -lt 4 ]]
        then
            gh workflow run test.yaml --ref "${BRANCH}"
            echo "- \`${BRANCH}\`: builds were cancelled, testing again" >> "${SUMMARY}"
        fi
        continue
    fi

    if REMOTE="${REMOTE}" ./merge.sh "${BRANCH}" "${SHA}"
    then
        echo "- \`${BRANCH}\`: tested, merged" >> "${SUMMARY}"
    else
        echo "- \`${BRANCH}\`: tested, but the merge failed (conflict?)" >> "${SUMMARY}"
    fi
done
