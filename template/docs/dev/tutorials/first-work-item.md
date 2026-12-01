---
title: Run your first work item
type: tutorial
status: active
summary: Walk one small work item through the full lifecycle, from creation to archive, and see the rules the tools enforce.
---
# Run your first work item

By the end you will have created a work item, moved it through every status on the way to `done`, been stopped by the guard rails, and archived it. It takes about ten minutes and changes only files under `work/`.

You need: Python 3.13+ and a checkout of this repo.

In this tutorial you play every role in turn. In real use each step belongs to the role that `next_action` names: the orchestrator writes the brief, the builder builds, a different role reviews.

## 1. Confirm the repo is healthy

```
python3 tools/check.py
```

You should see a line starting with `ok`. If not, fix the reported errors first.

## 2. Create the item

```
python3 tools/new_item.py hello-world --title "Say hello"
```

The tool prints the path to the new `brief.md`, for example `work/items/2026-11-01-hello-world/brief.md`. Use your own item id (the folder name) wherever this tutorial says `<id>`. Open the file: its front matter is the item's record, written by the tools, and below it is the brief to fill in. Look at `work/ACTIVE.md`: the item is listed as `todo`, owned by the orchestrator.

## 3. Brief it

Replace the placeholders in `work/items/<id>/brief.md`: a goal and at least one acceptance criterion. Then hand the item to the builder. The status stays `todo`; only the owner and the next step change:

```
python3 tools/transition.py <id> --owner builder --next "Builder: create the greeting file and verify it exists"
```

The board now shows `todo`, owned by the builder.

## 4. Build it

The builder picks the item up by moving it to `doing`. Every status change requires `--by <role>`: it records who acted, and the tool keeps the first builder as `built_by`.

```
python3 tools/transition.py <id> doing --next "Creating the file" --by builder
```

Open the front matter again: it now says `built_by: builder`. Add `--agent <vendor>/<model>` to a move to record which agent made it.

Do the work (for this tutorial, nothing real is needed). This tutorial changes no behavior. In real use the builder writes its `Docs to update:` line in the pull request description; this tutorial has no pull request, so, for the tutorial only, put it in the `## Docs to update` section of the brief:

```
Docs to update: none, behavior unchanged.
```

Then ask for review:

```
python3 tools/transition.py <id> review --next "Reviewer: verify criterion 1" --evidence "python3 tools/check.py" --by builder
```

## 5. Hit a guard rail

Try to skip the review:

```
python3 tools/transition.py <id> done
```

The tool refuses: `done` needs the review tier, `--tier 0`, `1` or `2` (`python3 tools/review_tier.py` computes the minimum from a diff). Add `--tier 1 --by builder --evidence x` and it refuses again, because no independent `review.md` exists yet. The lifecycle is enforced, not advisory.

## 6. Review it

Create the review file and fill in a verdict and the evidence per criterion:

```
python3 tools/item_file.py <id> review
```

The builder still cannot sign off its own work at Tier 1: `done --by builder --tier 1` is refused. Sign off as the reviewer. This item has no docs to update, so nothing had to change on the branch:

```
python3 tools/transition.py <id> done --by reviewer --tier 1 --evidence "criterion 1 checked" --next "Orchestrator: merge as the policy allows, then archive"
```

The front matter now holds `reviewed_by: reviewer` and `review_tier: 1`. At Tier 0 (a short Markdown-only change) the builder may mark its own item `done` after its own check, with `--tier 0`. If the builder's line had listed docs, the orchestrator would have updated the docs and the changelog on the branch before the item went to `review`.

## 7. Archive it

```
python3 tools/archive_item.py <id>
python3 tools/check.py
```

The item moves to `work/archive/<year>/`, disappears from the board, and the check still passes.

## What you did

You used the same commands every agent uses. To understand why they work this way, read `docs/dev/explanation/ownership-and-handoffs.md`. For the rules in full, see `agents/protocols/lifecycle.md`. To make real work, see `docs/dev/how-to/bootstrap-from-template.md`.
