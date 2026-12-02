---
title: Ship a merge guard to generated projects
type: decision
status: accepted
summary: Generated projects with the github module get a Python merge guard, tools/merge_guarded.py, that the orchestrator must merge through under the agent policy and may run after the owner's grant under owner; this repository keeps its bash guard.
date: 2026-12-02
decision_makers: human
supersedes: ["0019"]
replaces: []
---
# 0021: Ship a merge guard to generated projects

## Context and problem statement

[ADR 0019](0019-retire-the-migration-promise-and-add-a-merge-policy.md) gives a generated project the
`merge_policy` question, with `agent` as the default, and says that a generated project does not get this
repository's merge guard: its orchestrator follows the `merge-work` skill, and the ruleset is the only
machine check.

Under `agent` that leaves most of the gate to an agent reading a skill. The shipped ruleset requires a
status called `agent-review` that says `success` on the pull request's head commit, so a push after the
review blocks the merge. It does not read the status's description: nothing machine-checks that the tier it
names is not below the floor the diff requires, that the changed files are the ones the reviewer saw, or
that the pull request is not from a fork. This repository closes that gap with
`.github/scripts/merge_guarded.sh`, which an agent must merge through. A generated project has no such
command.

How does a generated project's orchestrator merge through a machine check, as this repository's does?

## Decision drivers

- Under `agent` an agent should merge through a script that refuses, not only through instructions.
- The guard must be at least as strict as this repository's bash guard on every condition it checks.
- The tier floor must have one implementation, so the guard, the review-tier tool and the reviewer agree.
- A project's tools stay standard-library Python that runs with `python3 tools/<x>.py`, no installs.
- A project without GitHub must not carry a GitHub-only script.
- The owner keeps what a script cannot decide: the grant under `owner`, and the honesty of a review.

## Considered options

- Keep ADR 0019 as it is: no guard in generated projects.
- Ship a copy of the bash guard, with `jq`, in every generated project.
- Ship a Python guard with the `github` module that reuses `review_tier.py`.

## Decision outcome

Chosen option: "Ship a Python guard with the `github` module", because it gives a generated project the
same machine gate as this repository, with one tier implementation and no new dependency beyond `gh`.

The owner confirmed four decisions on 2026-12-02:

1. **Python.** The guard is `template/tools/merge_guarded.py`, standard library plus the `gh` CLI, no
   `jq`. It imports `compute_tier` and the pattern parsing from `review_tier.py`, so the floor logic exists
   once. Every `gh` call goes through one wrapper, so the shipped tests drive it with a fake.
2. **It ships with the `github` module.** `tools/merge_guarded.py` is a `github` path in `modules.json`, a
   Copier exclusion when `github` is not enabled, and a row in `tools/README.md` and
   `docs/dev/reference/commands.md`. `remove_module.py github` removes it with its rows.
3. **Required under `agent`, optional under `owner`.** Under `agent`, rule 8 of the generated root
   `AGENTS.md` says the orchestrator merges through the merge-guard recipe in the `merge-work` skill's
   GitHub reference when the default branch has the guard, and through `merge-work` otherwise. Under
   `owner` the orchestrator may run it after the owner's grant, and must then pass `--owner-granted`: the
   guard refuses a trusted `owner` policy without that flag and refuses the flag under `agent`. It cannot
   verify the grant; it checks the same machine conditions under both policies. `merge-work` reads the
   policy from the default branch, never from the item branch's checkout.
4. **This repository keeps its bash guard** unchanged. A parity test feeds the same changed files to the
   shipped guard, `review_tier.py` and the bash guard, and requires the same floor.

### What the guard checks

The guard runs only through one documented recipe: a fresh private folder, a worktree at the fetched
default-branch commit, `python3 -I -B` (no `PYTHONPATH`, user site or current folder; the guard puts its own
folder on `sys.path` itself), and the guard's exit code kept through the cleanup. The recipe tells a default
branch without the guard (exit 4: use `merge-work`) from a lookup that failed. The repository and its default
branch come from `gh repo view`, never from the pull request. Before it reads the pull request the guard
refuses when the default branch is not `main` (the shipped workflow runs push CI only there, and the guard
waits for `check` on the merge commit) and when the repository settings show that merged head branches are
kept. Its source consistency check then compares the bytes of its own file, `review_tier.py` and `_lib.py`
with the default branch's head and refuses a difference or a missing file. That check runs after Python has
imported them, so it detects a run from the wrong checkout but cannot undo code that already ran: the
isolation comes from the fresh trusted checkout and `-I`. Then:

1. the pull request is open, not a draft, and its head is a branch of the same repository;
2. its base is the default branch and its head is the reviewed commit (a full lowercase sha);
3. its changed files equal the reviewed list, fewer than 3000, with no name holding a newline or carriage
   return, at least one page of them was read, and their distinct paths number the PR's `changed_files`;
4. `merge_policy` and the sensitive-path list come from the head commit of the default branch. Of the
   answers file's top-level keys, exactly one is `merge_policy` (quoted or not), written as
   `merge_policy: agent` or `merge_policy: owner`; a `?` complex key is refused, and values and indented
   lines may mention the word. The list is `.github/sensitive-paths.txt` when that commit has one, else
   `agents/sensitive-paths.txt` (the order `review_tier.py` uses), must not be empty, and must not hold the
   text `__DOUBLESTAR__`: this repository's bash guard reads that text as `**`, so its floor could be higher
   than the shipped guard's, and the shipped guard is never to be the looser one;
5. the latest run of every check is completed `success`, `neutral` or `skipped`, and `check`, the job the
   shipped workflow and ruleset name, is completed `success` from GitHub Actions;
6. the newest `agent-review` status on exactly that head, from every page of its statuses, is `success`,
   names `tier=<0|1|2>` and `reviewer=<vendor>/<model>`, and is not below the floor `compute_tier` gives for
   GitHub's changed files;
7. `mergeable_state` is `clean`, polled while GitHub reads it as unknown.

Right before the merge call it reads the default branch and the pull request again, and refuses if the
default branch's head, or the pull request's state, base or head, changed since the checks.

It merges with a merge commit pinned to the head, the message ending
`Merged-under: merge_policy=<policy>`. Then it re-reads the pull request and requires it merged into the
default branch with `merge_commit_sha` equal to the merge commit, and checks two parents with valid shas
(the second is the head), a deleted branch and `check` green on the
merge commit. Exit codes match the bash guard: 0 merged and verified, 2 refused, 1 a read or call failed,
3 merged but a post-merge check failed. Once the merge call has gone through, every failure, including a
malformed response, exits 3. Malformed evidence before it (a missing field, a draft that is not a boolean,
a rename without its old path) is refused or exits 1, never skipped. It never approves, posts a status or
reads a secret.

The trusted files (the answers file, the sensitive-path lists and the three files of the source consistency
check) are read
from the git data API at the resolved default-branch commit: the guard walks the commit's tree to the path,
requires a blob of mode `100644` or `100755` (a symlink, a submodule or a directory is refused), reads the
blob by its sha and checks that sha. The contents API is not used because it reports a symlink to a regular
file as `type=file`. This needs no local remote named `origin` and goes through the same `gh` wrapper as
every other call, so tests can prove which commit it read.

### What this record supersedes

It supersedes only the sentence of ADR 0019 that says a generated project does not get the guard (its
orchestrator follows the skill, and the ruleset is the only machine check). The merge policy question, its
default, the ruleset and the rest of ADR 0019 stand. The accepted body of ADR 0019 is not edited; the
decision index notes the supersession.

### Consequences

- Good: an orchestrator in a generated project merges through a script that refuses a moved head, a
  changed file list, a fork, a red check, a missing status or a tier below the floor; a pull request
  cannot loosen the policy or the sensitive paths it is judged by; the floor has one implementation.
- Bad: the guard adds about 760 lines of shipped Python, and its tests about 1,020 lines here; it needs `gh`, a
  clone whose remote names the repository and a clean checkout of the default branch to run from, and it
  needs **Automatically delete head branches** on and the default branch named as the workflow's push branch; it binds the required check to the GitHub Actions app on github.com, so on
  another GitHub host it refuses until the constant is changed. It cannot tell who posted `agent-review`
  or whether the review was honest, cannot see the owner's grant, and does not stop a token with admin
  rights from merging around it.
- Neutral: GitHub reports no line count for a binary file, so the guard counts it as 0 lines, as the bash
  guard does; `review_tier.py` counts it as Tier 2 and stays the stricter. A read that fails after the merge
  exits 3, not 1, because the merge has happened. The bash guard turns a literal `__DOUBLESTAR__` inside a
  `*` pattern into `**`, so on such a pattern it would be stricter than `review_tier.py`; the shipped guard
  refuses any trusted list with that text rather than compute a floor below the bash guard's, and a test
  checks the refusal. `review_tier.py` and the bash guard are unchanged. Projects without the `github` module are unchanged: the
  orchestrator follows `merge-work`.

### Confirmation

- The shipped tool tests, `tool-tests/test_merge_guarded.py`, run in a generated project with a fake `gh`.
  They prove every refusal, the post-merge exit-3 cases, that the only write is the merge call, and that the
  policy and the sensitive list come from the default branch even when the pull request changes them.
- [The template-level tests](../../tests/test_generated_merge_guard.py) check that the guard ships under
  both policies with the `github` module, is absent from a lean project and after
  `remove_module.py github --apply` while `check.py --strict` passes, that its required check matches the
  workflow and the ruleset, and that it, `review_tier.py` and the bash guard compute the same floor.
- This change edits `template/AGENTS.md.jinja` and `template/agents/`, so it is Tier 2.

## Pros and cons of the options

### Keep ADR 0019 as it is

- Good: nothing new to ship or maintain.
- Bad: under the default policy most of the gate is an agent reading a skill; the ruleset alone accepts an
  `agent-review` status on the head whatever tier it names, whoever posted it, and on a pull request from a
  fork.

### Ship a copy of the bash guard

- Good: one script, already tested.
- Bad: it needs `jq`, which a project's tools may not assume; its repository, branch and policy record
  are this repository's; a second copy of the tier floor in `jq` would have to be kept in step.

### Ship a Python guard with the `github` module

- Good: standard library only, one tier implementation, removed with the module that it depends on.
- Bad: a second guard to keep in step with the bash guard; the parity test covers the floor, the shipped
  tests cover the rest.

## More information

- [ADR 0017](0017-agent-review-replaces-owner-approval.md) for the review tiers and this repository's
  merge gate, and [ADR 0019](0019-retire-the-migration-promise-and-add-a-merge-policy.md) for the merge
  policy question.
- The shipped [guard](../../template/tools/merge_guarded.py), the
  [merge-work skill](../../template/agents/skills/merge-work/SKILL.md) and the
  [merge policy page](../../template/docs/dev/explanation/merge-policy.md).
