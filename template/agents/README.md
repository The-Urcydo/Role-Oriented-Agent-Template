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

Four roles in a chain of command: owner, advisor, orchestrator, then builder and reviewer. The owner approves the shared understanding of the work; agents implement and review, and merge as the project's merge policy allows. The advisor shapes that understanding with the owner and owns decisions and this harness; the orchestrator briefs, dispatches, keeps the docs true and merges; the builder implements and never merges; the reviewer verifies independently and applies the security lens.

A role runs as a hat by default: the session that holds the item reads the charter and acts as that role. Review needs a fresh session: the reviewer never runs in the session that built the item, and at Tier 2 comes from a different vendor (`skills/orchestrate-work/references/review-tiers.md`). A role that needs its own context window, such as a builder in a worktree, may run isolated; that is a choice of the session, not a status change. Research is a skill (`research-question`), not a role.

## Dispatch table

The orchestrator routes items on `work/ACTIVE.md` by status. `tools/transition.py` sets the default owner below. Override it with `--owner`.

| Status | Meaning | Default next owner |
|---|---|---|
| `todo` | Waiting to be built | orchestrator |
| `doing` | Being built. After `docs ready` it is the orchestrator's, who puts the docs named in `Docs to update:` on the branch. | builder |
| `review` | Built, awaiting verification. Check `Docs to update:` and the docs on the branch. | reviewer |
| `done` | Reviewed and accepted | orchestrator |
| `canceled` | Dropped | orchestrator |
| `blocked` | Waiting on something | orchestrator |

Idle for 14 days is a `check.py` note, not a status. See `protocols/lifecycle.md` for moves, the machine record and docs before review. See the role charters for each role's steps.

## Working with non-Claude agents

Read `adapters/README.md` to start a session, enable an adapter or add support for a tool.
