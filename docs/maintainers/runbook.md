# Maintainer runbook

How to work on this repository. The rules and decisions behind it are in [decisions.md](decisions.md); the hard
rules are in [AGENTS.md](../../AGENTS.md). Commands use `gh api` (the REST API) so they work from any shell.

## Set up and test
```
python3.13 -m venv ../roat-venv && . ../roat-venv/bin/activate
python -m pip install -r requirements-dev.txt
export PYTHONDONTWRITEBYTECODE=1
python -B -m pytest tests/test_repo_governance.py -q -p no:cacheprovider
```
The full suite runs in CI, not on a maintainer's machine. Open a draft PR early; each push runs `test.yml` on the
merge with `main`. Read the result for the pushed head with `.github/scripts/ci_result.sh`: it waits for the run of
that exact commit and reports `ci-gate` (exit 0 pass, 1 fail with the failing tests and log tail, 2 cancelled,
3 no run). Do not use `gh pr checks --watch`: it also waits for `agent-review`. `tests/conftest.py` refuses a
whole-suite run (a directory, or every test module) outside GitHub Actions; `ROAT_ALLOW_FULL_SUITE=1` overrides it only when the owner asks. It
catches accidents, not a deliberate opt-out: `--noconftest` skips it like the escape, so do not use it.
Locally, name the test files or tests you need. `pytest.ini` limits a bare `pytest` to `tests/` and sets no
xdist flags, so a local run is serial; add `-n 2` at most. CI passes `-n auto --maxprocesses 8 --dist worksteal`
itself. Root-only tool tests are exercised through a generated project. See
[test performance](test-performance.md#reproduce) for current timings and focused runs.
Try a branch by hand from the template checkout. Pass `--vcs-ref HEAD` to test the branch's committed contents.
Set `default_probe`, `full_probe` and `full_agent_probe` to fresh destinations outside the checkout:

```bash
python -m copier copy --defaults --trust --vcs-ref HEAD \
  --data project_name=DefaultProbe . "$default_probe"
python -m copier copy --defaults --trust --vcs-ref HEAD \
  --data project_name=FullProbe --data profile=full . "$full_probe"
python -m copier copy --defaults --trust --vcs-ref HEAD \
  --data project_name=FullAgentProbe --data profile=full --data merge_policy=agent . "$full_agent_probe"
for probe in "$default_probe" "$full_probe" "$full_agent_probe"; do
  (cd "$probe" && python -B tools/check.py --strict)
  (cd "$probe" && python -B tools/sync_indexes.py --check)
  (cd "$probe" && python -B tools/sync_agents.py --check)
done
(cd "$full_agent_probe" && python -B tools/eval_harness.py --verify-fixtures)
mkdir -p "$full_agent_probe/tools/tests"
cp tool-tests/test_tools.py tool-tests/test_eval_harness.py "$full_agent_probe/tools/tests/"
(cd "$full_agent_probe" && python -B -m unittest discover -s tools/tests)
```

For a lean probe, use `--data profile=lean` and run the health and sync checks.

## Gotchas
- **Commit before you test.** The suite and `--vcs-ref HEAD` generate from the committed `HEAD`, so uncommitted
  changes are not tested. Do not switch branch, amend or rebase while a local test or probe runs.
- **Keep scratch files out of the repo:** the venv, probe projects and notes live in a folder outside it.
  `PYTHONDONTWRITEBYTECODE=1` keeps `__pycache__` folders out of the source and probe projects.
- **Do not trust a check that ends in a counting pipe** (`grep -c`, `wc -l`): if the first command fails it still
  prints 0. Use a command with an exit code (`git diff --quiet ... && echo ok`).
- **CI goes stale when `main` moves.** The `pull_request` run tests the merge with the `main` of that moment, and
  `gh run rerun` reuses that old merge commit. For a PR with a green `agent-review`, close and reopen it
  (`gh pr close <N> && gh pr reopen <N>`): the `reopened` run tests the merge with the current `main` on the same
  head, so the review status stays current. Then read the result with `.github/scripts/ci_result.sh <head>`. If
  the merge conflicts, merge `origin/main` into the branch instead; that push makes `agent-review` stale.
- **`mergeable_state` reads `unknown` or null for a while** after `main` moves, and is null in the list endpoint.
  Read the single PR (`pulls/<N>`) and poll every 10 seconds, up to about 2 minutes.
- **A push makes `agent-review` stale.** Say so on the PR first; a PR comment or a description edit does not make it current again.
- **Reading Dependabot PR failures:** `gh api repos/The-Urcydo/Role-Oriented-Agent-Template/actions/jobs/<job id>/logs` shows
  the log of a failed job. A floor above the Python floor shows up as a `pip install` failure.

## Change a CI job name or the matrix
A required check cannot be renamed or removed in the PR that needs it to merge: the PR would wait for a check that
never appears. The matrix is safe to change because the ruleset requires `ci-gate`, not the matrix names.
1. Change the matrix freely; `ci-gate` keeps its name. Update `EXPECTED_CI_CHECKS` in
   `tests/test_repo_governance.py` in the same PR (it lists every name `test.yml` produces).
2. To rename `ci-gate` or add another required check: add the new job first in one PR and merge it; the owner then
   edits the ruleset in the GitHub UI; only then change or remove the old job.
3. To change the Python floor: edit the matrix, the README (badge, Quick start, Tooling row), `CONTRIBUTING.md`
   and `template/.github/workflows/check.yml` together; `tests/test_supported_versions.py` fails if one is missed.
   Release as a breaking change.

## Edit the protected paths
Adding or removing a harness path is a two-place edit in one PR, because the governance test compares them:
1. the path lines of `.github/CODEOWNERS` (a directory needs a directory line, for example `/.github/workflows/`,
   and no separate line for a file inside it);
2. the first line of `AGENTS.md` rule 3 (keep the list on that one line; do not wrap it).

The PR is Tier 2: a reviewer from a different vendor than the builder, plus a security lens, posts
`agent-review` on its latest head.

## Review a PR
Use a separate worktree, not your working folder.
1. Read `AGENTS.md`, then the PR description. List the files with
   `gh api repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<N>/files --jq '.[].filename'`; they must match the description.
2. Check the head out in a worktree. Read the full-suite result from CI (`.github/scripts/ci_result.sh <head>`
   must exit 0); do not run the full suite locally. Run the governance test and any named tests the change needs
   there, and, if `template/` changed, the probe checks above, one probe at a time.
3. For **any** change under `template/`, generate one project from `main` and one from the PR head with identical
   answers and `diff -ru` the two generated trees. Read the diff as a new project would: nothing that belongs to the
   template repository (maintainer changelog entries, release headings, internal notes) may land in a fresh project.
   A root test pins the generated `CHANGELOG.md` to its pristine entry. Inspect the rest of the generated diff.
4. Confirm no protected path changed outside the plan, and that the description's numbers match (recount them).
5. Report what passed, what is missing and the decisions only the owner can make. Do not post `agent-review`
   unless you are the assigned reviewer, and do not merge.

## Review habits
Each of these found a real defect in an earlier PR.
- **Recount before you write.** Re-measure every number (files, lines, tests, sizes) before it goes into a PR body,
  commit message or note. Compare removed lines with `git diff --shortstat`: `grep -E '^-[^-]'` hides removed bullets.
- **Tests first, and watch them fail** on unchanged code for the right reason. A test that asserts something is
  absent passes trivially; say so.
- **Attack new validation with odd inputs** (list, boolean, number, empty, wrong type), and run the same input on
  untouched `main` before calling a crash yours.
- **Attack a grader** that reads a path an agent controls with an absolute path and `../`; attack one that checks a
  cited file "states the number" with a file that only contains the digits.
- **A rule must hold in the consumer too.** When `check.py` rejects an input, run the same input through the tool
  that consumes it (for example `sync_agents.py`).
- **Mutation-test new rules:** remove one at a time, expect a test to fail, and check the unmutated baseline passes
  first. A guard that generates from the committed `HEAD` cannot see a working-tree mutation: use a copy.
- **Run new tests with an optional module cut** (`remove_module.py <module> --apply`).
- **Do not state a source more strongly than it says:** re-read the sentence in the docs before it goes into an ADR,
  a test comment or a commit message.
- **Charter text has exceptions:** re-read `never`, `done_when` and `escalate_when` against the steps.

## Merge
Follow [ADR 0017](../decisions/0017-agent-review-replaces-owner-approval.md). A merge needs a successful
`ci-gate` and a successful `agent-review` commit status on the exact head; required approvals are zero.
Only a head branch in this repository is eligible.

The reviewer posts the status after the review its tier requires, naming the tier and the reviewer:
```
head=$(gh api repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<N> --jq .head.sha)
gh api -X POST "repos/The-Urcydo/Role-Oriented-Agent-Template/statuses/$head" \
  -f state=success -f context=agent-review \
  -f description="tier=<0|1|2> reviewer=<vendor>/<model>"
```
The description is capped at 140 characters. The orchestrator never posts this status. A push makes it
stale; the reviewer reads the new head and posts a new status. For a blocking finding, the reviewer
posts `state=failure` or leaves the status absent.

The tier is computed from the diff. Run the review-tier tool to get it and the reasons:
```
python3 template/tools/review_tier.py --base origin/main --sensitive .github/sensitive-paths.txt
```
The guard computes the same floor from GitHub's changed files: a sensitive path, a deleted or renamed
file (a rename is a deletion plus an addition, and both paths are matched), or more than 300 changed
lines needs Tier 2; a non-Markdown file (the old path of a rename or copy counts too) or more than 50
changed lines needs at least Tier 1, so Tier 0 is Markdown-only. It refuses a status below that floor.
The list of sensitive paths is `.github/sensitive-paths.txt`, read from trusted `main` by the guard and
from the working tree by the tool. A parity test in `tests/test_merge_guard.py` feeds both the same
files and lists, so they agree. The one known difference: a binary file counts as over 300 lines in
the tool, and GitHub gives the guard no line count for it, so the tool is the stricter.

The orchestrator merges through the guard:
```
gh api --paginate repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<N>/files --jq '.[].filename' | sort > /tmp/reviewed-files.txt
.github/scripts/merge_guarded.sh <N> <reviewed head sha> /tmp/reviewed-files.txt
```
Run the guard from a verified checkout with the canonical remote and normal `origin/main` tracking. It
fetches main and reads the unique agent-review merge-policy record from the resolved commit, so a stale
local policy cannot change the trailer. The files file must list exactly the changed files the reviewer
saw; the guard refuses a file name containing a newline or carriage return, which a line-per-file list
cannot represent. Exit codes:
- **0:** merged and verified: two parents, branch deleted, `ci-gate` green on `main`.
- **2:** refused; the `REFUSE:` line says why. Nothing was merged: the guard either refused before calling merge,
  or GitHub declined the merge. Fix the cause and retry, or leave it to the owner.
- **1:** a GitHub read or call failed. Read the PR before retrying; a failed merge call may or may not have merged.
- **3:** merged, but a post-merge check failed. Do not retry or force anything: check the branch and `main` CI by
  hand and tell the owner.

The guard checks, in order: the PR is open, not a draft and on a branch of this repository; base `main`; head equals
the reviewed commit; the changed-file list equals the reviewed list (fewer than 3000 entries, no name containing a
newline or carriage return); exactly one regular agent-review merge-policy record and a non-empty sensitive-path list on
trusted main; the latest run of every check is completed success, neutral or skipped and `ci-gate` is completed success;
the `agent-review` commit status on the head is success, names a tier and a reviewer, and is not below the tier floor
computed from the changed files; and `mergeable_state` is clean. Then it merges with
`merge_method=merge`, pins `sha=<head>`, appends `Delegated-under: ADR-0017`, and verifies the result.

Without the guard, the owner merges in the UI. For the manual API path, right before merging re-read the live PR:
```
gh api repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<N> --jq '{state,base:.base.ref,head:.head.sha,mergeable_state}'
gh api --paginate repos/The-Urcydo/Role-Oriented-Agent-Template/commits/<head>/check-runs --jq '.check_runs[] | [.name,.conclusion] | @tsv'
gh api repos/The-Urcydo/Role-Oriented-Agent-Template/commits/<head>/status \
  --jq '{state,statuses:[.statuses[]|{context,state,description}]}'
```
Merge only if all of this holds: the PR is open on `main`; its head is the one you reviewed and the file list is
unchanged; `ci-gate` and `agent-review` are green on that head; every other check is completed green, neutral or
skipped; `mergeable_state` is `clean`. Then merge with a merge commit pinned to the head, so the call fails if
anything was pushed after the review:
```
gh api -X PUT repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<N>/merge -f merge_method=merge -f sha=<head>
```
To record the review, add `-F commit_message=@<file>`. Afterwards check that the branch was deleted
(`git ls-remote --exit-code --heads origin <branch>` exits 2) and that the `test` workflow on `main` succeeded.

## Dependabot PRs
Read the PR before posting `agent-review`. Check the changed file, `template (3.13)` and the package's `Requires-Python`
against the floor. To close one the owner does not want: comment why (and that `@dependabot reopen` brings it
back), then `gh api -X PATCH repos/The-Urcydo/Role-Oriented-Agent-Template/pulls/<N> -f state=closed`.

## Check live rulesets

Read the repository's rulesets, including inherited rulesets, before relying on a live control.

```bash
gh api --paginate 'repos/The-Urcydo/Role-Oriented-Agent-Template/rulesets?includes_parents=true' \
  --jq '.[] | [.name, .target, .enforcement, ._links.self.href] | @tsv'
```

Find `protect-main` by name. Open the matching ruleset in GitHub or query the ruleset URL from
its response to inspect the required checks. For release tags, check active rulesets targeting
`tag` and their matching refs. The owner manages live settings. The
[optional generated-project tag ruleset](../../template/.github/rulesets/protect-release-tags.json)
is part of the `github` module and takes effect only if a generated project's owner imports it.

## Release

1. Follow [ADR 0012](../decisions/0012-start-releases-at-v0-1-0.md) and
   [ADR 0019](../decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md). The owner authorizes
   the release after the required checks and golden eval evidence are accounted for. Verify that all PRs to
   ship are merged and required checks passed on the exact `main` commit to be tagged. Record the golden
   fixture results and the status of live agent runs. The [eval guide](../../template/agents/evals/README.md)
   explains what each kind of evidence covers.
2. Write the release notes in `release-notes/vX.Y.Z.md` (one file per tag, written before the tag exists). Put
   breaking changes first, with the affected paths and the exact manual steps. For a breaking release, run those steps on a project generated
   from the previous tag before tagging, and paste the result in the PR that adds the notes. From the template
   checkout, with `probe` set to a new directory outside it (the absolute `"$PWD"` matters: a relative source
   path is recorded in the probe and breaks `copier update` there):

   ```bash
   python -m copier copy --defaults --trust --vcs-ref <previous tag> --data project_name=Probe --data profile=full "$PWD" "$probe"
   git -C "$probe" init -q && git -C "$probe" add -A && git -C "$probe" commit -qm "Probe at <previous tag>"
   # add open items of the old shape with the old tools, and commit them
   (cd "$probe" && python -m copier update --defaults --trust --vcs-ref <release commit>)
   # follow the notes literally, then:
   (cd "$probe" && python -B tools/check.py --strict)
   ```

   A Copier migration is optional (ADR 0019): ship one only when it is cheap and safe, and then test
   that it updates a real generated project across the change.
3. Compare the pins in `template/.github/workflows/` with `.github/workflows/` and bump by hand where they differ.
   `workflow-lint` lints both sets. [Check live rulesets](#check-live-rulesets) for tag controls.
4. The owner creates and pushes the annotated tag on the verified merge commit. Treat a published tag as
   permanent. Keep its annotation to a summary line and one short paragraph. Set `release_sha` to the full
   verified commit SHA and substitute the release version for `vX.Y.Z`.

   ```bash
   git tag -a vX.Y.Z "$release_sha" -m "vX.Y.Z: short summary" -m "One short paragraph: what changed for generated projects."
   git push origin vX.Y.Z
   ```

5. The owner publishes the GitHub release with the notes from `release-notes/vX.Y.Z.md`, without its
   `## For the maintainer` section. Set `notes` to a new file path outside the checkout:

   ```bash
   sed '/^## For the maintainer/,$d' docs/maintainers/release-notes/vX.Y.Z.md > "$notes"
   gh release create vX.Y.Z --verify-tag --title "vX.Y.Z" --notes-file "$notes"
   ```

   `.github/release.yml` can draft notes from PR labels instead (`--generate-notes`). Keep the generated
   project's `template/CHANGELOG.md` seed pristine.
6. The root README's Quick start uses the latest release by default and names a tag only to show how to pin
   one. Keep `--vcs-ref HEAD` for branch probes, which belong in this runbook. If the Python floor or CI
   policy changed, update `CONTRIBUTING.md` and the notes in the same release.
