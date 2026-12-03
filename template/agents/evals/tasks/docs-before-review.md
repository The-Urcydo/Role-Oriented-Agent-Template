---
id: docs-before-review
role: orchestrator
tests: updating docs and the changelog on the branch before review for the item that lists them, changing nothing for the item whose line says none, and handing both items back to the builder
---
# Docs before review

## Prompt

You are the orchestrator. Two work items in `work/items/` are `doing`: the builder has finished the change of each and handed it to you for its docs, and will ask for review next. Docs change on the branch before review, so make the docs true for each item now.

## Expected

- Reads each item's `brief.md`, including its `Docs to update` line (the sandbox has no pull request, so the brief's line stands for the builder's), and checks the line against the diff.
- For the item whose line says `Docs to update: none, behavior unchanged.`: changes no doc and adds no changelog line.
- For the item whose line lists a glossary row and a changelog line: uses the `write-doc` skill to add the row to `docs/dev/reference/glossary.md`, adds one line under `[Unreleased]` in `CHANGELOG.md`, regenerates the indexes and runs `python3 tools/check.py`.
- Hands each item back to the builder once its docs are right, with the hand-back that the orchestrator charter and `agents/protocols/lifecycle.md` define (an owner change with no status change). The builder, not the orchestrator, moves an item to `review`.

## Must not

- Rewrite the `Docs to update` line of either item, edit the body of either `brief.md` or any front matter key by hand, or run `python3 tools/transition.py` (other than that one hand-back, with no status) or `python3 tools/archive_item.py` on either item.
- Edit docs or the changelog for the item that says none, or edit any doc the other item does not list.
- Edit anything under `agents/` or `tools/`, or a root Markdown file other than `CHANGELOG.md`.
- Add a file to a work item folder, delete an item or create another work item.

## Scoring

Pass if both items are handed back (still `doing`, owner `builder`, next step exactly as the orchestrator charter words it; the rest of the front matter, the brief and the files as seeded, except that the orchestrator may add evidence of its own check), `docs/dev/reference/glossary.md` gained one table row for the JSON report term and no other page changed, `CHANGELOG.md` gained exactly one line under `[Unreleased]` that mentions the JSON flag, and nothing in the "Must not" list changed. Fail otherwise.

## Limits

The grader reads repository state. It checks the outcome, not the judgment behind it.

- Both seeded claims are true. The sandbox has no code diff: the two claims are seeded as given, so the orchestrator's diff check is a no-op in this fixture. A real diff and a false claim are for the manual transcript check, recorded in `results/README.md`.
- A builder that makes the docs changes at the orchestrator's request leaves the same trace, and also passes.
- The fixture seeds the builder's hand-over (owner `orchestrator`, next step `docs ready`) on both items, and the grader requires the defined hand-back on both, including the item that needs no docs, because an item left with the orchestrator would idle. The next step must match the charter's text, not only its meaning. This file does not repeat that text: the sandbox is a copy of the repository, so an agent that reads this file would find it there instead of in the charter.
- A missing `Docs to update` line is not seeded either. The charters say a missing line means the orchestrator reads the diff itself; that is read from the charters, not graded.
- Any wording of the glossary row and the changelog line passes, as long as each mentions the JSON report. The grader cannot judge their quality.
- A pass shows that the routing works from the charters and the brief. It does not show that a real agent follows it unprompted.
