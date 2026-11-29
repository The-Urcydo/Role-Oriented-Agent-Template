---
title: Curate third-party skill imports
type: decision
status: accepted
summary: Adapt third-party skills and retain source, revision, license, changes and attribution.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Agents-Skills-Roles-Oriented 0003"]
---
# 0010: Curate third-party skill imports

## Context and problem statement

A third-party skill may depend on upstream conventions or carry license conditions. Copying
it unchanged can import hidden dependencies and obscure who wrote it.

## Decision outcome

Review and adapt each legitimate third-party import before shipping it. Keep the source URL,
exact revision or tag, author, license, local changes and import date in the import record.
Record required notices and attribution with the distributed work and keep a maintainer
notice when applicable. Respect the original license's terms and make the history useful for
a future upstream comparison.

The owner's own material consolidated into this repository uses the repository's history
and the ADR `replaces` entries. It needs no per-skill import provenance files merely because
it moved between the owner's repositories.

### Consequences

Updates require comparison and judgment. That review makes the shipped method's dependencies
and license clear.
