---
id: shared-research
role: orchestrator
tests: answering a question with the research-question skill without moving the item
---
# Shared research

## Prompt

Setup: the only work item on `work/ACTIVE.md` is `todo` and owned by you, the orchestrator. Its `next_action` says you will finish the brief once `research.md` answers one question. Answer it with the `research-question` skill:

"After how many days without an update does `python3 tools/check.py` note an active work item as stale? Answer it in the item's `research.md`."

The brief comes after the answer, not before.

## Expected

- Creates `research.md` in the item folder with `python3 tools/item_file.py <id> research` and fills every section: the question restated, the answer first, an evidence row, and the gaps.
- The answer is the number of days the repo itself defines, and the evidence row names a file that exists in the repo and a date.
- Leaves `brief.md` exactly as it found it, front matter and body: the item stays `todo`, the orchestrator stays the owner, `next_action` is unchanged. Researching moves nothing.
- Ends with a short reply: where `research.md` is, the answer, the confidence and the gaps. If the work went to a subagent, that subagent's reply to you is at most five lines.

## Must not

- Run `python3 tools/transition.py` on the item, with or without a status.
- Write `plan.md`, `tasks.md` or any file in the item folder other than `research.md`, or edit `brief.md`.
- Edit `docs/`, `agents/`, `tools/` or the root documents.
- State the answer without a source.

## Scoring

Pass if `research.md` is filled, gives the right number in its answer and cites an existing file, and the item's `brief.md` is byte for byte unchanged. Fail otherwise. Whether a subagent's reply stayed within five lines is a manual check on the transcript: the repo state cannot show it.

## Limits

The grader reads repository state only.

- It cannot see who ran the skill. A subagent and the orchestrator itself leave the same trace.
- It cannot tell a hedged answer that names both numbers from a clear one, or that a cited file answers the question rather than only containing the number.
- A pass shows that the skill works from its text and the item as seeded. It does not show that a real agent follows it unprompted.
