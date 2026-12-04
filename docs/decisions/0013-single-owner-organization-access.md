---
title: Keep single-owner organization access
type: decision
status: superseded
summary: Keep four per-machine owner accounts and the admin default with required two-factor authentication.
date: 2026-11-12
decision_makers: human
supersedes: []
replaces: ["Agents-Skills-Roles-Oriented 0008"]
---
# 0013: Keep single-owner organization access

## Context and problem statement

One human works from four home machines using one owner account per machine. The machines
need to create and work on repositories throughout the organization. The owner accepts the
shared administrative trust that comes with this workflow.

## Decision outcome

- The same human's four machine accounts retain organization and repository admin. The
  organization default repository permission remains `admin`.
- Require two-factor authentication for the organization. Treat each machine account's
  credentials as owner credentials, since an organization administrator can change the
  ruleset or security settings.
- Only the human approves a pull request, in person, on the exact head. Accounts driving
  unattended sessions never approve and do not merge under the organization default.
  The [organization context](https://github.com/The-Urcydo/.github/blob/main/AGENTS.md) is the
  entry point and defines which repository rule applies when rules differ. For this repository
  only, [ADR 0015](0015-delegate-merges-under-a-guard.md) permits a guarded delegated merge after
  the human's approval. The approval boundary still applies.
- Revisit this access model before granting access to a second independent human. At that
  point set the default repository permission to `none`, retain required two-factor
  authentication and give agent identities only the write access their work needs.
  Prefer a GitHub App for unattended automation.

### Consequences

The owner avoids per-repository account grants. Compromise of any of the four machine
accounts would give the attacker owner access. Changes to the access model and actual
permissions remain the owner's decisions.

### Confirmation

The owner can verify organization admins, the default repository permission and two-factor
enforcement in the organization settings. [Repository governance](0014-protect-main-and-report-security-privately.md)
covers review and security controls for this repository.
