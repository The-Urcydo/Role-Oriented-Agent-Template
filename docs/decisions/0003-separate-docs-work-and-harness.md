---
title: Separate docs, work and harness
type: decision
status: accepted
summary: Give durable knowledge, changing work state and the agent harness their own lifecycles in one project checkout.
date: 2026-11-01
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0001", "Repo-Template 0003"]
---
# 0003: Separate docs, work and harness

## Context and problem statement

Plans, research and handoffs change frequently. Mixing them with durable knowledge makes stale
notes hard to distinguish from current rules. Putting work state in a second repository or branch
separates it from the code and adds a checkout to every handoff.

## Decision outcome

- `docs/` holds durable knowledge with its own document owners, index and decision history.
- `work/` holds current work items, the human queue, research and handoffs. The roles named in the
  item own state according to the work protocol. Commit work state with project code so a fresh
  session can recover the issue, evidence and current implementation from one checkout.
- `agents/` holds the harness: roles, skills and protocols. The harness has its own ownership and
  review rules because changes affect how later sessions work.

### Consequences

Each folder has one lifecycle and reader intent. Work-state changes add history to the project,
and ordinary branch, worktree and single-writer practices keep concurrent edits manageable.
See the [ownership and handoffs explanation](../../template/docs/dev/explanation/ownership-and-handoffs.md).
