---
title: Keep the harness tool-neutral
type: decision
status: accepted
summary: Keep canonical harness sources portable and generate tool-specific behavior at adapter boundaries.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0002", "Agents-Skills-Roles-Oriented 0004"]
---
# 0005: Keep the harness tool-neutral

## Context and problem statement

The owner uses more than one agent tool. Building each tool's instructions by hand duplicates
the harness, while putting one tool's invocation syntax in the source ties every project to it.

## Decision outcome

Canonical charters, protocols and skills live under `agents/` in portable Markdown. Skill sources
use the [open Agent Skills fields](https://agentskills.io/specification). Local metadata belongs
under `metadata`, and any tool-specific behavior belongs to generated adapters. For example,
`metadata.invocation: user` maps to Claude Code's `disable-model-invocation: true` where supported.

Support Claude Code and OpenCode. Use the generated Claude Code files and the supported OpenCode
skill installation from the same sources. Keep the disabled Cursor, Copilot and Gemini adapters
at their existing behavior and support status. Changes start in the canonical source, followed
by regeneration and a drift check.

### Confirmation

The [adapter config](../../template/agents/adapters/targets.json.jinja),
[sync](../../template/tools/sync_agents.py) and [standalone installer](../../template/tools/install_skills.py)
define the supported paths. [ADR 0009](0009-declare-skill-dependencies-for-standalone-installation.md)
covers standalone portability.
