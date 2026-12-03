# Review tiers

A review tier says how much independent review a pull request needs before it can merge. It is not a model tier. Compute it from the diff against the base branch with the project's review-tier tool; if the project has a merge guard, the guard computes its own floor from the same diff, so never post a tier below it.

## Compute it

```
python3 tools/review_tier.py --base <base> [--head <ref>] [--json]
```

The tool reads `git diff --numstat` and `git diff --name-status` of `<base>...<head>` (default `origin/main` and `HEAD`) and prints the tier and its reasons. It exits 0 with a tier, or 2 when git or its arguments fail. It reads the project's list of sensitive paths from `.github/sensitive-paths.txt` when the repository has one, else from `agents/sensitive-paths.txt`; `--sensitive FILE` names another. A project without the tool computes the same thing by hand from the inputs below.

Who runs it, and when: the builder, on the head it hands over for review, after it commits its `review` hand-off; the orchestrator in `orchestrate-work` step 5; the reviewer again, on the head it reviews and before its `done` move, recording the higher tier and never one above the review it performed: if a floor is above that review, it does not approve and reports that a higher-tier review is needed. The builder claims Tier 0 only when the tool prints it on that head and, when orchestrated, the orchestrator confirms it for that head.

A tier that decides how a change is reviewed (the orchestrator's decision, the reviewer's) must not come from the checkout under review: a change to `tools/` or to the sensitive list would set its own floor. Pin the head and run the default branch's copy of the tool with its list:

```
git fetch origin <default>; tmp=$(mktemp -d); git archive origin/<default> tools agents | tar -x -C "$tmp"
python3 "$tmp/tools/review_tier.py" --base origin/<default> --head <reviewed-sha> --sensitive "$tmp/agents/sensitive-paths.txt"
```

If the default branch has a `.github/sensitive-paths.txt`, use it instead (`git show origin/<default>:.github/sensitive-paths.txt > "$tmp/list"`). The merge guard computes its own floor independently.

## What it computes

- Changed lines: added plus deleted, from `git diff --numstat <base>...HEAD`. A binary file shows `-`: it counts as over the limit.
- File list: `git diff --name-status <base>...HEAD`. Markdown means every changed file ends in `.md`. A renamed or copied file is judged by its old path too, so renaming `x.py` to `x.md` is not Markdown-only.
- Deletions: a deleted file. A rename counts as a deletion plus an addition, so it is Tier 2.
- Sensitive paths: the lines of the sensitive-path list; both the old and the new path of a rename are matched. One pattern per line; blank lines and `#` comments are ignored. A name ending in `/` is a directory prefix and a name without `*` is an exact path. `*` matches within one path segment, `**` crosses directories, and a pattern with `*` that ends in `/` is a prefix as well. Other regex characters are literal. The shipped default list covers agent instructions and the harness, CI, the project's tools, `justfile`, the Copier answers file, memory facts, ADRs, dependency manifests and lockfiles. Edit it to fit the project: it lives under `agents/`, so a change to it is Tier 2 itself. If a project has no list, treat as sensitive: agent instructions and the agent harness, memory facts and ADRs, CI and workflows, the merge policy and its tooling, dependency manifests, project tooling and generator configuration.

## Tiers

| Tier | When | Review | Who posts `agent-review` |
|---|---|---|---|
| 0 | About 50 changed lines or fewer, every changed file Markdown, no sensitive path, no deleted file | Builder self-check and CI | The builder |
| 1 | About 300 changed lines or fewer, no sensitive path, no deleted file. Any short non-Markdown change is at least tier 1 | Independent reviewer, same vendor as the builder, fresh context | The reviewer |
| 2 | More than 300 changed lines, or any sensitive path, or any deleted or renamed file | Reviewer from a different vendor than the builder, plus a security lens | The reviewer |

At tier 2 the security lens always applies, whatever the item's Security review line says: the reviewer writes `security-review.md` before its verdict, as the reviewer's `ROLE.md` says.

You may raise a tier, for example for a change that is short but risky. You never lower one.

## The status

The status is a commit status named `agent-review` on the exact head commit. Its description is `tier=<0|1|2> reviewer=<vendor>/<model> verdict=pass`, and it is at most 140 characters. For tier 0 the builder names itself as the reviewer. On GitHub:

```
gh api repos/<owner>/<repo>/statuses/<HEAD_SHA> -f state=success -f context=agent-review -f description='tier=<n> reviewer=<vendor>/<model> verdict=pass'
```

- Only the one who did the review posts it, and names its own vendor and model. You never post it for a reviewer.
- For a blocking finding the reviewer posts as the "Severity and verdict" section of `briefs.md` says.
- The status is the pull request's record. The work item keeps its own: the `done` move writes `review_tier`, `reviewed_by` and `reviewed_agent` into the item's front matter (`agents/protocols/lifecycle.md`), and the tool refuses a tier-1 or tier-2 `done` by the role that built the item, and (when both agents are recorded) the same agent at tier 1 and the same vendor at tier 2. Like the status, the record is self-declared: an audit aid, not proof of identity.
- A push to the branch makes the status stale. Recompute the tier on the new diff, have the delta re-reviewed and have the status posted again on the new head.
