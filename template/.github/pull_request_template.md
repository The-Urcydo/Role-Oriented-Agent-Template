<!-- Follow AGENTS.md and agents/skills/merge-work/SKILL.md. One work item per PR. -->
## Work item

Item id: `<!-- e.g. 2026-11-01-add-login; with no work item, write "none" and give the acceptance criteria here -->`

## What changed and why

<!-- Short summary of files and behavior changed. Mention the ADR if a decision was recorded, and note anything intentionally out of scope. -->

## Decisions made and dead ends

<!-- What was decided and why, and what was tried and dropped, so nobody repeats it. A fact that outlives the item belongs in `memory/`. -->

Docs to update: <!-- none, behavior unchanged. | the docs to update, and the CHANGELOG.md line -->

## Decisions only the human can make

<!-- Numbered open questions or trade-offs (queued in `work/HUMAN.md` via `python3 tools/question.py ask`), or write "None." -->
1.

## Evidence

<!-- Paste exact commands and results from the current head commit. -->
- [ ] `python3 tools/check.py --strict` passes
- [ ] Project tests pass (tool tests are template-owned and do not ship here)
- [ ] Generated files in sync (`python3 tools/sync_indexes.py --check && python3 tools/sync_agents.py --check`)
- [ ] Docs and `CHANGELOG.md` updated where behavior changed

## Merge checklist

- [ ] Item is `done` with its `review_tier` recorded (at Tier 1 and 2: independent review in `review.md`, `built_by` != `reviewed_by`); with no work item, the description says so and gives the acceptance criteria, and an independent review at the computed tier is named
- [ ] Judges & harness check (`merge-work` step 3): list any changes to existing tests, `tools/`, `.github/`, `agents/`, or `AGENTS.md` (the merge policy says who accepts them), or write `none`:
- [ ] Description and evidence match the final head (`<short-sha>`)
