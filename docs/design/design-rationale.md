---
title: Why the repo is organized this way
type: explanation
status: active
summary: Why the template separates durable docs from work state, keeps a tool-neutral harness, and builds optional parts as modules.
---
# Why the repo is organized this way

The template lets one human and several agents work across fresh sessions. Its structure gives each artifact an owner, a place in the workflow and a reason to be read.

## 1. Docs, work and the harness have different lifetimes

Work items change daily. Architecture, reference and decisions stay useful across work items. The split gives `docs/` durable knowledge, `work/` current state and `agents/` the rules for how work happens. Each folder has one lifecycle and an owner. See [ADR 0003](../decisions/0003-separate-docs-work-and-harness.md).

## 2. Context is a budget

Standing rules and commands stay short in `AGENTS.md`. Index summaries help an agent choose which pages to open, and each session reads the detailed material for its task. The [context budget](context-budget.md) records the loading model, the fixed startup measurement and the limits of the evidence.

## 3. Charters route and skills carry procedures

A charter gives a session its responsibility, read order, limits and completion criteria. It owns decisions about who acts next or when an item changes state. A skill carries a reusable procedure, including what to check and when to stop. Separating the two lets multiple roles list one procedure, keeps routing in one place and makes a procedure available when its task comes up. Add a role when the work needs a separate owner, access level, independent checker or context window. See [ADR 0006](../decisions/0006-keep-the-role-roster-and-admission-test.md), [ADR 0007](../decisions/0007-use-flat-skills-and-charter-skill-lists.md) and [ADR 0008](../decisions/0008-separate-charter-routing-from-skill-method.md).

Markdown under `agents/` is the harness source. Adapters generate tool-specific files. The standalone installer uses the same source and selects portable folders by default. A tracker-dependent procedure can use project tools directly and declares the dependency. See [ADR 0005](../decisions/0005-keep-the-harness-tool-neutral.md) and [ADR 0009](../decisions/0009-declare-skill-dependencies-for-standalone-installation.md). The project guides cover [adding a role](../../template/docs/dev/how-to/add-a-role.md) and [writing a skill](../../template/docs/dev/how-to/add-a-skill.md).

## 4. Parallel work depends on ownership and evidence

Folder READMEs and role charters declare a single writer for a path. Separate Git worktrees isolate writers, and tools lock shared allocation such as decision numbers. A work item's record, in the front matter of its brief, holds the current state, the evidence and who built and reviewed the change, so a fresh session can reproduce the evidence and verify the work independently. See the [project explanation of ownership and handoffs](../../template/docs/dev/explanation/ownership-and-handoffs.md).

## 5. Optional parts can be cut

Optional modules declare the paths they own. Core links stay within core, so a project can remove a module without breaking its entry points. The module tool removes those paths, rebuilds indexes and records the choice in Copier's answers for future updates. See [ADR 0002](../decisions/0002-use-template-as-the-single-source.md).

The design adds a few concepts at setup, introduces a small record-keeping cost per item and requires regeneration when sources change. The tools use standard-library Python. Copier is needed for generation and updates. The project procedures live in the [contributor docs](../../template/docs/dev/README.md).
