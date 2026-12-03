# GitHub specifics for merge-work

Read this when the project is on GitHub. Nothing here is required elsewhere. `gh api` (REST) works where `gh pr` subcommands (GraphQL) are blocked. Replace `<o>/<r>` with owner and repo, and `<n>` with the PR number.

## Commands

- Files the PR changes, to read (never to make the reviewed-files manifest from): `gh api --paginate repos/<o>/<r>/pulls/<n>/files --jq '.[].filename'`
- State, base, head, origin and mergeability: `gh api repos/<o>/<r>/pulls/<n> --jq '{state, draft, base: .base.ref, head: .head.sha, fork: ((.head.repo.full_name // "") != .base.repo.full_name), mergeable_state}'`. `clean` can merge; `behind`, `blocked`, `dirty` and `unstable` cannot yet. `fork: true` means a pull request from a fork.
- Checks on that head commit: `gh api --paginate repos/<o>/<r>/commits/<sha>/check-runs --jq '.check_runs[] | [.name, .status, .conclusion] | @tsv'`, and commit statuses, every page, newest first: `gh api --paginate repos/<o>/<r>/commits/<sha>/statuses --jq '.[] | [.context, .state, .description] | @tsv'`. The `<sha>` must be the PR's current head. Read every page: a page that fails to load makes the read fail, never pass.
- Record the owner's grant on the PR (policy `owner`): `gh api repos/<o>/<r>/issues/<n>/comments -F body=@file`
- Merge commit, under `agent` only when the default branch has no `tools/merge_guarded.py`, under `owner` after the grant: `gh api -X PUT repos/<o>/<r>/pulls/<n>/merge -f merge_method=merge -f sha=<head sha>`. With `sha` set to the head you checked, GitHub refuses the merge if the branch moved after your checks.

## Check origin before reading the policy

`merge-work` reads the merge policy from one captured commit. On GitHub, run this with `bash` from your clone: it fetches the default branch once, takes the commit actually fetched (`FETCH_HEAD`, not the tracking ref, which a narrow fetch can leave stale), stops before reading anything if GitHub reports another commit, and only then prints the policy line and whether the guard is there, both read by that exact sha. Every failure exits 1:

```bash
# merge-policy check: set REPO (owner/repo) and DEFAULT (the default branch) first.
set -euo pipefail
die() { echo "ERROR: $*" >&2; exit 1; }
git fetch --quiet origin "refs/heads/$DEFAULT" || die "cannot fetch $DEFAULT from origin"
sha=$(git rev-parse --verify 'FETCH_HEAD^{commit}') || die "cannot resolve the fetched commit"
github=$(gh api "repos/$REPO/git/ref/heads/$DEFAULT" --jq .object.sha) || die "cannot read $DEFAULT on $REPO"
[ "$sha" = "$github" ] || die "origin's $DEFAULT is $sha, but $REPO reports $github: stop"
git show "$sha:.copier-answers.yml" | grep '^merge_policy:' || die "no merge_policy line at $sha"
listing=$(git ls-tree --name-only "$sha" -- tools/merge_guarded.py) || die "cannot look up the guard at $sha"
if [ -n "$listing" ]; then echo "guard: present at $sha"; else echo "guard: absent at $sha"; fi
```

If it stops on the comparison, `origin` is another repository, an unsynchronized fork or out of date: stop (step 7). A synchronized fork passes this check, because it compares commits: the repository you act on is the one `gh repo view` names.

## The gate under policy `agent`

Right before step 8, read the live pull request and the head's checks and statuses with the commands above. Merge only if all of this holds:

- the PR is open, not a draft, its base is the default branch, `fork` is `false` and `mergeable_state` is `clean`;
- `head` is the commit the reviewer reviewed, and the changed files are the ones it saw;
- every check run is completed with `success`, `neutral` or `skipped`;
- the `agent-review` status on that head is `success`, its description names a tier (`tier=<n>`) and a reviewer, and the tier is not below the floor from `python3 tools/review_tier.py --base origin/main`.

Anything else: stop (step 7). Under `agent`, when the default branch has `tools/merge_guarded.py`, the merge-guard recipe below is the only merge route, never the merge command above. Only without the guard, merge with the pinned merge commit above, and read the pull request again to see that it merged.

## Policy `owner`

After the owner's grant and steps 2 to 6, merge with the pinned merge commit above. Running the merge-guard recipe with `OWNER_GRANTED=1` is an optional extra machine check: the guard refuses under a trusted `owner` policy unless it is told the grant exists, and it cannot check the grant itself.

## The merge guard

With the `github` module the project has `tools/merge_guarded.py`. It checks the gate above from GitHub itself, plus `check` completed `success`, and reads `merge_policy` and the sensitive-path list from the default branch's head commit, never from the pull request or your checkout. Right before the merge it reads the default branch and the pull request again. Then it merges with a merge commit pinned to the head, ending the message with `Merged-under: merge_policy=<policy>`, and verifies the result.

The default branch decides whether the project has the guard, never the item branch: a pull request that adds, edits or removes it does not change how it is merged. Run the guard only through the recipe below, and take the recipe itself from the verified default-branch commit, never from the item branch's copy of this file. This bootstrap does that. It is the one part you do not take from the trusted commit, so it is kept short enough to read before you run it: it resolves the repository and the default branch with `gh`, fetches, requires `origin/<default>` to be the commit GitHub reports, reads this file at that commit into a private folder, requires exactly one complete recipe block (opened with a bash fence, holding at least one command, closed), runs it with `bash`, passing the verified sha as `BOOT_SHA` so the recipe refuses if the default branch moved since, and exits with the recipe's code. Every failure exits 1. Set `PR`, `HEAD_SHA` and `REVIEWED_FILES` as the recipe below says, then run the bootstrap with `bash` from your clone:

```bash
# merge-guard bootstrap: read it, then run it with bash from your clone.
set -euo pipefail
die() { echo "ERROR: $*" >&2; exit 1; }
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner) || die "cannot read the repository"
default=$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name) || die "cannot read the default branch"
[ -n "$repo" ] && [ -n "$default" ] || die "gh repo view named no repository or default branch"
remote=$(gh api "repos/$repo/git/ref/heads/$default" --jq .object.sha) || die "cannot read $default on $repo"
git fetch --quiet origin "refs/heads/$default" || die "cannot fetch $default from origin"
base=$(git rev-parse --verify 'FETCH_HEAD^{commit}') || die "cannot resolve the fetched commit"
[ "$base" = "$remote" ] || die "origin's $default is $base, but $default on $repo is $remote"
boot=$(mktemp -d "${TMPDIR:-/tmp}/merge-guard-boot.XXXXXX") || die "cannot create a private folder"
trap 'rm -rf "$boot"' EXIT
git show "$base:agents/skills/merge-work/references/github.md" > "$boot/github.md" || die "cannot read the recipe at $base"
count=$(grep -c '^# merge-guard recipe:' "$boot/github.md") || count=0
[ "$count" = 1 ] || die "the reference at $base holds $count recipe blocks, not 1"
awk 'prev == "```bash" && /^# merge-guard recipe:/ { on = 1 } on && /^```$/ { closed = 1; exit }
  on && !/^[[:space:]]*(#|$)/ { commands++ } on { print } { prev = $0 } END { exit !(closed && commands) }' \
  "$boot/github.md" > "$boot/recipe.sh" || die "the recipe at $base is not a closed bash block with commands"
rc=0
BOOT_SHA="$base" bash "$boot/recipe.sh" || rc=$?
exit "$rc"
```

The recipe checks again that the fetched `origin/<default>` is the default-branch head that GitHub reports for the target repository (a synchronized fork passes, because commits are compared), makes a fresh private folder, checks out that commit there, copies in the reviewer's manifest, runs the guard with `python3 -I -B` (no `PYTHONPATH`, user site or current folder; no bytecode writes), removes the folder and exits with the guard's own exit code. The Python installation and its system site are trusted prerequisites. The target repository is the one `gh repo view` names: if your clone has a fork as a remote, set it first with `gh repo set-default <owner>/<repo>`; pointed at a fork, the recipe reads, checks and merges in that fork only. Set `PR`, `HEAD_SHA` (the head the reviewer reviewed) and `REVIEWED_FILES`, the manifest the reviewer recorded at review time (`orchestrate-work`'s `references/review-tiers.md`); never generate it at merge time. Under `owner`, after the grant, also set `OWNER_GRANTED=1`. The bootstrap above runs it:

```bash
# merge-guard recipe: set PR, HEAD_SHA, REVIEWED_FILES (and OWNER_GRANTED=1 under owner, after the grant).
# Every setup failure exits 1; exit 4 means only that the default branch has no guard.
set -euo pipefail
trap 'echo "ERROR: a setup step failed" >&2; exit 1' ERR
die() { echo "ERROR: $*" >&2; exit 1; }
[ -n "${PR:-}" ] || die "set PR to the pull request number"
[ -n "${HEAD_SHA:-}" ] || die "set HEAD_SHA to the reviewed head sha"
[ -n "${REVIEWED_FILES:-}" ] || die "set REVIEWED_FILES to the manifest the reviewer recorded at review time"
[ -f "$REVIEWED_FILES" ] || die "the reviewed-files manifest $REVIEWED_FILES does not exist"
[ -n "${BOOT_SHA:-}" ] || die "run the recipe through the bootstrap above (BOOT_SHA is unset)"
case "${OWNER_GRANTED:-}" in
  "" | 0) grant="" ;;
  1) grant="--owner-granted" ;;
  *) die "OWNER_GRANTED must be 1 (the owner granted this merge), 0 or unset" ;;
esac
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner) || die "cannot read the repository"
default=$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name) || die "cannot read the default branch"
[ -n "$repo" ] && [ -n "$default" ] || die "gh repo view named no repository or default branch"
remote=$(gh api "repos/$repo/git/ref/heads/$default" --jq .object.sha) || die "cannot read $default on $repo"
git fetch --quiet origin "refs/heads/$default" || die "cannot fetch $default from origin"
base=$(git rev-parse --verify 'FETCH_HEAD^{commit}') || die "cannot resolve the fetched commit"
[ "$base" = "$remote" ] || die "origin's $default is $base, but $default on $repo is $remote: origin does not hold that commit, or it moved; fix origin and run again"
[ "$base" = "$BOOT_SHA" ] || die "the default branch moved from $BOOT_SHA to $base after the bootstrap read this recipe; rerun"
if git cat-file -e "$base:tools/merge_guarded.py" 2>/dev/null; then
  :
elif listing=$(git ls-tree --name-only "$base" -- tools/merge_guarded.py) && [ -z "$listing" ]; then
  echo "NO-GUARD: origin/$default has no tools/merge_guarded.py; merge through merge-work instead" >&2
  exit 4
else
  die "cannot look up tools/merge_guarded.py at origin/$default"
fi
dir=$(mktemp -d "${TMPDIR:-/tmp}/merge-guard.XXXXXX") || die "cannot create a private folder"
cleanup() { git worktree remove --force "$dir/tree" >/dev/null 2>&1 || true; rm -rf "$dir"; }
trap cleanup EXIT
git worktree add --quiet --detach "$dir/tree" "$base" || die "cannot check out $base"
cp "$REVIEWED_FILES" "$dir/reviewed-files.txt" || die "cannot copy the manifest"
trap - ERR
rc=0
(cd "$dir/tree" && python3 -I -B tools/merge_guarded.py $grant "$PR" "$HEAD_SHA" "$dir/reviewed-files.txt") || rc=$?
case "$rc" in
  0 | 1 | 2 | 3) ;;
  *) echo "ERROR: the guard ended with code $rc; treat it as exit 3 and check the pull request by hand" >&2; rc=3 ;;
esac
trap - EXIT
cleanup
exit "$rc"
```

- Exit 0: merged; the PR reads merged into the default branch, the merge commit has two parents, the branch is deleted and `check` is green on the merge commit.
- Exit 2: refused, nothing merged; the `REFUSE:` line says why: stop (step 7). If it says something moved during the checks, run the recipe again.
- Exit 1: a setup step of the recipe failed (the guard did not run), or the guard's read or call failed before the merge; read the pull request before retrying, because a failed merge call may still have merged. A `gh` that wants a login exits 4 itself; the recipe reports that as 1.
- Exit 3: the merge call went through, but a check after it failed or a response was unexpected. Do not retry: check the branch and the default branch's CI by hand and tell the owner. The recipe also reports any exit code the guard never uses as 3.
- Exit 4: only when the default branch's tree has no `tools/merge_guarded.py`: under `agent`, merge through `merge-work` as without the `github` module.
- Prerequisites: the guard refuses before it merges when the default branch is not `main` (the shipped workflow runs push CI only there), and when **Automatically delete head branches** is off and the token can read that setting. It cannot see a hidden deletion setting or a disabled or edited push workflow: those show up only after the merge, as exit 3 (`docs/dev/how-to/protect-the-repo.md`).
- Source consistency check: the guard compares its own file, `review_tier.py` and `_lib.py` with the default branch's head and refuses if they differ. It runs after Python imported them, so it detects a run from the wrong checkout; the fresh checkout of the trusted commit and `-I` are what keep a pull request's code out.
- It never approves, never posts a status and never reads a secret. It cannot tell who posted `agent-review`, and it cannot see the owner's grant.

## Make the gate real (for the owner)

`merge-work` is instructions, and an agent can be wrong or manipulated. These settings make the repo refuse a bad merge whatever an agent does. `docs/dev/how-to/protect-the-repo.md` applies the first one.

1. Protect the default branch: require a pull request and the `check` status. Under policy `agent`, also require the `agent-review` status.
2. Under policy `owner` with a second account that can approve: require an approval and review from code owners. Put the handles in `.github/CODEOWNERS` and uncomment its lines; the `*` line covers `tools/`, `.github/`, `agents/` and `AGENTS.md`. Dismiss stale approvals when new commits are pushed.
3. Require branches to be up to date, or use a merge queue. With a queue, add `merge_group:` next to `pull_request:` in `.github/workflows/check.yml`; without it the required check never reports and merges stall.
4. Allow merge commits only, if that is the project's rule.
5. Give no agent token admin or bypass rights.
6. Under policy `agent`, GitHub cannot prove who posted `agent-review`: any token that can write commit statuses can post it, for its own change too. The description is the audit record; read it, and compare it with the reviewer's own report.
