---
title: Start releases at v0.1.0
type: decision
status: accepted
summary: Start the release line at v0.1.0 and carry the migration and upgrade-test policy forward from that release.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0008"]
---
# 0012: Start releases at v0.1.0

## Context and problem statement

The consolidated product has a clean release history. Earlier migration artifacts addressed
released layouts in its predecessor. Keeping those artifacts would imply a supported upgrade
chain across histories that the owner has reset.

## Decision outcome

The first release is `v0.1.0`, after required checks and golden eval evidence are accounted for
and the owner authorizes the release. Copies made before the tag are probes. The previous
template's migrations and corresponding historical upgrade tests stay in source history.

From the first release onward, a breaking upgrade of a released project ships an appropriate
Copier migration and an upgrade test that updates a real generated project across the change.
Call out affected paths and manual action in the release notes. Exercise local project
changes and cut-module persistence where the migration can affect them.

### Confirmation

Follow the [maintainer release procedure](../maintainers/runbook.md#release) and its
[release policy](../maintainers/decisions.md#releases). Keep an actual generated-project
upgrade path in the [template tests](../../tests/test_template.py).
