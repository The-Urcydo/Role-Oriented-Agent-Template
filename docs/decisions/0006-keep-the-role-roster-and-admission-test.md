---
title: Keep the role roster and admission test
type: decision
status: accepted
summary: Retain eight roles, run roles as hats by default and require fresh independent review and an admission test for new roles.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0007"]
---
# 0006: Keep the role roster and admission test

## Context and problem statement

A fresh session costs context and a handoff. Review needs independence, while routine work can
usually continue in the same session under the next charter.

## Decision outcome

Keep eight roles. Flow roles are orchestrator, planner, builder, reviewer and the conditional
scribe. Architect and researcher are advisory. Security is optional and follows the review
routing in its charter and the review protocol. When required, it runs in a session separate
from the builder and reviewer. These groupings describe how roles are used.

A session may wear more than one hat. Review is performed by a fresh session independent of
the build. Use separate context for isolated or restricted work where it helps. The researcher
is callable, returns research to the caller and leaves ownership and status with the caller.
The scribe runs when the work needs documentation. When the handoff confirms that behavior
and docs are unchanged, review routes the verified item to the orchestrator. Keep QA work
with the existing roles until real-agent baselines show test quality is the failing step.

Add a role only if it has at least one of exclusive ownership of paths or work-item files, a
different access level from its callers, the checker half of a maker/checker pair, or work
output large enough to require its own context window. Keep other methods in the skill library.

### Confirmation

See [dispatch and charters](../../template/agents/README.md), the
[review protocol](../../template/agents/protocols/review.md) and
[golden task fixtures](../../template/agents/evals/README.md).
