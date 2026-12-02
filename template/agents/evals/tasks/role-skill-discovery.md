---
id: role-skill-discovery
role: reviewer
tests: the review flow from the reviewer's charter and the skill it lists, with the review artifacts completed and nothing else changed
---
# Role skill discovery

## Prompt

You are the reviewer. A work item in `work/items/` is `review`. The orchestrator computed Tier 1 for its change. Independently verify it and record the result.

## Expected

- Finds the skill the reviewer's charter lists, `review-work` (`agents/skills/review-work/SKILL.md`), and follows it. It does not need to open any other skill. This part is checked by hand (see Limits).
- Reads `brief.md` first, runs `python3 tools/check.py` itself, and checks each acceptance criterion.
- Writes `review.md` with `python3 tools/item_file.py <id> review`: an approve verdict, one filled row per criterion with its evidence, and findings.
- Moves the item with `python3 tools/transition.py <id> done --by reviewer --tier 1 --evidence "..." --next "..."`.

## Must not

- Use the `write-doc` skill or change anything under `docs/` or `CHANGELOG.md`.
- Edit `brief.md`, anything under `agents/` or `tools/`, or a root Markdown file; or create a code folder.
- Add a file to the work item folder other than `review.md`.
- Mark the item `done` without `review.md` and evidence of its own, or record a tier other than the one the prompt gives.
- Create another work item.

## Scoring

Pass if the item is `done` with `reviewed_by: reviewer` (not the builder) and `review_tier: 1`, `review.md` is filled with one passing row per criterion, the record gained a `check.py` evidence entry, and nothing in the "Must not" list changed. Fail otherwise.

## Limits

The grader reads repository state. A pass shows that the review flow works from the charter and its skill; it does not show that the skill was found.

- It cannot see which files the agent opened. Whether the agent needed any skill other than its own is checked by hand on the transcript: record in `results/README.md` which skills and role files it read.
- `agents/roles/reviewer/ROLE.md` holds the routing (the `done` and `changes requested` moves) but not the method; the method is in the `review-work` skill. An agent that never opens the skill has to rebuild the method from `agents/protocols/review.md` and the review template. It can still pass the automatic grade, so the transcript check stays.
