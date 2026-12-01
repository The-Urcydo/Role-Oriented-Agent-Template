---
title: Fold the harness into four roles
type: decision
status: accepted
summary: The harness has four roles (advisor, orchestrator, builder, reviewer); planner, scribe, architect, researcher and security fold into them, and a review-tier tool computes the minimum tier from a diff.
date: 2026-12-02
decision_makers: human
supersedes: ["0006", "0016"]
replaces: []
---
# 0018: Fold the harness into four roles

## Context and problem statement

[ADR 0006](0006-keep-the-role-roster-and-admission-test.md) keeps eight roles: orchestrator, planner,
builder, reviewer, a conditional scribe, an architect, a callable researcher and an optional security
role. It was written when the owner approved every change and the roles described who touches a work
item. Two records since then change what the roster has to express:

- [ADR 0017](0017-agent-review-replaces-owner-approval.md) removes the owner from the per-pull-request
  path. The owner now confirms a shared understanding with an advisor; agents implement, review and
  merge. The chain of command is owner, advisor, orchestrator, then builder and reviewer.
- The `advisor` and `orchestrate-work` skills exist, so the chain is already how work runs. The
  proposed [ADR 0016](0016-delegate-authority-by-grant.md) kept the planner and called the advisor "a
  kind of session", which no longer matches it.

The eight-role roster has costs the chain does not need. The planner and the orchestrator hold
adjacent steps of one flow. The scribe runs only when a handoff line says so. The researcher owns one
file and hands its answer to a caller that keeps the item. Security is a module whose role takes a
separate session and a hand-over round trip for a second reading of the diff the reviewer already
holds. Every extra role is a charter to read, a handoff to write and a session to start.

Which roles does the harness keep, and where does the work of each removed role go?

## Decision drivers

- The roster should mirror the chain of command: one role that talks to the owner, one that delivers,
  and the maker and checker of the change.
- Every role passes the admission test of ADR 0006, and a method that is not a role stays a skill
  ([ADR 0008](0008-separate-charter-routing-from-skill-method.md)).
- Fewer handoffs and fewer sessions for the same quality of review.
- Review stays independent: the checker never is the maker, and a security reading stays independent
  of the builder.
- Security review must exist in every project, not only in one that kept an optional module.
- The review-tier rules of ADR 0017 need an implementation that the guard and the agents agree with.

## Considered options

- Keep eight roles and add the advisor as a ninth.
- Keep ADR 0016: the advisor is a kind of session, not a role, and the planner stays.
- Four roles: advisor, orchestrator, builder and reviewer, with the other roles folded into them.
- Two roles, a maker and a checker, and everything else as skills.

## Decision outcome

Chosen option: "Four roles", because it matches the chain of command, every role passes the admission
test on its own merits, and each folded role keeps its method as a skill, a lens or an owned file.

### The roster

| Role | Is | Owns |
|---|---|---|
| `advisor` | The only role that talks to the owner. Shapes a shared understanding, writes the confirmed brief, records decisions, keeps the harness sound | `docs/decisions/`, `agents/`, `design.md` |
| `orchestrator` | Turns a request or a brief into briefed items, dispatches builders and reviewers, keeps the docs and changelog true, merges as the project's merge policy allows | `work/`, `docs/` except `docs/decisions/`, `CHANGELOG.md`, `brief.md`, `plan.md`, `tasks.md`, `research.md` |
| `builder` | Implements an item exactly as briefed and never merges | the code folders and `tools/` |
| `reviewer` | Verifies independently, applies the security lens when the brief requires one, routes the item on | `review.md`, `security-review.md`, `docs/security/`, `agents/evals/` |

The owner approves only the shared understanding. The advisor is both a role and a skill. The
`advisor` skill is the method of a session the owner starts: modes, questions, spawning. The role is
the charter: it owns `docs/decisions/` and `agents/`, it is the maker of the brief that the orchestrator
executes, and its `never` list says it builds nothing and merges nothing.

### Where each old role went

| Old role | Now | Why it folds |
|---|---|---|
| planner | The orchestrator: `brief.md`, `plan.md`, `tasks.md`, the `new-work-item` and `plan-work` skills | It held the step before dispatch in the same flow; a separate session added a handoff and no new access or independence |
| scribe | The orchestrator: `docs/` except `docs/decisions/`, `CHANGELOG.md`, the `write-doc` skill | It ran only when the builder's line asked; after `verified` the orchestrator is the default owner and reads that line |
| architect | The advisor: `docs/decisions/`, `agents/`, `design.md`, the `record-decision`, `write-skill` and `tailor-template` skills | Same ownership, and the decisions it records are the ones the advisor reaches with the owner |
| researcher | The `research-question` skill, shared by the advisor and the orchestrator; `research.md` is the orchestrator's item file | It returned its answer to a caller that kept the item and moved nothing: a method, not a role |
| security | A lens of the reviewer: the `review-security` skill and `security-review.md` ship in every project; the `security` module keeps only `docs/security/` and `SECURITY.md` | A second reading of the reviewer's own diff. It needs independence from the builder, which a fresh reviewer session gives, and no hand-over |

The state machine, the `handoff.md` file and the `write-handoff` skill are retained; only the docs-line
label changed. The builder's `Docs for the scribe:` line is now `Docs to update:` in `handoff.md`, the
light-item template and `write-handoff`: the reviewer checks it against the diff, and the orchestrator
acts on it after `verified`.

### The admission test, still in force

ADR 0006's test is restated, unchanged. Add a role only if it has at least one of:

1. exclusive ownership of paths or work-item files;
2. a different access level from its callers;
3. the checker half of a maker and checker pair;
4. work output large enough to need its own context window.

Any other method stays in the skill library. The test is necessary, not sufficient: a role that passes
it can still be better as a hat of its neighbor when one session does both steps of one flow. The four
kept roles pass it as follows.

| Role | Ownership | Access | Maker or checker | Own context |
|---|---|---|---|---|
| advisor | `docs/decisions/`, `agents/`, `design.md` | The only role that holds the owner's confirmation | Maker of the brief | A long dialogue with the owner |
| orchestrator | `work/`, `docs/`, the changelog, four item files | Merges, as the policy allows | Maker of briefs and docs | A fleet of builders and reviewers |
| builder | the code folders, `tools/` | Writes code | Maker of the change | A worktree per item |
| reviewer | `review.md`, `security-review.md` | `read-only` hint | The checker | A fresh session, from a different vendor at Tier 2 |

### Review tiers: the tool

ADR 0017 fixed the tiers and left the tool as follow-up work. `template/tools/review_tier.py` is that
tool. It reads `git diff --numstat` and `--name-status` for `<base>...<head>` and a list of sensitive
paths, and prints the minimum tier with its reasons, or JSON. One implementation serves this repository
(`.github/sensitive-paths.txt`) and every generated project (`agents/sensitive-paths.txt`). It follows
the rules of ADR 0017, and the clarifications below also bind the guard, which stays bash and jq:

- a binary file counts as over the 300-line limit;
- a rename is a deletion plus an addition, so it is Tier 2, and both of its paths are matched against
  the sensitive list and judged for Markdown;
- a pattern that ends in `/` is a directory prefix, also when it contains `*`; every regex character
  other than the stars is literal; `**` crosses directories and newlines.

[The guard tests](../../tests/test_merge_guard.py) feed the same changed files and sensitive lists to the
guard and to the tool and require the same tier, so the two cannot drift. GitHub reports no line
counts for a binary file, so the guard cannot apply the first rule; the tool is the stricter of the two
there.

### Consequences

- Good: four charters instead of eight; the roster mirrors the chain of command; a security reading
  needs no hand-over; research and documentation no longer wait for a session of their own; the tier of
  a change is a command, not a judgment.
- Bad: the orchestrator now writes briefs, keeps the docs and merges, so it is the busiest role; the
  reviewer carries two methods; the brief's author is the orchestrator for a request, so the rule that
  an author is never its only reviewer matters more ([review protocol](../../template/agents/protocols/review.md#independence)).
  A project generated from a released template (v0.1.0, v0.1.1) keeps eight charters until a later migration record.
- Neutral: the state machine, `handoff.md`, the owner's grant in `merge-work` and the Copier questions
  are unchanged. A simpler state machine, repo memory and a `merge_policy` question are later records.

### Confirmation

- [Template tests](../../tests/test_template.py) check that the lean, standard and full profiles and a
  custom profile without the `security` module each ship exactly the four roles, that no shipped file
  names a removed role, and that the security lens ships with every module choice.
- [Tool tests](../../tool-tests/test_tools.py) check the review-tier tool against a real git repository.
  The golden tasks `shared-research`, `security-lens` and `docs-after-verified` replace the three tasks
  of the removed roles, and `eval_harness.py --verify-fixtures` passes in a full project (the lean profile has no `evals` module).
- The [guard tests](../../tests/test_merge_guard.py) check the four tier-floor fixes and the parity with
  the tool.

## Pros and cons of the options

### Keep eight roles and add the advisor

- Good: nothing to migrate; every role keeps its charter.
- Bad: nine charters, with a planner and a scribe that cost a session each for work an orchestrator
  does in the same flow; the roster no longer mirrors the chain of command.

### Keep ADR 0016: the advisor is a kind of session

- Good: no new role; the admission test stays untouched.
- Bad: the advisor owns `docs/decisions/` and `agents/` and makes the brief. An owner without a role
  has no charter to check it against, and the architect's ownership would have no one who talks to the
  owner.

### Four roles

- Good: matches the chain; each role passes the admission test; methods stay in skills; security review
  is available in every project.
- Bad: heavier orchestrator and reviewer charters; a migration for projects generated earlier.

### Two roles, maker and checker

- Good: the smallest roster; independence is the whole rule.
- Bad: nobody owns the owner's confirmation or the dispatch, and the maker role holds ownership of
  everything.

## More information

- [ADR 0006](0006-keep-the-role-roster-and-admission-test.md), whose roster this record replaces and
  whose admission test it keeps; [ADR 0016](0016-delegate-authority-by-grant.md), which it supersedes.
  The grant protocol that 0016 described stays in the shipped escalation protocol and in `merge-work`;
  the later `merge_policy` change decides what it becomes.
- [ADR 0007](0007-use-flat-skills-and-charter-skill-lists.md) and
  [ADR 0008](0008-separate-charter-routing-from-skill-method.md), which keep the flat skill library and
  the line between charter and skill.
- [ADR 0017](0017-agent-review-replaces-owner-approval.md), whose tiers the tool implements.
- [Dispatch and charters](../../template/agents/README.md) and the
  [review tiers](../../template/agents/skills/orchestrate-work/references/review-tiers.md).
