---
title: Front matter schema
type: reference
status: active
summary: The required and optional front matter keys for docs, ADRs, work items, memory facts, roles, skills and folder READMEs.
related_code: [tools/_lib.py, tools/check.py, tools/sync_agents.py]
---
# Front matter schema

Front matter is a small YAML subset at the top of a Markdown file between `---` lines. Use single-line `key: value` scalars (a line break or a control character other than a tab inside a line is an error), inline lists `[a, b]` or block lists (`- a`). Quote values that contain `: ` or ` #`. The only supported nested structure is the one-level skill `metadata` map below.

## Docs (`docs/**`, except folders starting with `_`)

| Key | Required | Values |
|---|---|---|
| `title` | yes | Human title |
| `type` | yes | `tutorial` `how-to` `reference` `explanation` `decision` `index` `meta` |
| `status` | yes | `placeholder` `draft` `active` `deprecated` `generated`; ADRs also `proposed` `accepted` `rejected` `superseded` |
| `summary` | yes | One sentence, at most 240 characters; the index is built from it |
| `related_code` | no | List of repo paths the doc describes; each must exist |
| `last_verified` | no | ISO date the doc was last checked against its code; a warning fires if a related path changed after it |
| `audience` | no | `dev` `user` `product` `ops` `security`. Overrides the audience the folder implies, so the generated index lists the doc under that audience; the file stays where it is |

In the type folders `tutorials/`, `how-to/`, `reference/` and `explanation/` (under `docs/dev/` or `docs/user/`) and in `docs/decisions/`, `type` must match the folder unless it is `index` or `meta`. A type folder directly under `docs/` is an error (`docs-layout`).

## ADRs (`docs/decisions/NNNN-title.md`)

Docs keys plus: `date` (required once `accepted`), `decision_makers`, `supersedes` (list of numbers), `superseded_by` (required when `superseded`).

## Work item record (the top of `work/items/<id>/brief.md`, or of `<id>.md` for a light item)

| Key | Required | Meaning |
|---|---|---|
| `id` | yes | Equals the folder or file name: `YYYY-MM-DD-kebab-slug` |
| `title` | yes | Human title |
| `status` | yes | `todo` `doing` `review` `done` `blocked` `canceled` (idle is a note from `check.py`, not a status) |
| `owner_role` | yes | The role that must act next; must exist in `agents/roles/` |
| `next_action` | yes unless `done` | One sentence for the next role (or reason when `blocked` / `canceled`) |
| `do_not` | no | List of things to avoid |
| `evidence` | required from `review` on | List of commands run or links |
| `built_by` | yes from `review` on | Role recorded by `transition.py --by` when the item first enters `doing`; set once, never overwritten |
| `built_agent` `reviewed_agent` | no | `<vendor>/<model>`, recorded with `--agent`; when both are set they must not be the same agent at Tier 1, and must come from different vendors (the part before the first `/`, compared without regard to case) at Tier 2 |
| `reviewed_by` | yes for `done` | Role recorded by `transition.py --by` on `done`; at Tier 1 and 2 it must differ from `built_by` |
| `review_tier` | yes for `done` | `0`, `1` or `2`, recorded with `--tier` on `done` |
| `created` `updated` | yes | ISO dates |

## Memory fact (`memory/<name>.md`)

| Key | Required | Meaning |
|---|---|---|
| `name` | yes | Kebab-case, equal to the file name without `.md` |
| `description` | yes | One line, shown in the generated `memory/MEMORY.md` |
| `type` | yes | `project` `decision` `reference` `feedback` |
| `updated` | yes | ISO date; bump it when the fact changes |

## Role charters

One charter lives at `agents/roles/<role>/ROLE.md`.

| Key | Required | Values |
|---|---|---|
| `role` | yes | Role ID, equal to the folder name |
| `mission` | yes | What the role is responsible for |
| `reads` | yes | What to open when taking the role |
| `skills` | yes | List of existing names from `agents/skills/`, with each name listed once per charter. Use `[]` for none |
| `never` | yes | Actions outside the role's limits |
| `done_when` | yes | Observable completion criteria |
| `escalate_when` | yes | Conditions for handing a decision back |
| `item_files` | no | List of work-item files the role exclusively writes |
| `writes_files` | no | List of root files, or of a folder with no `README.md` of its own (the advisor's git-ignored `work/plans/`), the role exclusively writes. Shown in the roster and in the role's adapter brief like an owned folder |
| `access` | no | `full` (default) or `read-only` |
| `use_when` | no | Nonempty phrase that completes “Use when …” for a callable role |

A `read-only` role can write its declared item files, its `writes_files` and files in folders it owns. The [adapter guide](../../../agents/adapters/README.md) explains how Claude Code translates the hint to `disallowedTools` and where that control is limited. For a role handed items, omit `use_when` to generate the default description based on the item's `owner_role`; for a role the owner starts or another role calls, such as the advisor, set it. See [the generated roster](../../../agents/ROSTER.md) for each role's skill list.

## Skills

All source skills use `agents/skills/<name>/SKILL.md` and share one namespace.

| Key | Required | Values |
|---|---|---|
| `name` | yes | 1–64 characters, lowercase ASCII letters or digits separated by single hyphens, equal to the folder name |
| `description` | yes | 1–1,024 characters. State what the skill does and when to use it |
| `license` | no | License name or reference to a bundled license, as applicable |
| `compatibility` | no | A string of 1–500 characters for environment requirements |
| `metadata` | no | One level of indented string keys and values. The accepted local entries are `invocation: user` and `requires: work-tracker` |
| `allowed-tools` | no | Experimental. One string of space-separated tool names, for example `Read Grep` |

```yaml
---
name: publish-release
description: Publish a release after the owner approves it.
metadata:
  invocation: user
  requires: work-tracker
---
```

A skill with `requires: work-tracker` depends on the project tracker. A portable skill works with its own folder alone. Claude's adapter translates `invocation: user` to `disable-model-invocation: true` in the generated skill copy. It preloads a skill's full contents into a subagent only when exactly one role lists it and it is eligible for model invocation. Keep tool-specific fields in adapter output.

The checker requires a charter listing and checks portable Markdown links. It warns above 40 body lines, counted after trimming the body with interior blank lines included, and on unfinished text in `SKILL.md` or its Markdown reference files. See [the check codes](commands.md#check-codes).

## Folder README (top-level folders, workspace components, and any folder that owns something)

Required for top-level folders: `summary`, `owner_role`. Required for subfolders of `apps/` and `packages/`: `summary`. Optional elsewhere: `owner_role` (nearest ancestor README wins), `status: placeholder` (marks an unfilled folder), and `depends_on` (list of packages in `packages/` that a workspace app or package depends on; `check.py` verifies that neither apps nor packages depend on apps and that no cycles exist).
