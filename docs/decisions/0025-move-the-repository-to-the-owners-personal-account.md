---
title: Move the repository to the owner's personal account
type: decision
status: accepted
summary: Keep the repository in the owner's personal GitHub account and use the ruleset and independent review tiers as the merge gate while agents share the owner's credentials.
date: 2026-12-04
decision_makers: human
supersedes: ["0013"]
replaces: []
---
# 0025: Move the repository to the owner's personal account

## Context and problem statement

One human now works from one machine with one account. The organization existed only to hold four
per-machine accounts for that human. The repository has moved from
[`The-Urcydo/Role-Oriented-Agent-Template`](https://github.com/The-Urcydo/Role-Oriented-Agent-Template)
to [`nguyenquocduyloc/workcharter`](https://github.com/nguyenquocduyloc/workcharter).

Which account model and merge controls fit the repository now?

## Decision drivers

- Keep routine repository work under the owner's existing identity without maintaining per-machine accounts.
- Preserve a checkable merge gate and the review tiers that reduce risk for harness changes.
- Give agents a distinct GitHub identity before another human gets access or the owner wants the owner and agent activity separated on GitHub.
- Keep the owner's account protected with two-factor authentication.

## Decision outcome

The repository lives at `nguyenquocduyloc/workcharter`. The name `workcharter` names the role charters and
the working agreement between the owner and the agents.

There is one account: the owner's. Agents run under the owner's credentials on the owner's machine, so
GitHub cannot tell an agent's push or status from the owner's. The merge gate remains the ruleset requiring
`ci-gate` and `agent-review`, with merge commits only, and the review tiers of
[ADR 0017](0017-agent-review-replaces-owner-approval.md). The `agent-review` description names the
reviewer's vendor and model.

Before a second human gets access, or when the owner wants agent and owner activity separated on GitHub,
give agents their own identity, preferably a GitHub App, with only the write access they need. Keep
two-factor authentication on the owner account. The organization context at `The-Urcydo/.github` no longer
applies to this repository.

### Supersession

This record supersedes [ADR 0013](0013-single-owner-organization-access.md), including its four-account
organization access model. [ADR 0017](0017-agent-review-replaces-owner-approval.md) still governs the merge
gate and review tiers; this record does not change them.

### Consequences

- Good: one owner account represents the human across the one machine, without per-machine account grants.
- Bad: GitHub cannot distinguish the owner's and agents' pushes or statuses under shared credentials.
- Neutral: the `ci-gate` and `agent-review` requirements, review tiers, merge commits and two-factor authentication remain.
- Old URLs and `gh:The-Urcydo/Role-Oriented-Agent-Template` redirect only while nothing in the organization reuses the old name.
- History keeps the old names. A later rename of the owner's account requires the same reference sweep again.

## More information

- [ADR 0013](0013-single-owner-organization-access.md), the superseded access decision.
- [ADR 0017](0017-agent-review-replaces-owner-approval.md), the unchanged merge gate and review tiers.
- [Maintainer decisions](../maintainers/decisions.md), current access and merge rules.
- [Decision index](README.md).
