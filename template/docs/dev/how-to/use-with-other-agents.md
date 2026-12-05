---
title: Use the repo with other agent tools
type: how-to
status: active
summary: Use the shared agent harness with Claude Code, OpenCode or Codex, or install portable skills into another project.
related_code: [tools/sync_agents.py, tools/install_skills.py, agents/adapters/targets.json]
---
# Use the repo with other agent tools

Claude Code, OpenCode and Codex are the supported tools. The harness source is plain Markdown. Use Python 3.13 or newer for the project tools.

## Start a session

1. Have the agent read the project's [root instructions](../../../AGENTS.md) and any scoped rules for the files it will touch. Open those files explicitly if the client does not discover them.
2. Name the role and its charter, for example `agents/roles/builder/ROLE.md`. Give the agent the work item's brief, which carries its record, and the pull request description.
3. Give the agent the checks for the task. Use the [command reference](../reference/commands.md) to confirm the project's tool commands.

## Use the Claude Code adapter

When Claude is enabled in `agents/adapters/targets.json` (the default), `tools/sync_agents.py` generates subagents under `.claude/agents/`, skills under `.claude/skills/` and `CLAUDE.md` shims that import the corresponding `AGENTS.md`. Edit the Markdown source, then run `python3 tools/sync_agents.py`. Run `python3 tools/check.py --strict` to catch drift. The [adapter guide](../../../agents/adapters/README.md) covers preload rules, how to turn the adapter off and how to manage your own files.

OpenCode can use the same plain Markdown harness. Use the installer below when you want skills in its native project folder. To generate Cursor, GitHub Copilot or Gemini CLI configuration from `AGENTS.md`, use a dedicated compiler such as rulesync or ruler.

## Use Codex

Start Codex from the generated project's Git root. In the desktop app, open that folder as the primary folder of a local Codex project. [Use local projects for folders and codebases](https://learn.chatgpt.com/docs/projects?surface=app#app-use-local-projects-for-folders-and-codebases)

Codex loads `AGENTS.md` files along the path from the project root to its starting directory. When starting at the root, point Codex to the scoped `AGENTS.md` files for the directories it will touch. [How Codex discovers guidance](https://learn.chatgpt.com/docs/agent-configuration/agents-md#how-codex-discovers-guidance)

Give Codex the path to the Markdown role charter in `agents/roles/`, the work item's brief and the pull request description. See [Start a session](#start-a-session).

For optional native skill discovery, run this command from the project root.

```bash
python3 tools/install_skills.py --target agents --all
```

This copies portable skills to the project's `.agents/skills/`. Use `--skill NAME` in place of `--all` to install a specific portable skill. The canonical files stay in `agents/skills/`. When the owner starts an owner-invoked workflow, give Codex the path to its canonical file, such as `agents/skills/orchestrate-work/SKILL.md`.

Codex discovers `.agents/skills/` from its working directory up to the Git root. In the Codex CLI or IDE extension, use `/skills` to browse skills or type `$` and select a skill such as `$write-doc`. [Where Codex loads local skills](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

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

With the shipped full skill set, `--all` selects `advisor-partner`, `orchestrate-work`, `record-decision`, `write-doc` and `write-skill`. The installer includes every skill without `metadata.requires`; add `--include-tracker-bound` to `--all` to include the dependent skills, or use a repeatable `--skill NAME` to copy a specific skill. A tracker-bound skill still needs a project with the work tracker. The [skill schema](../reference/front-matter.md#skills) explains the dependency.

The installer copies whole folders. An existing destination is skipped with exit 1 unless you pass `--force`, which replaces the folder. A dry run writes nothing and gives the same exit for a would-be skip. Confirm the expected folders after copying and start a fresh client session to try a skill. The [command reference](../reference/commands.md) lists every flag.

## Install the published skill bundle

The [generated workcharter-skills mirror](https://github.com/nguyenquocduyloc/workcharter-skills) publishes the skills for direct installation. Its contents follow the newest workcharter release tag, with tool-specific metadata generated for the target tools. Tracker-bound skills are included in the bundle, but still need a workcharter-generated project; the mirror does not make them standalone.

Install with `npx skills` for Codex, OpenCode and other supported tools. Pass `--skill '*'` to select every skill (or omit it to choose interactively), and add `-g` for a global installation:

```bash
npx skills add nguyenquocduyloc/workcharter-skills
npx skills add nguyenquocduyloc/workcharter-skills --skill '*'
npx skills add nguyenquocduyloc/workcharter-skills --skill '*' -g
```

In Claude Code, add the marketplace and install its plugin instead:

```text
/plugin marketplace add nguyenquocduyloc/workcharter-skills
/plugin install workcharter@workcharter
```

These are alternative installation routes. Do not install both the `npx skills` copy and the plugin into Claude Code.
