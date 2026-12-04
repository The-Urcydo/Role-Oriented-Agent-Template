---
title: Default to owner merges and the standard profile, and drop unmaintained adapters
type: decision
status: accepted
summary: New projects start with the standard profile and owner-granted merges, while the template keeps Claude Code and open-standard guidance and removes three unmaintained adapters.
date: 2026-12-04
decision_makers: human
supersedes: ["0005", "0019"]
replaces: []
---
# 0026: Default to owner merges and the standard profile, and drop unmaintained adapters

## Context and problem statement

First-time users currently meet the full profile and autonomous agent merges as defaults. The template also ships
three disabled adapters that have no tests against their real tools, so they can break silently as those tools
change. What defaults and supported adapter surface should a new project receive?

## Decision drivers

- A new project starts with a safe, lighter set of modules and owner-granted merges.
- Users can explicitly opt into the full profile or agent merges.
- Keep portable `AGENTS.md` and `.agents/skills` guidance alongside the Claude Code integration.
- Ship only adapter outputs the maintainers actively support.
- Existing projects retain their recorded Copier answers.

## Considered options

- Keep the full profile and agent merges as defaults, retaining the disabled adapters.
- Default to the standard profile and owner merges, while retaining the disabled adapters.
- Default to the standard profile and owner merges, keep Claude Code and the open standard, and remove the unmaintained adapters.

## Decision outcome

Choose the standard profile and owner-granted merges by default. A user opts into the full profile while answering
the Copier question, and opts into `agent` merges with `--data merge_policy=agent` at `copier copy` or
`python -m copier update --trust --data merge_policy=agent` for an existing project.

Keep Claude Code generated files and the portable `AGENTS.md` and `.agents/skills` path used by Codex and OpenCode.
Remove the Cursor, GitHub Copilot and Gemini CLI adapters from the template. Users who want tool-specific
configuration can generate it from `AGENTS.md` with a dedicated compiler such as rulesync or ruler.
Keep `.cursor/` and `.gemini/` in `agents/sensitive-paths.txt`: projects may still hold agent instructions there,
and edits to those paths continue to require Tier 2 review.

### Relation to accepted records

This record supersedes only the sentence in [ADR 0005](0005-keep-the-harness-tool-neutral.md) that says:

> Keep the disabled Cursor, Copilot and Gemini adapters at their existing behavior and support status.

The rest of ADR 0005 stands: canonical sources stay portable, tool-specific behavior belongs at adapter boundaries,
and Claude Code and OpenCode remain supported.

This record also supersedes only the default answer `agent` chosen for `merge_policy` in [ADR 0019](0019-retire-the-migration-promise-and-add-a-merge-policy.md).
The question and both policy choices remain; the rest of ADR 0019 stands.

### Consequences

- Good: first-time users get a smaller profile and each merge requires the owner's grant unless they opt in.
- Good: the maintained Claude Code adapter and open-standard guidance remain available.
- Bad: a project that enabled a removed adapter keeps its generated files, but `sync_agents.py` no longer updates them.
  Release notes must name the affected paths (`.cursor/rules/`, `.github/copilot-instructions.md` and
  `.gemini/settings.json`) and tell users to remove them by hand if no longer needed. Remove unsupported target
  entries from `agents/adapters/targets.json` before running `sync_agents.py`.
- Neutral: Copier preserves recorded answers, so existing projects do not change profile or merge policy just
  because the new-project defaults changed.

## More information

- [Merge policy](../../template/docs/dev/explanation/merge-policy.md)
- [Use the repo with other agent tools](../../template/docs/dev/how-to/use-with-other-agents.md)
- [Decision index](README.md)
