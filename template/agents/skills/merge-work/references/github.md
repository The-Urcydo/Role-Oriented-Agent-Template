# GitHub specifics for merge-work

Read this when the project is on GitHub. Nothing here is required elsewhere. `gh api` (REST) works where `gh pr` subcommands (GraphQL) are blocked. Replace `<o>/<r>` with owner and repo, and `<n>` with the PR number.

## Commands

- Files the PR changes: `gh api repos/<o>/<r>/pulls/<n>/files --jq '.[].filename'`
- State, base, head, origin and mergeability: `gh api repos/<o>/<r>/pulls/<n> --jq '{state, draft, base: .base.ref, head: .head.sha, fork: ((.head.repo.full_name // "") != .base.repo.full_name), mergeable_state}'`. `clean` can merge; `behind`, `blocked`, `dirty` and `unstable` cannot yet. `fork: true` means a pull request from a fork.
- Checks on that head commit: `gh api repos/<o>/<r>/commits/<sha>/check-runs --jq '.check_runs[] | [.name, .status, .conclusion] | @tsv'`, and commit statuses: `gh api repos/<o>/<r>/commits/<sha>/status --jq '.statuses[] | [.context, .state, .description] | @tsv'`. The `<sha>` must be the PR's current head.
- Record the owner's grant on the PR (policy `owner`): `gh api repos/<o>/<r>/issues/<n>/comments -F body=@file`
- Merge commit, only when the default branch has no `tools/merge_guarded.py`: `gh api -X PUT repos/<o>/<r>/pulls/<n>/merge -f merge_method=merge -f sha=<head sha>`. With `sha` set to the head you checked, GitHub refuses the merge if the branch moved after your checks.

## The gate under policy `agent`

Right before step 8, read the live pull request and the head's checks and statuses with the commands above. Merge only if all of this holds:

- the PR is open, not a draft, its base is the default branch, `fork` is `false` and `mergeable_state` is `clean`;
- `head` is the commit the reviewer reviewed, and the changed files are the ones it saw;
- every check run is completed with `success`, `neutral` or `skipped`;
- the `agent-review` status on that head is `success`, its description names a tier (`tier=<n>`) and a reviewer, and the tier is not below the floor from `python3 tools/review_tier.py --base origin/main`.

Anything else: stop (step 7). When the default branch has `tools/merge_guarded.py`, the guard is the only merge route: use the next section, never the merge command above. Only without it, merge with the pinned merge commit above, and read the pull request again to see that it merged.

## The merge guard

With the `github` module the project has `tools/merge_guarded.py`. It checks the list above from GitHub itself, plus `check` completed `success`, and reads `merge_policy` and the sensitive-path list from the default branch's head commit, never from the pull request or your checkout. Then it merges with a merge commit pinned to the head, ending the message with `Merged-under: merge_policy=<policy>`, and verifies the result. It runs the same conditions under both policies; under `owner` it cannot see the grant, so run it only after the grant.

- Does the project have it? `git fetch origin && git cat-file -e origin/<default>:tools/merge_guarded.py` exits 0 when it does. The default branch decides, never the item branch: a pull request that adds, edits or removes the guard does not change how it is merged.
- Reviewed files: `gh api --paginate repos/<o>/<r>/pulls/<n>/files --jq '.[].filename' | sort > /tmp/reviewed-files.txt`, taken when the reviewer reviewed. Keep it outside the checkout.
- Run it from a clean checkout of the default branch's head, never from the item branch. The guard compares its own code with that head and refuses if they differ, so a pull request cannot change the code that judges it. `-B` keeps Python from writing bytecode into the checkout:

  ```
  git fetch origin
  git worktree add --detach ../merge-guard-<n> origin/<default>
  (cd ../merge-guard-<n> && python3 -B tools/merge_guarded.py <n> <reviewed head sha> /tmp/reviewed-files.txt)
  git worktree remove ../merge-guard-<n>
  ```
- Before the first run, the owner turns on **Automatically delete head branches** and keeps push CI on the default branch (`docs/dev/how-to/protect-the-repo.md`); otherwise the guard refuses before it merges.
- Exit 0: merged; the merge commit has two parents, the branch is deleted and `check` is green on the merge commit. Exit 2: refused, nothing merged; the `REFUSE:` line says why: stop (step 7). Exit 1: a read or call failed; read the pull request before retrying, because a failed merge call may still have merged. Exit 3: merged, but a post-merge check failed; do not retry: check the branch and the default branch's CI by hand and tell the owner.
- It never approves, never posts a status and never reads a secret. It cannot tell who posted `agent-review`, and it cannot see the owner's grant.

## Make the gate real (for the owner)

`merge-work` is instructions, and an agent can be wrong or manipulated. These settings make the repo refuse a bad merge whatever an agent does. `docs/dev/how-to/protect-the-repo.md` applies the first one.

1. Protect the default branch: require a pull request and the `check` status. Under policy `agent`, also require the `agent-review` status.
2. Under policy `owner` with a second account that can approve: require an approval and review from code owners. Put the handles in `.github/CODEOWNERS` and uncomment its lines; the `*` line covers `tools/`, `.github/`, `agents/` and `AGENTS.md`. Dismiss stale approvals when new commits are pushed.
3. Require branches to be up to date, or use a merge queue. With a queue, add `merge_group:` next to `pull_request:` in `.github/workflows/check.yml`; without it the required check never reports and merges stall.
4. Allow merge commits only, if that is the project's rule.
5. Give no agent token admin or bypass rights.
6. Under policy `agent`, GitHub cannot prove who posted `agent-review`: any token that can write commit statuses can post it, for its own change too. The description is the audit record; read it, and compare it with the reviewer's own report.
