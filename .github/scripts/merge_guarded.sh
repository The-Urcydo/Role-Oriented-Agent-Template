#!/usr/bin/env bash
# Merge a pull request only when every condition holds; otherwise print why and exit without merging.
#
# usage: merge_guarded.sh <PR number> <reviewed head sha> <reviewed files file>
#
# The files file has one changed path per line, sorted, exactly as the reviewer saw them:
#   gh api --paginate repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<PR>/files --jq '.[].filename' | sort > reviewed-files.txt
# A file name containing a newline or carriage return cannot be represented that way, so the guard refuses it.
#
# Conditions, in order (each refusal exits 2):
#   1. the PR is open, not a draft, and its head is a branch of this repository;
#   2. its base is main and its head is the reviewed commit;
#   3. its changed-file list equals the reviewed list and has fewer than 3000 entries (GitHub
#      truncates the list there, so a longer one cannot be verified); a file name with a newline
#      or carriage return is refused for the same reason;
#   4. exactly one regular agent-review merge-policy decision and a non-empty sensitive-path list
#      are on trusted main;
#   5. the latest run of every check is completed with success, neutral or skipped, and `ci-gate`
#      on the head is completed success;
#   6. the `agent-review` commit status on exactly that head is success, its description names
#      the tier and the reviewer, and its tier is not below the floor computed from the diff
#      (any sensitive path, deleted file or renamed file, or more than 300 changed lines, is Tier 2;
#      a non-Markdown file or more than 50 changed lines is at least Tier 1). A rename counts as a
#      deletion plus an addition, and a renamed or copied file is judged by its old path as well as
#      its new one. `template/tools/review_tier.py` computes the same tier locally; the tests in
#      tests/test_merge_guard.py check that the two agree;
#   7. mergeable_state is clean (polled while it reads unknown or null).
# Then it merges with a merge commit pinned to the head, with a message ending
# "Delegated-under: ADR-<number>", and verifies two parents, a deleted branch and green main CI.
#
# Exit codes: 0 merged and verified; 2 refused before merging; 1 could not read or call;
#             3 merged but a post-merge verification failed.
#
# Needs gh and jq, and network access for one `git fetch origin main`; the guard reads the decision
# path from that main commit, independent of the PR and local checkout.
# This script never approves, never creates a review or a status, and never touches a secret.

set -uo pipefail
export LC_ALL=C

R="The-Urcydo/Role-Oriented-Agent-Template"
N="${1:-}"
EXPECT="${2:-}"
FILES_EXPECT="${3:-}"
MERGEABLE_POLLS="${MERGEABLE_POLLS:-12}"
MERGEABLE_SLEEP="${MERGEABLE_SLEEP:-10}"
MAIN_CI_POLLS="${MAIN_CI_POLLS:-60}"
MAIN_CI_SLEEP="${MAIN_CI_SLEEP:-10}"
BRANCH_DELETE_POLLS="${BRANCH_DELETE_POLLS:-10}"
BRANCH_DELETE_SLEEP="${BRANCH_DELETE_SLEEP:-3}"

die() { echo "REFUSE: $*" >&2; exit 2; }
fail() { echo "ERROR: $*" >&2; exit 1; }

command -v gh >/dev/null || fail "gh is not installed"
command -v jq >/dev/null || fail "jq is not installed"
[ "$#" -eq 3 ] || die "usage: merge_guarded.sh <PR number> <reviewed head sha> <reviewed files file>"
[ -n "$N" ] && [[ "$N" =~ ^[0-9]+$ ]] || die "usage: merge_guarded.sh <PR number> <reviewed head sha> <reviewed files file>"
[[ "$EXPECT" =~ ^[0-9a-f]{40}$ ]] || die "the reviewed head must be a full 40-character lowercase sha"
[ -n "$FILES_EXPECT" ] && [ -f "$FILES_EXPECT" ] || die "the reviewed files file is missing: ${FILES_EXPECT:-<empty>}"
[[ "$MERGEABLE_POLLS" =~ ^[1-9][0-9]*$ ]] || die "MERGEABLE_POLLS must be a positive integer"
[[ "$MAIN_CI_POLLS" =~ ^[1-9][0-9]*$ ]] || die "MAIN_CI_POLLS must be a positive integer"
[[ "$BRANCH_DELETE_POLLS" =~ ^[1-9][0-9]*$ ]] || die "BRANCH_DELETE_POLLS must be a positive integer"

tmp=$(mktemp -d) || fail "cannot create a temporary directory"
trap 'rm -rf "$tmp"' EXIT
live="$tmp/live"; expected="$tmp/expected"
checks_json="$tmp/checks.json"; status_json="$tmp/status.json"; files_json="$tmp/files.json"
sensitive_paths="$tmp/sensitive-paths.txt"; sensitive_clean="$tmp/sensitive-paths.clean"

# 1. Read the PR, refuse a closed or draft PR at once, and poll only mergeable_state:
# GitHub computes it lazily after main moves.
pr=""; ms="null"; i=0
while :; do
  pr=$(gh api "repos/$R/pulls/$N") || fail "cannot read PR #$N"
  state=$(jq -r '.state // ""' <<<"$pr") || fail "cannot parse the PR"
  draft=$(jq -r '.draft // false' <<<"$pr") || fail "cannot parse the PR"
  [ "$state" = open ] || die "the PR is not open"
  [ "$draft" = false ] || die "the PR is a draft"
  ms=$(jq -r '.mergeable_state // "null"' <<<"$pr") || fail "cannot parse the PR"
  case "$ms" in
    unknown|null|"") ;;
    *) break ;;
  esac
  i=$((i + 1))
  [ "$i" -ge "$MERGEABLE_POLLS" ] && break
  sleep "$MERGEABLE_SLEEP"
done
base=$(jq -r '.base.ref // ""' <<<"$pr")
head=$(jq -r '.head.sha // ""' <<<"$pr")
head_ref=$(jq -r '.head.ref // ""' <<<"$pr")
head_repo=$(jq -r '.head.repo.full_name // ""' <<<"$pr")
head_label=$(jq -r '.head.label // ""' <<<"$pr")
title=$(jq -r '.title // ""' <<<"$pr")
echo "#$N state=$state draft=$draft base=$base head=${head:0:7} mergeable_state=$ms"

[ "$state" = open ] || die "the PR is not open"
[ "$draft" = false ] || die "the PR is a draft"
[ "$(echo "$head_repo" | tr 'A-Z' 'a-z')" = "$(echo "$R" | tr 'A-Z' 'a-z')" ] \
  || die "the head is ${head_repo:-<deleted>}, not a branch of $R; a delegated merge only covers our own branches"
[ "$base" = main ] || die "the base is $base, not main"
[ "$head" = "$EXPECT" ] || die "the head is $head, not the reviewed $EXPECT"

# 2. Changed files: the live list must equal the reviewed list. A newline in a file name would
# split one name into two lines and could forge a match, so refuse it before comparing.
gh api --paginate "repos/$R/pulls/$N/files" > "$files_json" || fail "cannot read the PR files"
bad_names=$(jq -s -r '
  [ .[][] | select((.filename | contains("\n")) or (.filename | contains("\r"))) | .filename ] | length
' "$files_json") || fail "cannot parse the PR files"
[ "$bad_names" = 0 ] \
  || die "a changed file name contains a newline or carriage return, so the file list cannot be compared line by line"
jq -s -r '.[][] | .filename' "$files_json" | sort > "$live" || fail "cannot parse the PR files"
sort "$FILES_EXPECT" > "$expected"
if ! diff -u "$expected" "$live" >/dev/null; then
  echo "--- reviewed files (expected)" >&2; cat "$expected" >&2
  echo "--- live files" >&2; cat "$live" >&2
  die "the changed-file list differs from the reviewed list"
fi
# GitHub stops listing a PR's files at 3000; past that, these two lists can be equal and still incomplete.
awk 'END { exit !(NR < 3000) }' "$live" \
  || die "the PR changes 3000 or more files; GitHub truncates the file list there, so it cannot be reviewed this way"
echo "files: $(wc -l < "$live" | tr -d ' ') reviewed"

# 3. Resolve the active merge-policy record from trusted main. The guard does not parse the record;
# it uses its number for the audit trailer and refuses when the record is missing or ambiguous.
git fetch --quiet origin main >/dev/null 2>&1 || fail "cannot fetch origin/main"
main_sha=$(git rev-parse --verify 'refs/remotes/origin/main^{commit}' 2>/dev/null) \
  || fail "cannot resolve origin/main to a commit"
git ls-tree -z --full-tree "$main_sha" -- docs/decisions/ > "$tmp/decisions" 2>/dev/null \
  || fail "cannot read docs/decisions/ from origin/main"

policy_record_pattern='^docs/decisions/([0-9]{4})-agent-review-replaces-owner-approval\.md$'
policy_record_count=0
policy_record_number=""
policy_record_metadata=""
while IFS= read -r -d '' entry; do
  path=${entry#*$'\t'}
  if [[ "$path" =~ $policy_record_pattern ]]; then
    policy_record_count=$((policy_record_count + 1))
    policy_record_number=${BASH_REMATCH[1]}
    policy_record_metadata=${entry%%$'\t'*}
  fi
done < "$tmp/decisions"
[ "$policy_record_count" -eq 1 ] \
  || die "expected one agent-review merge-policy decision in docs/decisions/ from origin/main, found $policy_record_count"
case "$policy_record_metadata" in
  '100644 blob '*|'100755 blob '*) ;;
  *) die "the agent-review merge-policy decision in docs/decisions/ from origin/main must be a regular file" ;;
esac
ADR="ADR-$policy_record_number"
echo "policy: $ADR"

# The sensitive-path list comes from the same trusted main commit. The review-tier tool
# (template/tools/review_tier.py) reads the same file in this repository, with the same pattern
# rules; keeping one list avoids the guard and the tool disagreeing about what is sensitive.
git show "$main_sha:.github/sensitive-paths.txt" > "$sensitive_paths" 2>/dev/null \
  || fail "cannot read .github/sensitive-paths.txt from origin/main"
sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$sensitive_paths" \
  | sed '/^$/d' > "$sensitive_clean" || fail "cannot parse .github/sensitive-paths.txt"
[ -s "$sensitive_clean" ] || die "the sensitive-path list on origin/main is empty"

# Compute the minimum tier from the live changed-file list. A removed or renamed file counts as
# sensitive even when its path is not listed (a rename is a deletion plus an addition), and a file
# is judged by both its old and its new path.
# Patterns: a name without "*" ending in "/" is a prefix, any other name without "*" is an exact
# path; with "*", "*" matches within one path segment and "**" crosses directories; a glob that
# ends in "/" is a prefix too. Every regex metacharacter other than the stars is literal. The
# "**" part is [\s\S]* rather than ".*" so it crosses a newline without a regex flag (jq's "s"
# flag does not make "." match one; "m" and "p" do).
tier_floor_info=$(jq -s -r --rawfile sensitive "$sensitive_clean" '
  def matches($pattern; $path):
    if ($pattern | contains("*")) then
      ($pattern
        | gsub("(?<c>[\\\\.^$+?()\\[\\]{}|])"; "\\" + .c)
        | gsub("\\*\\*"; "__DOUBLESTAR__")
        | gsub("\\*"; "[^/]*")
        | gsub("__DOUBLESTAR__"; "[\\s\\S]*")) as $re
      | ($re + (if ($pattern | endswith("/")) then "[\\s\\S]*" else "" end)) as $full
      | ($path | test("^" + $full + "$"))
    elif ($pattern | endswith("/")) then ($path | startswith($pattern))
    else $path == $pattern end;
  ($sensitive | split("\n") | map(select(length > 0))) as $prefixes
  | [ .[][] ] as $files
  | ($files | map((.additions // 0) + (.deletions // 0)) | add // 0) as $lines
  | ($files | map(
        select(
          ((.status // "") == "removed" or (.status // "") == "renamed")
          or ((.filename // "") as $f | any($prefixes[]; matches(.; $f)))
          or ((.previous_filename // "") as $f | any($prefixes[]; matches(.; $f)))
        )
      ) | length) as $sensitive_hits
  | ($files | map(
        select(
          (((.filename // "") | endswith(".md")) | not)
          or ((.previous_filename // "") as $f | ($f | length) > 0 and (($f | endswith(".md")) | not))
        )
      ) | length) as $non_markdown
  | "\(if $sensitive_hits > 0 or $lines > 300 then 2 elif $lines > 50 or $non_markdown > 0 then 1 else 0 end)\t\($lines)\t\($sensitive_hits)\t\($non_markdown)"
' "$files_json") || fail "cannot compute the review tier floor"
IFS=$'\t' read -r tier_floor changed_lines sensitive_hits non_markdown <<< "$tier_floor_info"
[[ "$tier_floor" =~ ^[012]$ ]] || fail "cannot compute the review tier floor"
echo "tier floor: $tier_floor ($changed_lines changed lines, $sensitive_hits sensitive file(s), $non_markdown non-markdown file(s))"

# 4. The latest run of every check must be completed and green, neutral or skipped. Grouping by
# name and app ignores an older failed run of a check that was re-run green.
gh api --paginate "repos/$R/commits/$head/check-runs" > "$checks_json" || fail "cannot read the check runs"
bad=$(jq -s -r '
  [ .[] | (.check_runs // [])[] ]
  | group_by([.name, (.app.id // 0)])
  | map(sort_by(.id) | last)
  | map(select(.status != "completed"
               or (.conclusion != "success" and .conclusion != "neutral" and .conclusion != "skipped")))
  | length
' "$checks_json") || fail "cannot parse the check runs"
echo "checks not green: $bad"
[ "$bad" = 0 ] || die "the latest run of a check is not completed green, neutral or skipped"

# `ci-gate` is the required check the ruleset binds to the GitHub Actions app.
ci_gate=$(jq -s -r '
  [ .[] | (.check_runs // [])[] | select(.name == "ci-gate" and (.app.id // 0) == 15368) ]
  | sort_by(.id) | last
  | if . == null then "none" else "\(.status) \(.conclusion)" end
' "$checks_json") || fail "cannot parse the check runs"
echo "head ci-gate: $ci_gate"
[ "$ci_gate" = "completed success" ] || die "ci-gate on the head is $ci_gate, not completed success"

# 5. The reviewer's commit status on exactly this head. Combined status returns the latest status
# per context; selecting by id keeps the newest if GitHub ever returns more than one.
gh api "repos/$R/commits/$head/status?per_page=100" > "$status_json" || fail "cannot read the commit statuses"
review_state=$(jq -r '
  [ (.statuses // [])[] | select(.context == "agent-review") ]
  | if length == 0 then "" else (sort_by(.id) | last | .state // "") end
' "$status_json") || fail "cannot parse the commit statuses"
review_description=$(jq -r '
  [ (.statuses // [])[] | select(.context == "agent-review") ]
  | if length == 0 then "" else (sort_by(.id) | last | .description // "") end
' "$status_json") || fail "cannot parse the commit statuses"
[ "$review_state" = success ] \
  || die "the agent-review status on the head is ${review_state:-missing}, not success"
[ -n "$review_description" ] \
  || die "the agent-review status has no description; it must name the reviewer vendor/model and tier"
review_lc=$(printf '%s' "$review_description" | tr 'A-Z' 'a-z')
if [[ "$review_lc" =~ (^|[^0-9])tier=([012])([^0-9]|$) ]]; then
  review_tier=${BASH_REMATCH[2]}
else
  die "the agent-review description does not name tier=0, tier=1 or tier=2"
fi
grep -Eq 'reviewer=[^[:space:]]+' <<<"$review_lc" \
  || die "the agent-review description does not name reviewer=<vendor>/<model>"
[ "$review_tier" -ge "$tier_floor" ] \
  || die "the agent-review tier $review_tier is below the computed floor $tier_floor ($changed_lines changed lines, $sensitive_hits sensitive file(s))"
echo "agent-review: $review_description"

# 6. mergeable_state, from the final PR read.
[ "$ms" = clean ] || die "mergeable_state is $ms, not clean"

# 7. Merge, pinned to the head, with the audit trailer.
[ -n "$head_label" ] || head_label="${R%%/*}:$head_ref"
head_label=${head_label/:/\/}
commit_title="Merge pull request #$N from $head_label"
msg=$(printf '%s\n\nDelegated-under: %s' "$title" "$ADR")
merge=$(gh api -X PUT "repos/$R/pulls/$N/merge" \
  -f merge_method=merge -f sha="$head" -f commit_title="$commit_title" -f commit_message="$msg") || fail "the merge call failed"
jq -e 'type == "object" and (.merged | type == "boolean")' <<<"$merge" >/dev/null 2>&1 \
  || fail "cannot parse the merge response; read the PR before retrying"
merged=$(jq -r '.merged // false' <<<"$merge")
merge_sha=$(jq -r '.sha // ""' <<<"$merge")
[ "$merged" = true ] || die "GitHub did not merge: $(jq -r '.message // "no message"' <<<"$merge")"
[ -n "$merge_sha" ] || { echo "ERROR: the merge response has no sha" >&2; exit 3; }
echo "merged as $merge_sha"

# 8. Post-merge: two parents, branch deleted, main CI green.
parents=$(gh api "repos/$R/commits/$merge_sha" | jq -r '.parents | length') \
  || fail "cannot read the merge commit"
[ "$parents" = 2 ] || { echo "ERROR: the merge commit has $parents parents, not 2" >&2; exit 3; }
echo "merge commit parents: 2"
# Branch names may contain `%` or `#`; encode them so the ref URL cannot be truncated at a fragment.
head_ref_url=${head_ref//%/%25}
head_ref_url=${head_ref_url//#/%23}
# GitHub deletes merged branches asynchronously, so a 404 on the first probe can be a false failure.
ref_err=""
branch_exists=0
for i in $(seq 1 "$BRANCH_DELETE_POLLS"); do
  if ref_err=$(gh api "repos/$R/git/ref/heads/$head_ref_url" 2>&1 >/dev/null); then
    branch_exists=1
  else
    branch_exists=0
  fi
  if [ "$branch_exists" -eq 0 ] && [ "$ref_err" = 'gh: Not Found (HTTP 404)' ]; then break; fi
  [ "$i" -lt "$BRANCH_DELETE_POLLS" ] && sleep "$BRANCH_DELETE_SLEEP"
done
if [ "$branch_exists" -eq 1 ]; then
  echo "ERROR: the branch $head_ref still exists" >&2; exit 3
fi
if [ "$ref_err" = 'gh: Not Found (HTTP 404)' ]; then
  echo "branch deleted: $head_ref"
else
  echo "ERROR: cannot verify the branch was deleted: $ref_err" >&2; exit 3
fi

main_status=""
for i in $(seq 1 "$MAIN_CI_POLLS"); do
  main_status=$(gh api --paginate "repos/$R/commits/$merge_sha/check-runs" \
    | jq -s -r '[ .[] | (.check_runs // [])[] | select(.name == "ci-gate" and (.app.id // 0) == 15368) ]
                | sort_by(.id) | last
                | if . == null then "none" else "\(.status) \(.conclusion)" end') \
    || fail "cannot read main CI"
  echo "main ci-gate: $main_status"
  case "$main_status" in
    "completed success") break ;;
    "completed "*) echo "ERROR: main ci-gate is $main_status" >&2; exit 3 ;;
  esac
  [ "$i" -lt "$MAIN_CI_POLLS" ] && sleep "$MAIN_CI_SLEEP"
done
[ "$main_status" = "completed success" ] || { echo "ERROR: main ci-gate did not finish green" >&2; exit 3; }

echo "DONE: #$N merged as $merge_sha, branch deleted, main ci-gate green"
