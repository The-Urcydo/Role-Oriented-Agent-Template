---
title: Ship a merge guard to generated projects
type: decision
status: accepted
summary: Generated projects with the github module get a Python merge guard tool, tools/merge_guarded.py, that checks the machine conditions of a merge; shipping it changes no instruction about how to merge, and this repository keeps its bash guard.
date: 2026-12-03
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
`.github/scripts/merge_guarded.sh`. A generated project has no such command to run.

Can a generated project have a merge guard as a tool, without this record deciding who must use it?

## Decision drivers

- A project that wants a refusing script should be able to run one, not only follow instructions.
- The guard's tier floor must never be lower than this repository's bash guard's, on the same changed files.
- The tier floor must have one implementation, so the guard, the review-tier tool and the reviewer agree.
- A project's tools stay standard-library Python that runs with `python3 tools/<x>.py`, no installs.
- A project without GitHub must not carry a GitHub-only script.
- The owner keeps what a script cannot decide: the grant under `owner`, and the honesty of a review.
- Shipping a tool must not change which route an agent takes to merge: that is a separate decision.

## Considered options

- Keep ADR 0019 as it is: no guard in generated projects.
- Ship a copy of the bash guard, with `jq`, in every generated project.
- Ship a Python guard with the `github` module that reuses `review_tier.py`.

## Decision outcome

Chosen option: "Ship a Python guard with the `github` module", because it gives a generated project a
machine gate modelled on this repository's, with one tier implementation and no new dependency beyond `gh`.

The owner confirmed four decisions on 2026-12-02 for the guard proposed in pull request #45, numbered there
as below. This record takes decisions 1, 2 and 4 and defers decision 3:

1. **Python.** The guard is `template/tools/merge_guarded.py`, standard library plus the `gh` CLI, no
   `jq`. It imports `compute_tier` and the pattern parsing from `review_tier.py`, so the floor logic exists
   once. Every `gh` call goes through one wrapper, so the shipped tests drive it with a fake.
2. **It ships with the `github` module.** `tools/merge_guarded.py` is a `github` path in `modules.json`, a
   Copier exclusion when `github` is not enabled, and a row in `tools/README.md` and
   `docs/dev/reference/commands.md`. `remove_module.py github --apply` removes it with its rows (without
   `--apply` it only lists what it would remove).
3. **Deferred, not decided here: required under `agent`, optional under `owner`.** The orchestrator would
   merge through the guard, with `--owner-granted` under `owner`. This is a routing decision: it changes
   rule 8 of the generated `AGENTS.md`, the `merge-work` skill and its references, and a later record takes
   it. Until then this record does not make the guard required or optional for anyone.
4. **This repository keeps its bash guard** unchanged. A parity test feeds the same changed files to the
   shipped guard, `review_tier.py` and the bash guard, and requires the same tier floor.

This record ships the tool and nothing else. It changes no instruction: root `AGENTS.md`, the skills and
their references, and the merge-policy and protect-the-repo pages stay as they are, so every merge route in a
generated project is the one it had before. Running the guard grants no authority. The existing procedure
(rule 8 of the generated `AGENTS.md` and the `merge-work` skill) still decides whether a merge may happen
and who authorizes it. The guard reads `merge_policy` from the default branch only to apply its own
conditions: under `owner` it requires `--owner-granted` and under `agent` it refuses that flag, and the flag
only records a grant the caller already has, which the guard cannot check. It checks the same machine
conditions under both policies. Whether an agent must merge through the guard under `agent` is not decided
here; a later record decides it.

### What the guard checks

The guard must run from a clean, trusted checkout of the default branch's head (a fresh clone or a worktree
there, with nothing modified or untracked in `tools/`), never from the item branch, as
`python3 -I -B tools/merge_guarded.py [--owner-granted] <PR number> <reviewed head sha> <reviewed files file>`:
no `PYTHONPATH`, user site or current folder, no bytecode writes; the guard puts its own folder on
`sys.path` itself; the Python installation and its system site are trusted prerequisites. The repository and
its default branch come from `gh repo view`, never from the pull request. Before it reads the pull request
the guard refuses when the default branch is not `main` (the shipped workflow runs push CI only there, and
the guard waits for `check` on the merge commit) and when the repository settings show that merged head
branches are kept. Its source consistency check then compares the bytes of its own file, `review_tier.py`
and `_lib.py` with the default branch's head and refuses a difference or a missing file. That check runs
after Python has imported them, so it detects a run from the wrong checkout but cannot undo code that
already ran: the isolation comes from the fresh trusted checkout and `-I`.

The reviewed files file is the reviewed-files manifest: the paths of the diff the reviewer reviewed, as UTF-8
text, one repository-relative path per line, in any order, no blank lines, no duplicates, no carriage returns
and nothing else; names are written literally, and a renamed or copied
file is listed by its new path only. It is recorded from the reviewed commits when the review is done, by
reading `git diff --name-only -z <base>...<head>` (NUL-separated, so git quotes nothing) and writing each
name with a line feed (the reader also accepts a last path with no final line feed), never from the pull request's live file list, which the guard compares it with. A name
holding a newline or carriage return cannot be written this way and is refused, as is a manifest that is not
valid UTF-8. This record does not say who records it or how a project's agents are told to.
Then, in order, each refusal exiting 2:

1. the pull request is open, not a draft, and its head is a branch of the same repository;
2. its base is the default branch and its head is the reviewed commit (a full lowercase sha);
3. its changed files equal the reviewed list, fewer than 3000, with no name holding a newline or carriage
   return, at least one page of them was read, and their distinct paths number the PR's `changed_files`;
4. `merge_policy` and the sensitive-path list come from the head commit of the default branch. Of the
   answers file's top-level keys, exactly one is `merge_policy` (quoted or not), written as
   `merge_policy: agent` or `merge_policy: owner` (the key and the value may each be quoted, as Copier
   writes them), with no indented line continuing it. Top-level forms the guard does not read are refused before it chooses a policy: a `?` complex key, a
   document marker, a directive, a flow collection, a tag (`!`), an anchor (`&`), an alias (`*`), a merge
   key (`<<`), a quoted key with an escape, any byte-order mark (refused, not stripped, so a BOM cannot
   hide a duplicate key) and NEL, U+2028 or U+2029, which YAML reads as line breaks and this parser does
   not. Other values and keys nested under other mappings may mention
   the word. The list is `.github/sensitive-paths.txt` when that commit has one, else
   `agents/sensitive-paths.txt` (the order `review_tier.py` uses) and must not be empty. It must not hold
   the text `__DOUBLESTAR__`: this repository's bash guard reads that text as `**`, so its floor could be
   higher than the shipped guard's. Nor may any line hold whitespace other than spaces and tabs (U+00A0, a
   vertical tab, a form feed, a carriage return inside a line (one that ends a line or the file is fine), U+2028, NEL and the like) or a byte-order mark:
   `str.strip()` and `splitlines()` in `parse_patterns` treat those as space or a line break while the bash
   guard, under `LC_ALL=C`, does not, so a pattern such as `U+00A0x/` would give the shipped guard a lower
   floor. Comments, blank lines, spaces and tabs, CRLF line ends, a `./` prefix and a trailing `/` read the
   same in both, and a parity test covers them. A pattern that matches the empty path (`*`, `**`, `***`) is
   refused too: the bash guard tests a file's missing old path as `""` and such a pattern matches it, so a
   list of `*` and a modified `docs/note.md` gives the bash guard Tier 2 and `review_tier.py` Tier 0. A test
   checks over a range of pattern shapes that the bash guard matches `""` exactly when `review_tier.matches`
   does, so no other shape needs refusing. A renamed or copied file's old path with CR or LF is refused, like
   a current filename. The shipped guard is never to be the looser one;
5. the latest run of every check is completed `success`, `neutral` or `skipped`, and `check`, the job the
   shipped workflow and ruleset name, is completed `success` from GitHub Actions;
6. the newest `agent-review` status (the context compared without regard to case) on exactly that head,
   from every page of its statuses, is `success`,
   names `tier=<0|1|2>` and `reviewer=<vendor>/<model>`, and is not below the floor `compute_tier` gives for
   GitHub's changed files;
7. `mergeable_state` is `clean`, polled while GitHub reads it as unknown.

Right before the merge call it polls the pull request to its final state and then reads the head commit of
`heads/<default>` again, where `<default>` is the branch name it read once from `gh repo view` at startup. The
pull request must pass every pull-request condition again (open, not a draft, the same head repository,
branch and commit, the same base, the same `changed_files` count, `mergeable_state` clean, polled again while
unknown), its `base.sha` must be the commit the policy and the sensitive paths were read at, and that
branch's head, read after the last poll, must still be that commit; otherwise it refuses and says to rerun
it. So the policy cannot change during the final poll. The guard does not read again which branch is the
default: it does not detect a change of the default branch during its own run.

It merges with a merge commit pinned to the head, the message ending
`Merged-under: merge_policy=<policy>`. Then it re-reads the pull request and requires it merged into the
default branch with `merge_commit_sha` equal to the merge commit, and checks two parents with valid shas
(the second is the head), a deleted branch and `check` green on the
merge commit. Exit codes: 0 merged and verified; 2 refused, nothing merged (also when GitHub answers
`merged: false`); 1 a read or call failed, including the merge call itself (read the pull request before
retrying: it may have merged); 3 the merge call went through but the outcome is uncertain or incomplete (the
response cannot be parsed or has no `merged` flag or merge commit sha) or a check after the merge failed.
After 3 the caller reads the pull request before anything else and does not retry. Every failure after a
merge call that returned is exit 3 or, for `merged: false`, exit 2. The bash guard exits 1 on the malformed
response, so the two guards' exit codes are not identical in that case; parity is claimed only for the tier
floor, which the three-way test covers.
Malformed evidence before the merge (a missing field, a draft that is not a boolean, a rename without its old
path) is refused or exits 1, never skipped. It never approves, posts a status or
reads a secret.

The trusted files (the answers file, the sensitive-path lists and the three files of the source consistency
check) are read
from the git data API at the resolved default-branch commit: the guard walks the commit's tree to the path,
requires a blob of mode `100644` or `100755` (a symlink, a submodule or a directory is refused), reads the
blob by its sha and checks that sha. The contents API is not used because it reports a symlink to a regular
file as `type=file`. This needs no local remote named `origin` and goes through the same `gh` wrapper as
every other call, so tests can prove which commit it read.

### What this record supersedes

It supersedes only the sentence of ADR 0019 that says a generated project does not get the guard, and with it
the description of the ruleset as the only machine check available to a project. The merge policy question, its
default, the ruleset and the rest of ADR 0019 stand, as does its statement that the orchestrator follows the
skill: nothing here tells an agent to use the guard. The ruleset remains the enforced gate; the guard is a
further check a project may run, which no instruction requires and no ruleset enforces. The accepted body of
ADR 0019 is not edited; the decision index notes the supersession.

### Consequences

- Good: a project can run a script that refuses a moved head, a changed file list, a fork, a red check, a
  missing status or a tier below the floor; a pull request cannot loosen the policy or the sensitive paths
  it is judged by; the floor has one implementation.
- Bad: the guard adds about 850 lines of shipped Python, and its tests about 1,500 lines here; it needs `gh`,
  a clone whose remote names the repository and a clean checkout of the default branch to run from, and it
  needs **Automatically delete head branches** on and the default branch named as the workflow's push
  branch; the supported configuration is github.com: it accepts the required check only from the GitHub Actions
  app id 15368 (the `GITHUB_ACTIONS_APP_ID` constant) with the job name `check`, and has no host check of its
  own. It cannot tell who posted `agent-review` or whether the review was
  honest, cannot see the owner's grant, and does not stop a token with admin rights from merging around it.
- Neutral: GitHub reports no line count for a binary file, so the guard counts it as 0 lines, as the bash
  guard does; `review_tier.py` counts it as Tier 2 and stays the stricter; the review procedure still requires that local floor separately. A read that fails after the merge
  exits 3, not 1, because the merge has happened. The bash guard turns a literal `__DOUBLESTAR__` inside a
  `*` pattern into `**`, and `parse_patterns` trims Unicode whitespace the bash guard keeps, so on such a
  list the bash guard would be stricter than `review_tier.py`; the shipped guard refuses those lists rather
  than compute a floor below the bash guard's, and a test checks each refusal, U+00A0 among them.
  `review_tier.py` and the bash guard are unchanged. A project's merge routes are unchanged: the
  orchestrator follows `merge-work` as before.

### Confirmation

- The shipped tool tests, `tool-tests/test_merge_guarded.py`, run in a generated project with a fake `gh`.
  They prove every refusal, the post-merge exit-3 cases, that the only write is the merge call, and that the
  policy and the sensitive list come from the default branch even when the pull request changes them.
- [The template-level tests](../../tests/test_generated_merge_guard.py) check that the guard ships under
  both policies with the `github` module, is absent from a lean project and after
  `remove_module.py github --apply` while `check.py --strict` passes, that its required check matches the
  workflow and the ruleset, that no shipped instruction names it, and that it, `review_tier.py` and the bash
  guard compute the same floor.
- This change edits `template/.github/workflows/` (a comment), so it is Tier 2.

## Pros and cons of the options

### Keep ADR 0019 as it is

- Good: nothing new to ship or maintain.
- Bad: a project that wants a machine check beyond the ruleset has none to run; the ruleset alone accepts an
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
- The shipped [guard](../../template/tools/merge_guarded.py).
