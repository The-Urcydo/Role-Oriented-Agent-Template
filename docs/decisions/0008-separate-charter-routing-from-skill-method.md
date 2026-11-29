---
title: Separate charter routing from skill method
type: decision
status: accepted
summary: Keep routing and limits in role charters and reusable procedures in skills.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0009", "Agents-Skills-Roles-Oriented 0009"]
---
# 0008: Separate charter routing from skill method

## Context and problem statement

When routing and procedure share a file or repeat across files, each flow correction costs
multiple edits and makes every session read methods it may never use.

## Decision outcome

A charter holds role ownership, routing, trigger conditions, limits and the quality bar. A
skill holds the reusable method for a task: its read order, checks, templates, commands and
evidence. Give each rule one home and link to it from the other file when needed. The
work tracker and protocols provide shared lifecycle and handoff rules. Skills can use that
tracker when they declare its dependency in [ADR 0009](0009-declare-skill-dependencies-for-standalone-installation.md).

The Claude adapter preloads a skill into a subagent only when exactly one charter lists it,
the skill file exists and its metadata does not set `invocation: user`. Shared skills stay
discoverable without preloading them into every charter that lists them. The
[sync source](../../template/tools/sync_agents.py) owns the rule, and the
[front-matter reference](../../template/docs/dev/reference/front-matter.md) describes the schema.

### Consequences

Each role still needs to find and load the skill for a task. A small preload set keeps startup
reads bounded. See the [context budget](../design/context-budget.md) and
[flat library decision](0007-use-flat-skills-and-charter-skill-lists.md).
