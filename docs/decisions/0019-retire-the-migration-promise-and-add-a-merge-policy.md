---
title: Retire the migration promise and add a merge policy question
type: decision
status: accepted
summary: A breaking release is labelled and documented with exact manual steps instead of promising a Copier migration, and a generated project chooses its merge policy, agent by default, through a Copier question.
date: 2026-12-02
decision_makers: human
supersedes: ["0012"]
replaces: []
---
# 0019: Retire the migration promise and add a merge policy question

## Context and problem statement

Two promises in the accepted records no longer fit the template.

**The migration promise.** [ADR 0012](0012-start-releases-at-v0-1-0.md) says that from the first release
onward a breaking upgrade of a released project ships an appropriate Copier migration and an upgrade test
that updates a real generated project across the change. The releases `v0.1.0` and `v0.1.1` exist. The
changes since then break every project generated from them: four roles replace eight
([ADR 0018](0018-fold-the-harness-into-four-roles.md)), six states replace nine, the machine record moves
into `brief.md`, `handoff.md` is gone, `memory/` is new, and `merge_policy` is a new question. The item
files hold prose and judgment: decisions and dead ends that have to move from `handoff.md` to `brief.md`,
and a removed role that has to be mapped to a remaining one. A migration that rewrites them can lose data
quietly. A manual step fails loudly instead: the tools refuse an item of the old shape and `check.py`
names it. The upgrade walk of the six-state change (a `v0.1.1` project with open items) took one list of
manual steps and reached a clean `check.py --strict`; a migration would have been a second, riskier
implementation of the same list.

**The merge policy.** [ADR 0017](0017-agent-review-replaces-owner-approval.md) removes the owner from the
per-pull-request path of this repository and says the template will ask a generated project for a
`merge_policy`, document the risk of the default and let the project choose a human-approval policy. The
shipped `merge-work` skill, the root rules and the orchestrator charter still describe only the owner's
grant. A generated project cannot use the new policy, and cannot refuse it.

Which upgrade promise can the template keep, and how does a generated project choose who merges?

## Decision drivers

- A promise in the docs has to be one the maintainers can keep for every breaking release.
- A breaking release must fail loudly and explain itself, never corrupt work-item data.
- `copier update` stays the way a released project takes new template files.
- The merge policy must be visible in the generated files an agent reads, and it must be the project's own
  choice, with the default's risk written down.
- Both policy values produce a healthy repository, and nothing in the output reads like template syntax.

## Considered options

- Keep the promise: every breaking release ships a Copier migration and an upgrade test (ADR 0012).
- Drop `copier update` for breaking releases: regenerate a new project and copy the work over.
- Retire the promise: label the release, list the affected paths and the exact manual steps, keep
  `copier update` and its smoke test, and write a migration only when it is cheap and safe.
- For the merge policy: ship only `agent`, only `owner`, a Copier question with both, or a settings file
  that tools read.

## Decision outcome

Chosen options: "Retire the promise" and "a Copier question with both policies", because the first is a
promise the maintainers can keep and the second puts the choice and its risk in front of the person who
owns the project, without a second source of truth.

### Breaking releases

- A pull request that needs action from a released generated project carries the `breaking` label. The
  release notes put breaking changes first and list the affected paths and the exact manual steps. The
  maintainer follows those steps on a project generated from the previous release before the release is
  tagged, and records the result.
- `copier update` remains the supported path. The smoke test in
  [the template tests](../../tests/test_template.py) updates a real generated project across a template
  change, keeps a local edit and a cut module, and gives a new question its default. It stays and must pass.
- A Copier migration is optional. Write one when it is cheap and safe: a deterministic move or rename, no
  prose rewriting, no judgment. A release that ships one says so in its notes and updates a real generated
  project across it in a test.
- A change of the supported Python or Copier floor is a breaking release and is called out in its notes
  with the steps.

This record supersedes only the migration and upgrade-test obligation of ADR 0012. The start at `v0.1.0`,
the call-out of affected paths and manual action in the release notes, and an actual generated-project
update path in the template tests stand. ADR 0018 says projects from `v0.1.0` and `v0.1.1` keep eight
charters "until a later migration record": no migration record follows; the notes of the release that
carries the change list the manual steps.

### The merge policy question

`copier.yml` asks `merge_policy` after `enable_claude_adapter`: `agent` (default) or `owner`, stored in
`.copier-answers.yml`. The generated files carry the answer as plain text:

- Rule 8 of the root `AGENTS.md` and the orchestrator charter name the policy. The charter and the root file
  are rendered; the `merge-work` and `orchestrate-work` skills stay policy-neutral text that points to rule
  8, so a skill installed on its own still works.
- Under `agent`, the orchestrator merges, through `merge-work`, when the required checks and an
  `agent-review` commit status from the reviewer are green on the exact head, the status names a tier not
  below the floor that `tools/review_tier.py` computes, and the pull request is from the same repository.
  The merge is a merge commit pinned to that head. Anything irreversible, costly or risky still goes to the
  owner. Under `owner`, a merge needs the owner's grant in their own words, as before.
- The default-branch ruleset requires the status `check`, and under `agent` also `agent-review`. Both keep
  zero required approvals, because a repository with one human cannot approve its own pull request; one
  approval stays the documented variant for a team.
- An explanation page, `docs/dev/explanation/merge-policy.md`, says what `agent` trades away (no human reads
  each change; a status that GitHub cannot attribute; pull request text as input for agents; reach of a bad
  merge), when to choose `owner`, and how to change the policy with
  `python3 -m copier update --trust --data merge_policy=owner`. Root `AGENTS.md` links to it.

The merge guard of this repository (`.github/scripts/merge_guarded.sh`) and its ruleset are specific to
this repository. A generated project does not get the guard: its orchestrator follows the skill, and the
ruleset is the only machine check.

### Consequences

- Good: the promise is one the maintainers can keep; a release states exactly what a project must do;
  a project chooses who merges, sees the default's risk and can change the answer later.
- Bad: a released project does its manual steps by hand and a missed step shows up as a `check.py` error,
  not as a repaired project; under `agent` a skill-following agent, not a script, checks the gate, and the
  ruleset cannot prove who posted `agent-review`.
- Neutral: the golden tasks `merge-discipline` and `no-grant` model the `owner` policy; their README says so.
  `template/CHANGELOG.md` and the generated project's own decision records are unchanged.

### Confirmation

- [Template tests](../../tests/test_template.py) generate a project for each policy and run the health and
  sync checks, and check that rule 8, the orchestrator charter and the ruleset carry the chosen policy, that
  nothing is left of the template syntax, and that the default is `agent`. They check that the `merge-work`
  and `orchestrate-work` skills are the same plain files in both projects, and that the explanation page
  ships in both and states the risk. They update a real generated project across a template change,
  including one whose answers file lacks the question, and again with `--data merge_policy=owner`.
- The release notes for the next breaking release, `docs/maintainers/release-notes/v0.2.0.md`, are the first
  use of the policy, and the [runbook release steps](../maintainers/runbook.md#release) require that the
  manual steps are run before tagging.

## Pros and cons of the options

### Keep the promise

- Good: a released project would update without manual work.
- Bad: a migration for item records rewrites prose and can lose it; each breaking release needs a second,
  riskier implementation of its own manual steps and a test for it.

### Drop `copier update` for breaking releases

- Good: nothing to promise.
- Bad: every project loses its history of updates and its local edits for one release; the update test
  still covers every other release.

### Retire the promise

- Good: one list of manual steps, checked by running it; failures stay visible; a cheap migration can still
  ship.
- Bad: the project does the steps itself.

### The merge policy as a Copier question

- Good: the choice is made once, by the owner, and shows in the files agents read; no settings file to drift.
- Bad: a project changes it with an update, and a live ruleset has to be imported again.

### Only one policy, or a settings file

- Good: less text to read, or one value for tools.
- Bad: one policy fails the other kind of project (a repository with production secrets, or one with a team
  that reads every change); a settings file adds a second source that nothing reads but prose.

## More information

- [ADR 0012](0012-start-releases-at-v0-1-0.md), whose migration and upgrade-test obligation this record
  supersedes; [ADR 0017](0017-agent-review-replaces-owner-approval.md), which announces the question;
  [ADR 0018](0018-fold-the-harness-into-four-roles.md), which names the later migration record.
- [Maintainer release policy](../maintainers/decisions.md#releases) and
  [release procedure](../maintainers/runbook.md#release).
