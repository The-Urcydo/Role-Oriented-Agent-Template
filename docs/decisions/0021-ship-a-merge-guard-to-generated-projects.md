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
   GitHub reference, taken from the default branch, when the default branch has the guard, and through
   `merge-work` otherwise. Under
   `owner` the orchestrator may run it after the owner's grant, and must then pass `--owner-granted`: the
   guard refuses a trusted `owner` policy without that flag and refuses the flag under `agent`. It cannot
   verify the grant; it checks the same machine conditions under both policies. `merge-work` reads the
   policy from the default branch with git alone, never from the item branch's checkout, so it works
   without a forge: in one `&&` chain it fetches `refs/heads/<default>` once, takes the commit actually
   fetched (`git rev-parse --verify 'FETCH_HEAD^{commit}'`, not the tracking ref, which a narrow fetch can
   leave stale) and reads `git show <sha>:.copier-answers.yml`, so nothing can move what it reads. On GitHub
   it runs the fail-closed merge-policy check of its GitHub reference instead (`set -euo pipefail`, every
   step dies on failure), and only through the bootstrap (below), which takes the check from the verified
   default-branch commit: an item branch can carry an older or edited copy of the reference, and the check's
   `guard: absent` is what allows a merge without the guard, so the checkout's copy must never decide the
   route. The check refuses to run without the bootstrap's `BOOT_SHA` and when the default branch moved
   since. It takes the repository and its current default branch together from one
   `gh repo view` call, never from the caller, so a stale old default that still exists is not read, and
   encodes the branch name for the REST path as the guard does (`urllib.parse.quote(name, safe="/")`), so a
   legal name such as `release%next` reaches GitHub. Then
   it does the same fetch and capture and exits before anything is read if GitHub reports another commit.
   Then it reads the policy and the guard's presence by that sha, from the commit's whole tree
   (`git ls-tree --full-tree`, so running it from a subdirectory cannot report an installed guard as
   absent). It reads `.copier-answers.yml` only as a regular blob, with a verbatim copy of the guard's
   parser run by `python3 -I -B`: route selection and the guard read one grammar, quoted keys included, and
   a second declaration stops both. The copy is in the reference because a project without the guard needs
   it too; a template test and a shipped guard test compare its syntax tree with the guard's. The recipe's
   own absence lookup reads the whole tree as well. The check prints the commit it read; the manual gate and
   `merge-work`'s scope, audit and update steps use that sha and the reviewed head
   (`review_tier.py --base <base sha> --head <head sha>`, `git diff <base sha>...<head sha>`), never
   `origin/main`, which a project with another default branch lacks and a stale tracking ref would point at
   another diff. The recipe passes the flag only for
   `OWNER_GRANTED=1`; any value other than `1`, `0` or unset stops it.
4. **This repository keeps its bash guard** unchanged. A parity test feeds the same changed files to the
   shipped guard, `review_tier.py` and the bash guard, and requires the same floor.

### What the guard checks

The guard runs only through one documented recipe, taken from the verified default-branch commit by a
short bootstrap, which also runs the merge-policy check: `bash <file> check` or `bash <file> merge`. The
bootstrap is the only executable part not taken from the trusted commit, so it is kept short enough
to read before running it: it resolves the repository and the default branch with one `gh repo view` call,
encodes the branch name for the REST path, fetches the default
branch and takes the commit actually fetched (`FETCH_HEAD`), requires it to equal the sha GitHub reports, reads the `merge-work` GitHub reference at that sha into
a private folder, requires exactly one block for the step named (a bash fence right before the marker, at least one
command line after it, a closing fence), runs it with `bash` with that sha as `BOOT_SHA` and passes its exit
code through; every failure exits 1, so a missing ref or block can never look like a merge. The recipe
requires the reviewed-files manifest the reviewer recorded at review time (it never makes one at merge
time), fetches and checks again that the fetched commit (`FETCH_HEAD`) is the default-branch head GitHub
reports and equals `BOOT_SHA` (otherwise it exits 1 and says to rerun, so the recipe and the guard come from
the same revision), and only then looks for the guard. That check compares commits, so a synchronized fork passes it: the repository the
recipe and the guard act on is the one `gh repo view` names, which `gh repo set-default` selects. It uses a fresh private folder, a worktree
at that commit and `python3 -I -B` (no `PYTHONPATH`, user site or current folder, no bytecode writes; the
guard puts its own folder on `sys.path` itself; the Python installation and its system site are trusted
prerequisites), and keeps the guard's exit code through the cleanup. Every setup failure exits 1, a `gh`
that exits 4 for a login included; exit 4 means only that the default branch's tree has no guard (use
`merge-work`), and any exit code the guard never uses is reported as 3. The repository and its default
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
   `merge_policy: agent` or `merge_policy: owner` (the key may be quoted), with no indented line continuing
   it. Top-level forms the guard does not read are refused before it chooses a policy: a `?` complex key, a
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

Right before the merge call it polls the pull request to its final state and then reads the default branch
again. The pull request must pass every pull-request condition again (open, not a draft, the same head
repository, branch and commit, the same base, the same `changed_files` count, `mergeable_state` clean,
polled again while unknown), its `base.sha` must be the commit the policy and the sensitive paths were read
at, and the default branch's head, read after the last poll, must still be that commit; otherwise it
refuses and says to rerun it. So the policy cannot change during the final poll.

The reviewer records the manifest from the diff it reviewed with one documented command: it runs Python with
`-I -B` (nothing from the reviewed checkout is imported), makes a fresh private folder with `mktemp -d` under
`MANIFEST_DIR` (default `${TMPDIR:-/tmp}`), outside the checkout, so two reviews of the same pull request,
base and head never share a file, and prints the manifest's path, which the reviewer hands off as it is. It
reads `git diff --name-only -z <base sha>...<head sha>`, stops on a git error or a current filename holding
a line break (a rename's old path is not in the manifest) and then removes the folder and leaves no manifest,
and otherwise writes the names literally (quotes, backslashes and tabs included),
sorted, one per line and nothing else, the two shas in the file name. No shipped file makes the manifest
from the pull request's live file list, and the guard's help points to the reviewer's command.
Before it posts `agent-review` it runs the documented reconcile block: it saves every page of the pull
request's live file list as GitHub sent it first, so a failed read exits non-zero instead of reporting a
match; it reads the pull request before and after the list. Then `python3 -I -B` checks what the guard
checks: the head is the reviewed head in both reads and `changed_files` did not change; at least one page
came back; each record has a filename, and a renamed or copied one a non-empty old path; no filename or old
path holds CR or LF, which would otherwise pose as two reviewed paths once written one per line; there are
fewer than 3000 records (GitHub stops listing there, so a 3001-file pull request whose manifest holds the
3000 listed paths would otherwise compare equal); and the distinct names number `changed_files`. Only then
does it write the names, sort them by byte and compare. A caller-supplied `MANIFEST_DIR` must be outside the
checkout. On a difference or a failed read it reviews the difference first, or does
not post. The manual gate reads in the GitHub reference (files, check runs, statuses) use `--paginate`, and
the manual status read says that only the newest `agent-review` counts, the context compared without regard
to case as the guard does, even a failure above an older success. The guard compares the manifest with the live list again.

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
- Bad: the guard adds about 830 lines of shipped Python, and its tests about 1,130 lines here; it needs `gh`, a
  clone whose remote names the repository and a clean checkout of the default branch to run from, and it
  needs **Automatically delete head branches** on and the default branch named as the workflow's push branch; it binds the required check to the GitHub Actions app on github.com, so on
  another GitHub host it refuses until the constant is changed. It cannot tell who posted `agent-review`
  or whether the review was honest, cannot see the owner's grant, and does not stop a token with admin
  rights from merging around it.
- Neutral: GitHub reports no line count for a binary file, so the guard counts it as 0 lines, as the bash
  guard does; `review_tier.py` counts it as Tier 2 and stays the stricter. A read that fails after the merge
  exits 3, not 1, because the merge has happened. The bash guard turns a literal `__DOUBLESTAR__` inside a
  `*` pattern into `**`, and `parse_patterns` trims Unicode whitespace the bash guard keeps, so on such a
  list the bash guard would be stricter than `review_tier.py`; the shipped guard refuses those lists rather
  than compute a floor below the bash guard's, and a test checks each refusal, U+00A0 among them. `review_tier.py` and the bash guard are unchanged. Projects without the `github` module are unchanged: the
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
