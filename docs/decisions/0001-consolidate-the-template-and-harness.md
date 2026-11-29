---
title: Consolidate the template and harness
type: decision
status: accepted
summary: Maintain the workflow, project structure and skill library as one product and review them together.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Agents-Skills-Roles-Oriented 0001", "Agents-Skills-Roles-Oriented 0007"]
---
# 0001: Consolidate the template and harness

## Context and problem statement

The first port moved eight charters, eight portable skills and five protocols from a Copier
template to a separate skill library. It proved that the procedures could be reused. It also
made a workflow change span two repositories, with two review surfaces and two sets of
instructions for an agent to reconcile.

## Decision outcome

Maintain one Copier product for one human and several agents. Make workflow, layout and skill
changes together in one repository and review a change across those boundaries in one pull request.
The two source trees preserve the history of the first port. The active outcomes are the flat
library and charter skill lists in [ADR 0007](0007-use-flat-skills-and-charter-skill-lists.md), the
routing and method split in [ADR 0008](0008-separate-charter-routing-from-skill-method.md) and
standalone installation in [ADR 0009](0009-declare-skill-dependencies-for-standalone-installation.md).

### Consequences

Agents can read one checkout and the owner can review one coherent change. Portable skills remain
available from the same sources. Real projects are pilots after the consolidation and do not
determine its initial design.
