---
title: Lifecycle protocol
type: reference
status: active
summary: The six-state work-item machine, what each move requires, and the machine record that transition.py writes into the item's front matter.
owner_role: advisor
---
# Lifecycle protocol

A session ends and a fresh one starts with no memory. What it needs is in three places: the brief (goal, acceptance criteria, `do_not`), the machine record in the same file's front matter, and the pull request description. `tools/transition.py` enforces the moves below and writes the record.

## States and allowed moves

| From | Can move to |
|---|---|
| `todo` | `doing`, `blocked`, `canceled` |
| `doing` | `review`, `todo`, `blocked`, `canceled` |
| `review` | `done`, `doing`, `todo`, `blocked`, `canceled` |
| `blocked` | `todo`, `doing`, `canceled` |
| `done` | (final; archive it) |
| `canceled` | (final; archive it) |

An item is created in `todo`, owned by the orchestrator, who writes the brief and then hands it on in place (`--owner builder`). The builder picks it up by moving it to `doing`. `review` goes back to `doing` for fixes, or to `todo` to re-plan. `done` means reviewed and accepted, docs included: its owner, the orchestrator, merges as the project's merge policy allows and archives it. `canceled` is for work dropped without shipping; give the reason in `--next`.

If the brief calls for a design or ADR, the advisor provides it before the builder starts.

The orchestrator resolves a `blocked` item or asks the human as `agents/protocols/escalation.md` directs.

Idle is not a state. `python3 tools/check.py` prints a note for every active item (`todo`, `doing`, `review`, `blocked`) not updated for 14 days; the note never fails the check. Treat an idle item's claims as untrusted: re-verify them before acting, then continue, re-plan or cancel it.

## Rules enforced on every move

1. Every status change needs `--by <role>`. Every status except `done` needs `--next`: one sentence saying what the next role does, or why the item is `blocked` or `canceled`. If several roles must act, name the first.
2. `review` and `done` need evidence in the record (commands run, links), not assertions.
3. The next owner defaults to the role in the dispatch table in `agents/README.md`. Override it with `--owner`.
4. `done` is refused when the brief's Security review section says `required` and the item folder has no `security-review.md`. The template placeholder is not a decision, and a brief with no section does not block. Full items only.

## The machine record

`transition.py` writes these keys into the item's front matter. Nobody edits them by hand, and `check.py` validates them.

| Key | Written when | Value |
|---|---|---|
| `built_by` | the item first enters `doing` | `--by`; never overwritten |
| `built_agent` | the same move, with `--agent` | `<vendor>/<model>` |
| `reviewed_by` | `done` | `--by` |
| `reviewed_agent` | `done`, with `--agent` | `<vendor>/<model>` |
| `review_tier` | `done` | `--tier` 0, 1 or 2: the tier the change got (`agents/skills/orchestrate-work/references/review-tiers.md`) |

`done` comes only from `review`, and needs `--tier` and evidence. At Tier 1 and 2 `reviewed_by` must differ from `built_by` and a full item needs `review.md`. When both agents are recorded, Tier 1 refuses the same agent and Tier 2 the same vendor (the part of `<vendor>/<model>` before the first `/`, compared without regard to case). Tier 0 is the builder's self-check: the builder may mark its own item `done`, and no `review.md` is required.

The record is an audit aid, like the `agent-review` status: `--by` and `--agent` are self-declared, so it shows who claimed to build and review at which tier, not proof of identity. Compare it with the sessions' own records when it matters.

## Front matter

```yaml
id: 2026-11-01-add-login        # must equal the folder name
title: Add login
status: review
owner_role: reviewer            # who must act next
next_action: Verify criteria 1-4 against branch item/2026-11-01-add-login
do_not: [re-open the storage decision, touch infra/]
evidence: [python3 tools/check.py, python3 -m unittest]
created: 2026-11-01
updated: 2026-11-02
built_by: builder               # the keys of the machine record follow
```

A full item holds it at the top of `brief.md`; a light item at the top of its single file. `do_not` binds the next role: replace it with your own list when you hand on.

## Who writes what

The body of `brief.md` is the orchestrator's. Every other item file belongs to the roles that list it in `item_files`. Decisions made and dead ends go in the pull request description, not in the item: one that outlives the item goes to `memory/` (or an ADR when it has real alternatives). The record travels with the item: if the work moves to another branch or worktree, `brief.md` moves with it.

To change only the next step, owner or evidence without moving the status: `python3 tools/transition.py <id> --next "..." [--owner ROLE] [--evidence "..."]`.

## Docs to update

Docs change on the item's branch while it is `doing`, so code and docs are reviewed and merged together. The builder writes one line in the pull request description, every time (a light item: in its `## Docs to update` section). The brief's section holds the orchestrator's expectation; the builder's line is the claim:

- `Docs to update: none, behavior unchanged.` when no behavior changed and no doc describes what you touched (for each changed path, `git grep -n -F "<path>" -- docs` finds nothing);
- otherwise `Docs to update: <the docs to update, and the CHANGELOG.md line>`.

When its code is final the builder hands the item over without a status change: `python3 tools/transition.py <id> --owner orchestrator --next "docs ready"`. Until it hands the item back, a `doing` item with `docs ready` is the orchestrator's, whatever the dispatch table says for `doing`. Every hand-over is committed and pushed with its record change (the item's record and `work/ACTIVE.md`), so the next role sees it after fetching; the reviewer uses the landing procedure in `agents/skills/orchestrate-work/references/review-tiers.md`. The orchestrator, who owns `docs/` and `CHANGELOG.md`, makes the doc and changelog changes the line names on that branch and hands it back (`--owner builder --next "docs on the branch: move to review"`). To have the builder write them, it hands the item back with `--owner builder --next "write docs: <which>"` and the builder hands it over again with `docs ready`; only the role that owns the item writes to its branch. A `none` that the diff supports needs no change. The builder moves the item to `review` once they are there. The reviewer checks the line and the docs and changelog against the diff, and sends the item back to `doing` when they are missing or wrong. There is no docs step after `done`. The tools do not read the line: a missing line costs a look at the diff, never a skipped doc. Nobody rewrites another role's line.

## Asking another role for a change

Need a file you do not own changed? If it belongs to the same work, name the owner and the change in the pull request description. If it does not, create a light item for the owner: `python3 tools/new_item.py <slug> --light --owner <role>`.

## Light items

A task under about an hour can be a single file, `work/items/<id>.md`, with the same front matter and a short body. It skips `review.md` but not the evidence rule. Create one with `python3 tools/new_item.py <slug> --light`. The reviewer writes the verdict in its `## Review` section.

## Starting a session

1. Read `AGENTS.md` and `memory/MEMORY.md`, then find your item on `work/ACTIVE.md`.
2. Read its `brief.md` (a light item's single file): goal, criteria, `do_not`, `next_action`, and the pull request description. If the item is idle, re-verify before trusting it.
3. Do the `next_action`. Move the status when you are done.
