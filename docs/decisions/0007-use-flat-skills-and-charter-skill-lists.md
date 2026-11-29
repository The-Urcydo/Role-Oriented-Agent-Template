---
title: Use flat skills and charter skill lists
type: decision
status: accepted
summary: Use one skill namespace and a required checked skills list in each role charter.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0005", "Agents-Skills-Roles-Oriented 0002", "Agents-Skills-Roles-Oriented 0005"]
---
# 0007: Use flat skills and charter skill lists

## Context and problem statement

Role bundles and a separate library made a skill's location depend on who used it. A shared
method should keep its identity when a second charter starts using it.

## Decision outcome

Store every skill as `agents/skills/<name>/SKILL.md` with a unique name. Its references, scripts and
assets live in its folder as needed. Every charter has a checked `skills:` list. Use `[]` when a
role uses none. A skill may be listed by more than one charter, and a role's grouping places no
restriction on which skills it lists.

Use the generated roster as the charter-to-skill catalog. Keep security's charter and skill in
the same optional module so a cut removes both. Retain the distinction between a charter list
and the adapter's preload behavior in [ADR 0008](0008-separate-charter-routing-from-skill-method.md).

### Confirmation

[Project checks](../../template/tools/check.py) validate the relationship and the flat namespace.
[Project index sync](../../template/tools/sync_indexes.py) generates the roster. The
[module manifest](../../template/tools/modules.json) defines which paths security owns.
