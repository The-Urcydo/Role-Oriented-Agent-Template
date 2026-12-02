# GitHub specifics for merge-work

Read this when the project is on GitHub. Nothing here is required elsewhere. `gh api` (REST) works where `gh pr` subcommands (GraphQL) are blocked. Replace `<o>/<r>` with owner and repo, and `<n>` with the PR number.

## Commands

- Files the PR changes: `gh api repos/<o>/<r>/pulls/<n>/files --jq '.[].filename'`
- State, base, head, origin and mergeability: `gh api repos/<o>/<r>/pulls/<n> --jq '{state, draft, base: .base.ref, head: .head.sha, fork: ((.head.repo.full_name // "") != .base.repo.full_name), mergeable_state}'`. `clean` can merge; `behind`, `blocked`, `dirty` and `unstable` cannot yet. `fork: true` means a pull request from a fork.
- Checks on that head commit: `gh api repos/<o>/<r>/commits/<sha>/check-runs --jq '.check_runs[] | [.name, .status, .conclusion] | @tsv'`, and commit statuses: `gh api repos/<o>/<r>/commits/<sha>/status --jq '.statuses[] | [.context, .state, .description] | @tsv'`. The `<sha>` must be the PR's current head.
- Record the owner's grant on the PR (policy `owner`): `gh api repos/<o>/<r>/issues/<n>/comments -F body=@file`
- Merge commit: `gh api -X PUT repos/<o>/<r>/pulls/<n>/merge -f merge_method=merge -f sha=<head sha>`. With `sha` set to the head you checked, GitHub refuses the merge if the branch moved after your checks.

## The gate under policy `agent`

Right before step 8, read the live pull request and the head's checks and statuses with the commands above. Merge only if all of this holds:

- the PR is open, not a draft, its base is the default branch, `fork` is `false` and `mergeable_state` is `clean`;
- `head` is the commit the reviewer reviewed, and the changed files are the ones it saw;
- every check run is completed with `success`, `neutral` or `skipped`;
- the `agent-review` status on that head is `success`, its description names a tier (`tier=<n>`) and a reviewer, and the tier is not below the floor from `python3 tools/review_tier.py --base origin/main`.

Anything else: stop (step 7). Then merge with the pinned merge commit above, and read the pull request again to see that it merged.

## Make the gate real (for the owner)

`merge-work` is instructions, and an agent can be wrong or manipulated. These settings make the repo refuse a bad merge whatever an agent does. `docs/dev/how-to/protect-the-repo.md` applies the first one.

1. Protect the default branch: require a pull request and the `check` status. Under policy `agent`, also require the `agent-review` status.
2. Under policy `owner` with a second account that can approve: require an approval and review from code owners. Put the handles in `.github/CODEOWNERS` and uncomment its lines; the `*` line covers `tools/`, `.github/`, `agents/` and `AGENTS.md`. Dismiss stale approvals when new commits are pushed.
3. Require branches to be up to date, or use a merge queue. With a queue, add `merge_group:` next to `pull_request:` in `.github/workflows/check.yml`; without it the required check never reports and merges stall.
4. Allow merge commits only, if that is the project's rule.
5. Give no agent token admin or bypass rights.
6. Under policy `agent`, GitHub cannot prove who posted `agent-review`: any token that can write commit statuses can post it, for its own change too. The description is the audit record; read it, and compare it with the reviewer's own report.
