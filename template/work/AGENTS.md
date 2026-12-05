# work/ rules

- This folder is volatile state, not knowledge. Anything that must stay true belongs in `docs/` (promote it, then delete it here).
- Create and move work only with the tools: `new_item.py`, `transition.py`, `archive_item.py`. They enforce the lifecycle and refresh `ACTIVE.md`.
- One item, one folder: `items/<date>-<slug>/`; a light item is one file, `items/<id>.md`. Each role writes only its own files (see `agents/ROSTER.md`, column "Item files").
- The front matter of `brief.md` is the single source of truth for an item's state and its machine record (a light item's single file is both). `transition.py` writes it; never edit it by hand. Decisions and dead ends go in the pull request description, not in the item.
- Per-item scratch notes go in `items/<id>/scratch/`. They are git-ignored and invisible to the checks.
- Questions for the human follow `agents/protocols/escalation.md` ("Who asks the human"). The queue (`python3 tools/question.py ask`, `HUMAN.md`) is the record and the only way to ask when no human is in the session: never put a question only into an item. Every queued question carries a recommendation (for a clarifying question, the reading you lean to), a default, and the cost of guessing wrong.
- Advisor plans live in `plans/<YYYY-MM-DD>-<slug>.md`, written by the advisor (`agents/skills/advisor-partner/`). They are git-ignored, invisible to the checks, and hold what the owner confirmed. A plan with status `draft` is not a grant. An advisor plan is not an item's `plan.md`, the orchestrator's plan for that item.
- Never edit `ACTIVE.md` by hand; it is generated.
