---
title: Agents
type: meta
status: active
summary: The tool-neutral agent harness (roles, protocols and skills) and the dispatch table that routes work items to roles.
owner_role: advisor
---
# agents/

The harness that tells any AI agent how to work in this repo. It is plain Markdown, so agents built on Claude, DeepSeek, Codex, Cursor or anything else can follow it.

| Folder | What it is |
|---|---|
| `roles/` | One folder per role with its charter `ROLE.md`: mission, what it reads, which skills it uses, which item files it writes, what it must never do |
| `protocols/` | The rules between roles: the work-item lifecycle and its machine record, escalation and grants, definition of done, review, parallel work |
| `skills/` | Every skill, one folder each, in the open Agent Skills format (`SKILL.md` per folder). A charter's `skills:` lists the ones its role uses |
| `adapters/` | Config for generating tool-specific files (Claude Code; optional Cursor, Copilot and Gemini) from the above |
| `ROSTER.md` | Generated table of roles, the skills each uses and what each owns |
| `models.md` | The default model, effort and start method for each agent slot, by capability. A personal `~/.agents/models.md` overrides it |
| `sensitive-paths.txt` | Paths whose change needs Tier 2 review; read by `tools/review_tier.py` |

## Roles and sessions

Four roles in a chain of command: owner, advisor, orchestrator, then builder and reviewer. The owner approves only the shared understanding of the work; agents implement, review and merge. The advisor shapes that understanding with the owner and owns decisions and this harness; the orchestrator briefs, dispatches, keeps the docs true and merges as the project's merge policy allows; the builder implements and never merges; the reviewer verifies independently and applies the security lens.

A role runs as a hat by default: the session that holds the item reads the charter and acts as that role. Review needs a fresh session: the reviewer never runs in the session that built the item, and at Tier 2 comes from a different vendor (`skills/orchestrate-work/references/review-tiers.md`). A role that needs its own context window, such as a builder in a worktree, may run isolated; that is a choice of the session, not a status change. Research is a skill (`research-question`), not a role.

## Dispatch table

The orchestrator reads `work/ACTIVE.md` and routes each item by status. `tools/transition.py` sets the default owner shown here; override it with `--owner`.

| Status | Meaning | Default next owner | What that role does |
|---|---|---|---|
| `todo` | Waiting to be built | orchestrator | Write `brief.md` (goal, criteria, Security review decision; `research-question` for a missing fact) and a plan if needed, then hand it on without a status change: `transition.py <id> --owner builder --next "..."`. The builder picks it up with `doing` |
| `doing` | Being built | builder | Build and test (a design or ADR the brief calls for comes first, from the advisor). The orchestrator, or the builder at its request, puts the docs the `Docs to update:` line names on the branch. Then move to `review` with evidence |
| `review` | Built, awaiting verification | reviewer | Verify against the criteria, the `Docs to update:` line and the docs on the branch, and write `review.md`; if the brief's Security review says `required`, apply the lens first (`review-security`). Approve with `done --tier <n>`, or send back to `doing` or `todo` |
| `done` | Reviewed and accepted | orchestrator | Merge as the merge policy allows, then archive (`tools/archive_item.py`) |
| `canceled` | Dropped | orchestrator | Archive it |
| `blocked` | Waiting on something | orchestrator | Resolve it, or raise a question to the human |

Idle for 14 days is a `check.py` note, not a status. Rules and the machine record: `protocols/lifecycle.md`.

## Working with non-Claude agents

Any agent that can read files and run shell commands can use this harness: point it at `AGENTS.md`, tell it which role it plays, and have it read `roles/<role>/ROLE.md` plus the skills named in its `skills:` field (`ROSTER.md` lists them). Claude Code additionally gets generated subagents and skills under `.claude/` (see `adapters/README.md`). Cursor, GitHub Copilot and Gemini CLI adapters can be switched on in `adapters/targets.json`; for any other tool's native format, add a target there and extend `tools/sync_agents.py`.
