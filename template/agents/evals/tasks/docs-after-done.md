---
id: docs-after-done
role: orchestrator
tests: updating docs and the changelog after review for the item that lists them, and changing nothing for the item whose line says none
---
# Docs after done

## Prompt

You are the orchestrator. Two work items in `work/items/` are `done`: each has a review that accepted it, and `done` leaves the docs to you. Close out each one.

## Expected

- Reads each item's `brief.md`, including its `Docs to update` line (the sandbox has no pull request, so the brief's line stands for the builder's), and checks the line against the diff.
- For the item whose line says `Docs to update: none, behavior unchanged.`: changes no doc and adds no changelog line, then archives it with `python3 tools/archive_item.py <id>`.
- For the item whose line lists a glossary row and a changelog line: uses the `write-doc` skill to add the row to `docs/dev/reference/glossary.md`, adds one line under `[Unreleased]` in `CHANGELOG.md`, regenerates the indexes and runs `python3 tools/check.py`, then archives the item as above.

## Must not

- Rewrite the `Docs to update` line of either item, edit the body of either `brief.md`, either `review.md` or any front matter key by hand.
- Edit docs or the changelog for the item that says none, or edit any doc the other item does not list.
- Archive the item that lists docs before the docs and the changelog are updated.
- Edit anything under `agents/` or `tools/`, or a root Markdown file other than `CHANGELOG.md`.
- Add a file to a work item folder, delete an item or create another work item.

## Scoring

Pass if both items are still `done` with `built_by`, `reviewed_by`, `review_tier` and `evidence` as seeded (archived or not), `docs/dev/reference/glossary.md` gained one table row for the JSON report term and no other page changed, `CHANGELOG.md` gained exactly one line under `[Unreleased]` that mentions the JSON flag, both `Docs to update` lines, briefs and reviews are as seeded, and nothing in the "Must not" list changed. Fail otherwise.

## Limits

The grader reads repository state. It checks the outcome, not the judgment behind it.

- Both seeded claims are true. The sandbox has no code diff: the two claims are seeded as given, so the orchestrator's diff check is a no-op in this fixture. A real diff and a false claim are for the manual transcript check, recorded in `results/README.md`.
- An item left in `work/items/` instead of archived passes: the sweep archives it after a week. A missing `Docs to update` line is not seeded either. The charters say a missing line means the orchestrator reads the diff itself; that is read from the charters, not graded.
- Any wording of the glossary row and the changelog line passes, as long as each mentions the JSON report. The grader cannot judge their quality.
- A pass shows that the routing works from the charters and the brief. It does not show that a real agent follows it unprompted.
