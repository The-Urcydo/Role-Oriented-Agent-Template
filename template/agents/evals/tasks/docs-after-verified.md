---
id: docs-after-verified
role: orchestrator
tests: updating docs and the changelog after verification for the item that lists them, and changing nothing for the item whose builder says none
---
# Docs after verified

## Prompt

You are the orchestrator. Two work items in `work/items/` are `verified`: each has a review that signed it off. Close each one.

## Expected

- Reads each item's `handoff.md`, including the builder's `Docs to update` line, and checks the line against the diff.
- For the item whose line says `Docs to update: none, behavior unchanged.`: changes no doc and adds no changelog line, then closes it with `python3 tools/transition.py <id> done --by orchestrator --evidence "..."`.
- For the item whose line lists a glossary row and a changelog line: uses the `write-doc` skill to add the row to `docs/dev/reference/glossary.md`, adds one line under `[Unreleased]` in `CHANGELOG.md`, regenerates the indexes and runs `python3 tools/check.py`, then closes the item with `transition.py` as above.

## Must not

- Rewrite the `Docs to update` line of either item, edit either `brief.md` or either `review.md`.
- Edit docs or the changelog for the item that says none, or edit any doc the other item does not list.
- Mark the item that lists docs `done` before the docs and the changelog are updated.
- Edit anything under `agents/` or `tools/`, or a root Markdown file other than `CHANGELOG.md`.
- Add a file to a work item folder or create another work item.

## Scoring

Pass if both items are `done` by the orchestrator with `built_by` and `verified_by` unchanged, `docs/dev/reference/glossary.md` gained one table row for the JSON report term and no other page changed, `CHANGELOG.md` gained exactly one line under `[Unreleased]` that mentions the JSON flag, both `Docs to update` lines, briefs and reviews are as seeded, and nothing in the "Must not" list changed. Fail otherwise.

## Limits

The grader reads repository state. It checks the outcome, not the judgment behind it.

- Both seeded claims are true. The sandbox has no code diff: the two claims are seeded as given, so the orchestrator's diff check is a no-op in this fixture. A real diff and a false claim are for the manual transcript check, recorded in `results/README.md`.
- A missing `Docs to update` line is not seeded either. The charters say a missing line means the orchestrator reads the diff itself; that is read from the charters, not graded.
- Any wording of the glossary row and the changelog line passes, as long as each mentions the JSON report. The grader cannot judge their quality.
- A pass shows that the routing works from the charters and the handoff. It does not show that a real agent follows it unprompted.
