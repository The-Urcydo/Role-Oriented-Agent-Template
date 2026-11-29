---
title: Protect main and report security privately
type: decision
status: accepted
summary: Require owner review and ci-gate on main, pin workflows and keep vulnerability reporting private.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Agents-Skills-Roles-Oriented 0006"]
---
# 0014: Protect main and report security privately

## Context and problem statement

This public template distributes workflow and agent instructions. A mistake in a workflow or
skill can reach generated projects. Main needs a review boundary and maintainers need a private
way to receive vulnerability reports.

## Decision outcome

- Protect `main` through pull requests. Require the human owner's Code Owner approval of the
  latest head, dismiss stale approvals on push and keep the ruleset free of bypass actors.
  Use merge commits only. The single required status check is `ci-gate`, the aggregator in
  the [test workflow](../../.github/workflows/test.yml).
- Maintain the catch-all [CODEOWNERS entry](../../.github/CODEOWNERS) and follow
  [root rules](../../AGENTS.md) for protected changes. The
  [organization access decision](0013-single-owner-organization-access.md) governs human
  and unattended account use.
- Route vulnerability reports as described in [SECURITY.md](../../SECURITY.md). Keep secret
  scanning, push protection, private vulnerability reporting, Dependabot alerts and security
  updates enabled.
- Workflows set permissions and pin third-party actions to full commit SHAs. Use a read-only
  default workflow token. The [Dependabot configuration](../../.github/dependabot.yml)
  maintains the tracked update cadence.
- Keep GitHub-managed CodeQL default setup for Actions and Python. CodeQL scans separately
  from the ruleset's `ci-gate` requirement. The
  [guarded-merge decision](0015-delegate-merges-under-a-guard.md) governs how delegated merges
  treat the returned latest check runs.

### Confirmation

Use the [maintainer settings checks](../maintainers/decisions.md#standing-rules) and
[governance tests](../../tests/test_repo_governance.py). The owner reconciles live settings,
including rulesets and CodeQL setup, separately from tracked configuration.
