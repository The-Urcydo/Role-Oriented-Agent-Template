---
title: Memory
type: meta
status: active
summary: Durable facts that outlive a session or a work item, one fact per file with a generated index; every agent reads the index at the start and any role may add a fact.
owner_role: orchestrator
---
# memory/

What an agent needs next month and cannot learn from the code, the docs or git. Plain Markdown with no tool-specific paths, so any agent can read and write it. The index is `MEMORY.md`: one line per fact, generated, so read it first and open only the facts the task needs.

## What belongs here

A fact is something that stays true after the session or the work item that found it. One fact per file, so two agents never write the same file and a stale fact is one deletion.

| `type` | Holds | Example |
|---|---|---|
| `project` | A constraint, deadline, owner or background of the project that the repo does not show | The demo on 2026-12-01 needs a feature freeze from 11-28 |
| `decision` | A small reversible choice that outlives its item. A choice with real alternatives is an ADR (`docs/decisions/`) | Dates are stored in UTC; display code converts |
| `reference` | Where something lives outside the repo, or an external fact worth keeping | The staging dashboard is in the team wiki under "Staging" |
| `feedback` | How the human wants agents to work: a correction or a preference they gave | Ask before touching `infra/`, even for a typo |

## What does not belong here

- Secrets, credentials, tokens or personal data. Never.
- Work status, next steps or who is doing what: that is `work/`.
- Anything the code, the docs, an ADR or git history already say: link to it instead of copying it.
- A guess. Write only what you verified or were told, and say which.

## Format

A file `memory/<name>.md` with front matter, then a short body: the fact, then why it holds and how to apply it.

```yaml
---
name: demo-feature-freeze        # kebab-case, equal to the file name without .md
description: Feature freeze from 2026-11-28 for the 2026-12-01 demo   # one line, shown in the index
type: project                    # project, decision, reference or feedback
updated: 2026-11-02              # ISO date; bump it when you change the fact
---
```

`python3 tools/check.py` validates every fact: all four keys, `type` from the list above, `name` equal to the file name, `updated` a date.

## Add, update or retire a fact

1. Add: create `memory/<name>.md`, then run `python3 tools/sync_indexes.py` to refresh `MEMORY.md`. Never edit the index by hand.
2. Update: change the body and bump `updated`. If the fact changed meaning, say what it replaced.
3. Retire: delete the file and sync. Git keeps the history. Do this when a fact is wrong or no longer matters.

A fact is a claim from the day it was written. Before you rely on one that names a file, a command or a date, check it still holds, and fix or retire it if not.
