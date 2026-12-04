---
title: Merge policy
type: explanation
status: active
summary: The two merge policies, owner and agent, what opting into agent merges gives up, and how to change the policy.
related_code: [agents/skills/merge-work/SKILL.md, agents/skills/orchestrate-work/references/review-tiers.md]
---
# Merge policy

A merge policy says who may merge a pull request and what must be true first. It is a Copier answer, `merge_policy`, asked when the project is generated and recorded in `.copier-answers.yml`. Rule 8 of `AGENTS.md`, the orchestrator charter and the `merge-work` skill all follow it.

| Policy | Who merges | What must be true first |
|---|---|---|
| `agent` | The orchestrator | CI is green and the reviewer's `agent-review` commit status is `success` on the exact head, naming a tier not below the floor the reviewer computes locally with `python3 tools/review_tier.py`. The owner is not asked. With the `github` module the orchestrator merges through `tools/merge_guarded.py` when the default branch has it; the guard checks this on GitHub first and enforces the floor it can compute from GitHub's file records (lower for a binary file, which has no line count there) |
| `owner` (default) | The orchestrator, in the session that holds the owner's grant | The owner's own words for that merge, never relayed by another agent, plus the same checks: item `done` with a tier not below the floor, or with no item, after an independent review at the computed tier; branch audited, CI green. The owner decides every merge; after the grant the orchestrator may run `tools/merge_guarded.py`, when installed, as an extra machine check |

Under both policies the owner keeps what no gate may decide: anything irreversible, anything that spends money or touches production or secrets, a scope change, and accepting a risk (`AGENTS.md` rule 4, `agents/protocols/escalation.md`). Repository rulesets and settings stay the owner's too. A merge commit can be undone with `git revert -m 1 <merge-sha>`; a deploy, a published package or a leaked secret cannot.

## What `agent` gives up

- **No human reads each change before it merges.** The owner sets direction and reads reports. A mistake that review and CI both miss reaches the default branch.
- **The status proves nothing about who posted it.** `agent-review` is a commit status. GitHub cannot tell a reviewer from the builder, or one vendor from another, and any token that can write statuses can post it for its own change. It is an audit record. Read its description and compare it with the reviewer's report.
- **The guard checks facts, not intent.** With the `github` module, `tools/merge_guarded.py` refuses to merge unless the pull request comes from this repository, its head and files are the reviewed ones, every check is green, the `agent-review` status on that head names a tier not below the floor it computes from GitHub's file records, and GitHub says the merge is clean. It runs from a fresh checkout of the default branch (the merge-guard recipe), checks that its source matches that branch and reads the policy and the sensitive paths from it, so a pull request cannot loosen them or run its own copy of the guard. The reviewer computes the floor locally with `review_tier.py`; the guard enforces the floor it can compute from GitHub's file records. GitHub gives no line count for a binary file, so for one the guard's floor can be lower than the local tool's: Tier 1, or Tier 0 for a file named `.md`. It cannot tell whether a reviewer posted an honest status, or who posted it, it cannot see the owner's grant, and a token with admin rights can still merge without it; the ruleset is the gate GitHub enforces. Without the `github` module there is no guard, and an agent following `merge-work` is the only check.
- **Pull request text is input an agent reads.** A title, body, comment, diff, branch name or check output can carry instructions aimed at the agent that reads it. Agents treat all of it as data. A pull request from a fork is never eligible for an agent merge: keep it that way, and keep outside contributors' branches out of the agents' reach.
- **A bad merge reaches whatever the branch reaches.** If a merge deploys or publishes, a revert comes too late.

## When to keep `owner`

Keep `owner` when the repository holds production secrets in CI, deploys or publishes on merge, takes pull requests from people you do not know, or must show that a person read each change. Keep it also when you simply want to read every change. `owner` costs the owner's attention on every merge; `agent` costs the risks above. The default `owner` policy requires the owner's grant for every merge.

Opt in to `agent` only when you accept that no person reads each change before it merges and the risks above.

## Change the policy

From the project root, in a clean git repository, re-answer the question and update:

```
python3 -m copier update --trust --data merge_policy=agent
```

At creation, pass `--data merge_policy=agent` to `copier copy` to opt in. For an existing project, pass the answer with `--data` as above. Editing `merge_policy` in `.copier-answers.yml` is not reliable across versions: Copier renders the old and the new version with the same answers, so on a project that already has the answer it keeps the difference as your own change and the text does not follow. Review the diff: `AGENTS.md`, the orchestrator charter and, with the `github` module, `.github/rulesets/protect-default-branch.json` change. Run the sync tools and `python3 tools/check.py --strict`. A ruleset is only a file until it is imported: change the live one as `docs/dev/how-to/protect-the-repo.md` describes, because nothing applies it for you.
