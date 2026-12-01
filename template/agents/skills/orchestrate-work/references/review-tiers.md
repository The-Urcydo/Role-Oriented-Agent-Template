# Review tiers

A review tier says how much independent review a pull request needs before it can merge. It is not a model tier. Compute it from the diff against the base branch, by hand, until the project has a review-tier tool. If the project has a merge guard, it computes its own floor from the same diff: never post a tier below it.

## Inputs

- Changed lines: add the added and deleted counts in `git diff --numstat <base>...HEAD`. A binary file shows `-`: treat it as over the limit.
- File list: `git diff --name-only <base>...HEAD`. Markdown means every file ends in `.md`.
- Deletions: `git diff --diff-filter=D --name-only <base>...HEAD`. A rename counts as a deletion plus an addition.
- Sensitive paths: the project's sensitive-path list, if it keeps one. Otherwise treat as sensitive: agent instructions and the agent harness, CI and workflows, the merge policy and its tooling, dependency manifests, project tooling and generator configuration.

## Tiers

| Tier | When | Review | Who posts `agent-review` |
|---|---|---|---|
| 0 | About 50 changed lines or fewer, every changed file Markdown, no sensitive path, no deleted file | Builder self-check and CI | The builder |
| 1 | About 300 changed lines or fewer, no sensitive path, no deleted file. Any short non-Markdown change is at least tier 1 | Independent reviewer, same vendor as the builder, fresh context | The reviewer |
| 2 | More than 300 changed lines, or any sensitive path, or any deleted file | Reviewer from a different vendor than the builder, plus a security lens | The reviewer |

You may raise a tier, for example for a change that is short but risky. You never lower one.

## The status

The status is a commit status named `agent-review` on the exact head commit. Its description is `tier=<0|1|2> reviewer=<vendor>/<model> verdict=pass`, and it is at most 140 characters. For tier 0 the builder names itself as the reviewer. On GitHub:

```
gh api repos/<owner>/<repo>/statuses/<HEAD_SHA> -f state=success -f context=agent-review -f description='tier=<n> reviewer=<vendor>/<model> verdict=pass'
```

- Only the one who did the review posts it, and names its own vendor and model. You never post it for a reviewer.
- For a blocking finding the reviewer posts `state=failure` or posts nothing.
- A push to the branch makes the status stale. Recompute the tier on the new diff, have the delta re-reviewed and have the status posted again on the new head.
