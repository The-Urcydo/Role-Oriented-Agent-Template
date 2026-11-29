---
title: Use the repo with other agent tools
type: how-to
status: active
summary: Use the shared agent harness with Claude Code and OpenCode or install portable skills into another project.
related_code: [tools/sync_agents.py, tools/install_skills.py, agents/adapters/targets.json]
---
# Use the repo with other agent tools

Claude Code and OpenCode are the supported tools. The harness source is plain Markdown. Use Python 3.13 or newer for the project tools.

## Start a session

1. Have the agent read the project's [root instructions](../../../AGENTS.md) and any scoped rules for the files it will touch. Open those files explicitly if the client does not discover them.
2. Name the role and its charter, for example `agents/roles/builder/ROLE.md`. Give the agent the work item's brief and current handoff.
3. Give the agent the checks for the task. Use the [command reference](../reference/commands.md) to confirm the project's tool commands.

## Use the Claude Code adapter

When Claude is enabled in `agents/adapters/targets.json` (the default), `tools/sync_agents.py` generates subagents under `.claude/agents/`, skills under `.claude/skills/` and `CLAUDE.md` shims that import the corresponding `AGENTS.md`. Edit the Markdown source, then run `python3 tools/sync_agents.py`. Run `python3 tools/check.py --strict` to catch drift. The [adapter guide](../../../agents/adapters/README.md) covers preload rules, how to turn the adapter off and how to manage your own files.

OpenCode can use the same plain Markdown harness. Use the installer below when you want skills in its native project folder. Cursor, GitHub Copilot and Gemini adapters ship disabled. See the [adapter guide](../../../agents/adapters/README.md#turn-a-target-on-or-off) for their options.

## Install portable skills into another project

Run from this generated project's root. The destination project directory must already exist. Preview the paths, then copy the folders.

```bash
python3 tools/install_skills.py --target opencode --all --project ../my-app --dry-run
python3 tools/install_skills.py --target opencode --all --project ../my-app
```

| Target | Copies to |
|---|---|
| `claude` | `.claude/skills/<name>/` |
| `opencode` | `.opencode/skills/<name>/` |
| `agents` | `.agents/skills/<name>/` |

With the shipped full skill set, `--all` selects `record-decision`, `write-doc` and `write-skill`. The installer selects from the source skill metadata. Use a repeatable `--skill NAME` to copy specific skills, including a tracker-bound skill if the destination has what it needs. Use `--all --include-tracker-bound` only when you intend to copy that whole set. The [skill schema](../reference/front-matter.md#skills) explains the dependency.

The installer copies whole folders. An existing destination is skipped with exit 1 unless you pass `--force`, which replaces the folder. A dry run writes nothing and gives the same exit for a would-be skip. Confirm the expected folders after copying and start a fresh client session to try a skill. The [command reference](../reference/commands.md) lists every flag.
