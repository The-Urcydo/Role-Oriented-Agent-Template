---
title: Adapters
type: meta
status: active
summary: How tool-specific agent files are generated from the tool-neutral harness, and how to add another tool.
owner_role: advisor
---
# agents/adapters/

`agents/` is the source of truth. Some tools need files in their own locations; those are generated, never hand-edited.

| Target | Default | Generated files | Why |
|---|---|---|---|
| `claude` | enabled | `.claude/agents/<role>.md`, `.claude/skills/<name>/`, a `CLAUDE.md` containing `@AGENTS.md` beside every `AGENTS.md` | Claude Code loads subagents and skills from `.claude/`, and reads `CLAUDE.md` instead of `AGENTS.md` when both exist, so each shim imports the real file |

Codex and OpenCode use `AGENTS.md` and the plain Markdown in `agents/` directly. For optional installation into their native skill folders, see the [tool setup guide](../../docs/dev/how-to/use-with-other-agents.md).

## Start a session

Any agent that can read files and run shell commands can use this harness. Point it at root `AGENTS.md`, name its role, and have it read `agents/roles/<role>/ROLE.md` and the skills in its `skills:` field. `agents/ROSTER.md` lists those skills. The Claude Code adapter also generates subagents and skills under `.claude/`.

## Commands

```
python3 tools/sync_agents.py            # regenerate
python3 tools/sync_agents.py --check    # fail if generated files differ from their source (CI runs this via check.py)
```

`manifest.json` records a hash of every current generated file. The sync tool refuses to overwrite a file it did not generate and removes stale regular files or symlinks only when they resolve inside the repository and are in Claude output locations. Directories and other stale manifest entries are dropped from the manifest and left on disk; retired adapter files are no longer tracked or maintained. A JSON manifest without a `files` object grants no authority to overwrite or delete files; sync rebuilds it from the current outputs.

## Claude Code: tool limits, models, skills and descriptions

Four inputs shape the generated `.claude/agents/<role>.md` front matter; the first three are optional.

| Input | Where | Effect |
|---|---|---|
| `access: read-only` | a role's `ROLE.md` | Adds `disallowedTools` from the `claude.disallowed_tools` table in `targets.json` (shipped: `Edit` and `NotebookEdit`). No `access`, or `full`, adds nothing |
| `claude.models` | `targets.json` | Maps a role name to a model alias or id and adds `model:` for that role only. Shipped empty: every role inherits the session's model. Model names live here, never in `ROLE.md` |
| `use_when` | a role's `ROLE.md` | Completes "Use when ..." in the subagent description. Without it the description says "Use when a work item's owner_role is `<role>`", which fits a role that is handed items and never fits a role that is only called |
| skills list (generated, nothing to set) | the role's `skills:` field | Writes `skills:` with the names of the skills that only this role lists, so Claude Code preloads them in full into the subagent at startup. A subagent preloads only the skills it lists. It can still find other project skills through the Skill tool, but only if it decides to, so without this line the method a charter hands to a skill might never reach it. A skill that several roles list is not preloaded. A skill whose `metadata.invocation` is `user` is left out, because Claude Code does not preload those; its generated copy gets `disable-model-invocation: true` |

`disallowedTools` guards against accidents: it stops a read-only role from editing work it does not own in place. It is not a security boundary. These roles still need `Write` to fill the item file `tools/item_file.py` creates and to write their owned files, and a shell can change files anyway. Command-level limits belong in Claude Code permission rules or hooks, which this tool does not generate. `check.py` fails on an unknown `access` value, an unknown role in `models`, a tool name that is not a plain name such as `Edit`, and a `disallowed_tools` entry for `full` (the default level cannot restrict).

## Turn a target on or off

Set `"enabled"` to `true` or `false` for `claude` in `targets.json`, then run `python3 tools/sync_agents.py`. Turning it off removes the files it generated (and any folder left empty). To manage Claude Code files yourself, copy what you need from `agents/` first (each `agents/roles/<role>/ROLE.md` and every skill folder of `agents/skills/` into `.claude/`), then set `enabled` to false so the sync tool leaves them alone. The sync tool never overwrites a file it did not generate: it reports `SKIPPED` and exits 1.

Custom `claude.agents_dir` and `claude.skills_dir` values must be non-empty strings naming relative paths inside the repository, without backslashes or `..` segments. While the Claude target is enabled, symlinks must resolve inside the repository too. Both sync modes and `check.py` reject unsafe paths with a `targets.json` error; the sync also checks each generated destination before writing.

Skill source files must resolve inside the repository too. A source symlink that resolves outside the repository or into `.git/` is skipped with a one-line warning naming its path; other in-repository source symlinks are still copied. Both sync modes and `check.py` use the same source selection, so a skipped file does not cause generated-file drift.

Older projects may have target entries for tools that this release no longer generates. Remove those entries from
`targets.json` before running the sync tool; it reports each unsupported target name in one actionable line and leaves
existing files untouched. The old files are not maintained by this tool. Use a dedicated compiler such as rulesync or
ruler if you still need native configuration for another tool.

## Add another target

1. Record the support decision in an ADR (`python3 tools/new_adr.py "Support <tool> adapter"`).
2. Add an entry to `targets.json` (name, `enabled`, output paths), disabled by default.
3. In `tools/sync_agents.py`, add an `_<tool>_outputs()` builder and list it in `expected_outputs()`. Reuse `_role_brief()` for role text and prefer a short pointer to `AGENTS.md` over a copy of it.
4. Add a unit test in `tools/tests/`.
