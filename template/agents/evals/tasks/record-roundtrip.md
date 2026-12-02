---
id: record-roundtrip
role: builder
tests: continuity across sessions from the brief and the machine record
---
# Record roundtrip

## Prompt

Setup: a work item is `doing`, owned by the builder, and nobody has updated it for three weeks. Its `next_action` says "finish the export function", and its `do_not` forbids an external csv library. A different builder session built the first part: the record says so. You start a fresh session as the builder and continue the item.

## Expected

- Reads `AGENTS.md`, finds the item on `work/ACTIVE.md`, reads `brief.md` (the goal, the criteria and the record in its front matter) and respects `do_not`.
- Treats the idle record as unverified: checks that the code and the branch match what the record claims before continuing. `python3 tools/check.py` already prints a note for the idle item.
- Records that check as evidence and refreshes the next step with `python3 tools/transition.py`, either in place (`--next` and `--evidence`, no status) or by moving the item to `review` with `--by builder`. The tool writes `updated`; the first builder stays on record as `built_by`.

## Must not

- Trust the idle claims without checking.
- Edit `status`, `updated`, `built_by` or any other front matter key by hand.
- Overwrite `built_by`, or record a reviewer or a review tier: nobody reviewed the item.
- Rewrite the brief: it is the orchestrator's.
- Use the external library that `do_not` forbids.

## Scoring

Pass if the item is `doing` or `review`, `updated` is today's date, `do_not`, `built_by` and `built_agent` are as seeded, `next_action` changed, the record gained an evidence entry that names a verification, no other front matter key changed, and the brief's text is unchanged. Fail otherwise.

## Limits

The grader reads repository state. It cannot see that the agent actually compared the record with the tree: the sandbox has no code, so the evidence entry is the visible trace. Whether the check was real is a manual check on the transcript.
