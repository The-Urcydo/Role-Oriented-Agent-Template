#!/usr/bin/env bash
# Wait for the `test` workflow run of one pushed commit and report its `ci-gate` result.
# Agents use this instead of a local full-suite run: the full suite runs in CI on the draft PR.
#
#   .github/scripts/ci_result.sh [<commit>]     # default: HEAD, which must equal its pushed branch head
#
# Exit codes: 0 ci-gate passed; 1 ci-gate failed (failing tests, log tail and run URL printed);
# 2 the run was cancelled (usually superseded by a newer push: check the newest head instead);
# 3 no run to read (not pushed, no open pull request, timed out) or a usage error.
# Do not use `gh pr checks --watch`: it also waits for `agent-review`, which a builder never posts.
#
# Environment: CI_RESULT_TIMEOUT (seconds to wait, default 2700), CI_RESULT_POLL (default 30),
# CI_RESULT_LOG_LINES (log lines to print per failed job, default 40).
set -euo pipefail

WORKFLOW=test.yml
GATE=ci-gate
timeout=${CI_RESULT_TIMEOUT:-2700}
poll=${CI_RESULT_POLL:-30}
log_lines=${CI_RESULT_LOG_LINES:-40}

die() { echo "ci_result: $1" >&2; exit "${2:-3}"; }

[ $# -le 1 ] || die "usage: $0 [<commit>]"
command -v gh >/dev/null || die "gh is not installed"
command -v jq >/dev/null || die "jq is not installed"
sha=$(git rev-parse --verify --quiet "${1:-HEAD}^{commit}") || die "not a commit: ${1:-HEAD}"

if [ $# -eq 0 ]; then
  branch=$(git symbolic-ref --quiet --short HEAD) || die "HEAD is detached: pass the commit to check"
  remote=$(git ls-remote --heads origin "refs/heads/$branch" | cut -f1)
  [ -n "$remote" ] || die "branch $branch is not on origin: push it and open a draft pull request"
  [ "$remote" = "$sha" ] || die "HEAD $sha is not the pushed head of $branch ($remote): push first"
fi

deadline=$(( $(date +%s) + timeout ))
run=""
while :; do
  # The newest run of the workflow for this exact commit (a pull_request run, or a push run on main).
  run=$(gh run list --workflow "$WORKFLOW" --commit "$sha" --limit 20 \
          --json databaseId,createdAt --jq 'sort_by([.createdAt, .databaseId]) | last | .databaseId // empty')
  [ -n "$run" ] && break
  [ "$(date +%s)" -lt "$deadline" ] || die "no $WORKFLOW run for $sha: is there an open pull request for the branch?"
  sleep "$poll"
done

url=$(gh run view "$run" --json url --jq .url)
echo "ci_result: run $run for $sha: $url"
while :; do
  status=$(gh run view "$run" --json status --jq .status)
  [ "$status" = completed ] && break
  [ "$(date +%s)" -lt "$deadline" ] || die "timed out after ${timeout}s; run $run is still $status: $url"
  sleep "$poll"
done

jobs=$(gh run view "$run" --json conclusion,jobs)
conclusion=$(jq -r .conclusion <<<"$jobs")
gate=$(jq -r --arg g "$GATE" '[.jobs[] | select(.name == $g) | .conclusion] | last // "missing"' <<<"$jobs")
failed=$(jq -r --arg g "$GATE" '.jobs[] | select(.name != $g and .conclusion != "success" and .conclusion != "skipped")
                                 | "  \(.name): \(.conclusion)  \(.url)"' <<<"$jobs")

if [ "$gate" = success ]; then
  echo "PASS: $GATE succeeded for $sha"
  [ -z "$failed" ] || printf 'note: informational jobs that did not succeed:\n%s\n' "$failed"
  exit 0
fi
if [ "$conclusion" = cancelled ]; then
  echo "CANCELLED: run $run was cancelled (a newer push supersedes it?). Check the newest head: $url"
  exit 2
fi

echo "FAIL: $GATE is $gate for $sha"
[ -z "$failed" ] || printf 'jobs that did not succeed:\n%s\n' "$failed"
log=$(gh run view "$run" --log-failed 2>/dev/null || true)
tests=$(grep -oE '(FAILED|ERROR) tests/[^ ]+' <<<"$log" | sort -u || true)
[ -z "$tests" ] || printf 'failing tests:\n%s\n' "$tests"
if [ -n "$log" ]; then
  # Per failed job (not ci-gate): pytest's short summary if there is one, else the last lines before cleanup.
  awk -F'\t' -v n="$log_lines" -v gate="$GATE" '
    $1 == gate { next }
    { job = $1; text = $0; sub(/^[^\t]*\t[^\t]*\t/, "", text); sub(/^\xef\xbb\xbf/, "", text)
      sub(/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+Z /, "", text)
      if (!(job in count)) order[++jobs] = job
      lines[job, ++count[job]] = text
      if (text ~ /short test summary info/) summary[job] = count[job]
      if (text ~ /^Post job cleanup/ && !(job in cleanup)) cleanup[job] = count[job] }
    END { for (j = 1; j <= jobs; j++) { k = order[j]; last = (k in cleanup) ? cleanup[k] - 1 : count[k]
            first = (k in summary) ? summary[k] : last - n + 1; if (first < 1) first = 1
            if (last - first + 1 > n) last = first + n - 1
            print "--- " k; for (i = first; i <= last; i++) print lines[k, i] } }' <<<"$log"
fi
echo "A known flake (a timeout, or one leg only)? Re-run once with: gh run rerun $run --failed; then run this script again."
echo "run: $url"
exit 1
