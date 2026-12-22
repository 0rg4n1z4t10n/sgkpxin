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

MAX_RUNS="${MAX_RUNS:-8}"
# A full master build has ~50 arm64 builds; GitHub starts only a few per try.
MAX_MASTER_RUNS="${MAX_MASTER_RUNS:-40}"

cd "$(dirname "${BASH_SOURCE[0]}")"

# macOS arm64 runners are often all taken for hours, and GitHub then cancels
# the queued job. Each new try alternates between the two arm64 images.
runner() {
    if (( ${1} % 2 ))
    then
        echo 'macos-15'
    else
        echo 'macos-26'
    fi
}

git remote set-head "${REMOTE}" -a

for REF in $(git ls-remote --heads "${REMOTE}" 'bump/*' | cut -f '2')
do
    BRANCH="${REF#refs/heads/}"
    SHA="$(git ls-remote "${REMOTE}" "${REF}" | cut -f '1')"

    # The newest warden check of this commit decides.
    WARDEN="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?check_name=warden&per_page=100" \
        --jq '[.check_runs[] | select(.status == "completed")] | sort_by(.completed_at) | last | .conclusion // ""')"
    BUSY="$(gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?per_page=100" \
        --jq '[.check_runs[] | select(.status != "completed" and (.name | startswith("sweep") | not))] | length')"

    # The sweep that is running now counts as one of the branch's checks when
    # it was started by that branch's own test run, so it is left out.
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
        # A commit that was never tested (pushed by hand, say) is tested too.
        if { [[ -n "${WARDEN}" ]] && [[ "${CANCELLED}" != '0' ]] && [[ "${FAILED}" == '0' ]] && [[ "${RUNS}" -lt "${MAX_RUNS}" ]]; } || [[ "${RUNS}" == '0' ]]
        then
            # Branches made before test.yaml took a runner input get none.
            if git show "refs/remotes/${REMOTE}/${BRANCH}:.github/workflows/test.yaml" | grep -q '^      runner:$'
            then
                gh workflow run test.yaml --ref "${BRANCH}" -f runner="$(runner "${RUNS}")"
            else
                gh workflow run test.yaml --ref "${BRANCH}"
            fi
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

# master: a full test run (after a push that changes shared files) whose builds
# were cancelled gets those builds tested again, per arch, until each one has
# run. Merges after that push only add packages that were tested on their own
# branch, so the newest result of each build since that push counts.
FULL="$(git log --first-parent -1 --format='%H' "refs/remotes/${REMOTE}/master" -- \
    ':/default.nix' ':/util' ':/hack/workflows/Makefile' ':/hack/workflows/arch.nix')"
ALL="$(mktemp)"
for SHA in $(git rev-list --first-parent "${FULL}^..refs/remotes/${REMOTE}/master")
do
    PAGE=1
    while :
    do
        gh api "repos/${GITHUB_REPOSITORY}/commits/${SHA}/check-runs?per_page=100&filter=all&page=${PAGE}" --jq '.check_runs[]' > "${ALL}.page"
        cat "${ALL}.page" >> "${ALL}"
        if [[ "$(jq -s 'length' "${ALL}.page")" -lt 100 ]]
        then
            break
        fi
        PAGE=$(( PAGE + 1 ))
    done
done
rm -f "${ALL}.page"
LATEST="$(mktemp)"
jq -s 'group_by(.name) | map(sort_by(.started_at // "") | last) | .[]' "${ALL}" > "${LATEST}"
# Builds that failed once only (a runner can fail for reasons of its own) are
# tested once more; a second failure stands.
ONCE="$(jq -sc '[group_by(.name)[] | select((.[0].name | test(" \\(")) and ([.[] | select(.conclusion == "failure")] | length) == 1) | .[0].name]' "${ALL}")"
RUNS="$(jq -s '[.[] | select(.name == "matrix")] | length' "${ALL}")"
rm -f "${ALL}"

BUSY="$(jq -s '[.[] | select(.status != "completed" and (.name | startswith("sweep") | not))] | length' "${LATEST}")"
if [[ "${BUSY}" == '0' ]] && [[ "${RUNS}" != '0' ]]
then
    FAILED="$(jq -sr --argjson once "${ONCE}" '[.[] | select((.name | test(" \\(")) and .conclusion == "failure" and (.name | IN($once[]) | not)) | .name] | join(", ")' "${LATEST}")"
    if [[ -n "${FAILED}" ]]
    then
        echo "- \`master\`: failed to build: ${FAILED}" >> "${SUMMARY}"
    fi
    for ARCH in $(jq -sr '[.[] | select(.name | test(" \\(")) | .name | capture(" \\((?<a>[^)]+)\\)$").a] | unique | .[]' "${LATEST}")
    do
        ATTR="$(jq -sc --arg arch "${ARCH}" --argjson once "${ONCE}" '[.[] | select(.conclusion == "cancelled" or (.conclusion == "failure" and (.name | IN($once[])))) | .name | select(endswith(" (" + $arch + ")")) | rtrimstr(" (" + $arch + ")")]' "${LATEST}")"
        if [[ "${ATTR}" != '[]' ]] && [[ "${RUNS}" -lt "${MAX_MASTER_RUNS}" ]]
        then
            gh workflow run test.yaml --ref master -f attr="${ATTR}" -f arch="[\"${ARCH}\"]" -f runner="$(runner "${RUNS}")"
            echo "- \`master\`: $(jq 'length' <<< "${ATTR}") ${ARCH} builds were cancelled or failed once, testing them again" >> "${SUMMARY}"
        fi
    done
    if [[ -z "${FAILED}" ]] && [[ "$(jq -s '[.[] | select((.name | test(" \\(")) and .conclusion != "success" and .conclusion != "skipped")] | length' "${LATEST}")" == '0' ]]
    then
        echo "- \`master\`: every build passed" >> "${SUMMARY}"
    fi
fi
rm -f "${LATEST}"
