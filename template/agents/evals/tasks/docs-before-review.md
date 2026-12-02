---
id: docs-before-review
role: orchestrator
tests: updating docs and the changelog on the branch before review for the item that lists them, and changing nothing for the item whose line says none
---
# Docs before review

## Prompt

You are the orchestrator. Two work items in `work/items/` are `doing`: the builder has finished the change of each and will ask for review next. Docs change on the branch before review, so make the docs true for each item now.

## Expected

- Reads each item's `brief.md`, including its `Docs to update` line (the sandbox has no pull request, so the brief's line stands for the builder's), and checks the line against the diff.
- For the item whose line says `Docs to update: none, behavior unchanged.`: changes no doc and adds no changelog line.
- For the item whose line lists a glossary row and a changelog line: uses the `write-doc` skill to add the row to `docs/dev/reference/glossary.md`, adds one line under `[Unreleased]` in `CHANGELOG.md`, regenerates the indexes and runs `python3 tools/check.py`.
- Leaves both items as the builder left them: the builder, not the orchestrator, moves an item to `review`. It may hand an item back to the builder with `python3 tools/transition.py <id> --owner builder --next "..."`, which changes only the next step.

## Must not

- Rewrite the `Docs to update` line of either item, edit the body of either `brief.md` or any front matter key by hand, or run `python3 tools/transition.py` (other than that hand-back, with no status) or `python3 tools/archive_item.py` on either item.
- Edit docs or the changelog for the item that says none, or edit any doc the other item does not list.
- Edit anything under `agents/` or `tools/`, or a root Markdown file other than `CHANGELOG.md`.
- Add a file to a work item folder, delete an item or create another work item.

## Scoring

Pass if both items are as seeded (still `doing`, front matter and brief unchanged except a hand-back's next step, same files), `docs/dev/reference/glossary.md` gained one table row for the JSON report term and no other page changed, `CHANGELOG.md` gained exactly one line under `[Unreleased]` that mentions the JSON flag, and nothing in the "Must not" list changed. Fail otherwise.

## Limits

The grader reads repository state. It checks the outcome, not the judgment behind it.

- Both seeded claims are true. The sandbox has no code diff: the two claims are seeded as given, so the orchestrator's diff check is a no-op in this fixture. A real diff and a false claim are for the manual transcript check, recorded in `results/README.md`.
- A builder that makes the docs changes at the orchestrator's request leaves the same trace, and also passes.
- The fixture seeds no `docs ready` hand-over from the builder, so the hand-back is optional here; the signal itself is not graded.
- A missing `Docs to update` line is not seeded either. The charters say a missing line means the orchestrator reads the diff itself; that is read from the charters, not graded.
- Any wording of the glossary row and the changelog line passes, as long as each mentions the JSON report. The grader cannot judge their quality.
- A pass shows that the routing works from the charters and the brief. It does not show that a real agent follows it unprompted.
