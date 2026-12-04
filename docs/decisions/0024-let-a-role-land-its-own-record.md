---
title: Let a role land its own record on the item branch
type: decision
status: accepted
summary: A role's own commits on its item's same-repository pull-request branch are briefed work and need no grant; the reviewer lands only the listed record files through one checked procedure, never code, a forge approval, a merge or a pull-request comment.
date: 2026-12-04
decision_makers: human
supersedes: []
replaces: []
---
# 0024: Let a role land its own record on the item branch

## Context and problem statement

The shipped builder pushes code and item records to its pull-request branch. The reviewer writes a review
record and routes the item, but its brief says it must not push. Root rule 8 and the escalation protocol
require a grant for shared state without saying whether that includes the item's own branch. A procedure
that lands the review record cannot resolve that authority question by itself.

Draft PR #49 proposes one record-landing procedure and leaves two decisions open: whether the role's own
commits need a grant, and whether the reviewer's write limit allows its record to land. On 2026-12-04 the
owner chose answer A for both. The new pull request ports the harness text onto current `main`; the new
golden task proposed by #49 is a follow-up.

## Decision drivers

- Code and its review record must reach the same branch before the final head is cleared for merge.
- A reviewer may record its independent judgment, but may not change the work it judges.
- Record landing must check the whole history, including a builder's hand-back after a human accepts a major.
- The merge gate and the owner's grants must keep their existing scope.
- The procedure and the reviewer's limit each need one authoritative home.

## Considered options

- Treat all pushes as shared state: require a grant for a builder's or reviewer's item-branch commits.
- Treat a role's own item-branch commits as briefed work, with the reviewer limited to checked record landing.
- Let the reviewer push fixes as well as records on the item branch.

## Decision outcome

Chosen option: "a role's own item-branch commits are briefed work", with the reviewer's record-only limit.
The owner confirmed these decisions on 2026-12-04:

- **Rule 8.** A role's own commits to its item's pull-request branch in the same repository are part of
  the briefed work, not shared state, and need no grant. That branch is neither a fork nor the default
  branch. The builder pushes code and records; the reviewer pushes only the landing procedure's record
  files, after its linear-history and file-list checks. The default branch, forks, merges, forge approvals
  and pull-request comments stay shared state. This holds under both merge policies.
- **Reviewer limit.** The reviewer never pushes code or a file outside that record list, approves on the
  forge, merges or comments on the pull request. State this limit once, in the reviewer charter; the brief
  template and review-tier reference point to it.
- **One procedure.** `orchestrate-work/references/review-tiers.md`, "Land the record, then post the status",
  owns the landing method. Charters keep the routing commands and link to it. Only the role's own record
  changes may land; an unexpected change stops the procedure. A human's acceptance of a major carries
  forward only across a checked record-only range from the original accepted review head, including both
  handoffs, with the brief's criteria and other body text unchanged.
- **Final head.** Calculate the tier before landing, even without a tracker, and again after tracked records
  land. A floor above the review performed stops the push and status. Record the reviewed-files manifest
  after landing, including the record files, reconcile it with the live pull request, then post the status
  on that landed head under `agent`; under `owner`, only with the owner's own grant. Otherwise return
  the verdict without a status.

### Relation to accepted records

This record clarifies rule 8's shared-state boundary; it supersedes no accepted ADR. The reviewer already
owns its review records under [ADR 0018](0018-fold-the-harness-into-four-roles.md); its `read-only` access is
a hint that permits its item files, not a ban on recording a review. Its independent-review rules stand.
[ADR 0017](0017-agent-review-replaces-owner-approval.md) still requires the status and reviewed file list on
the exact final head. [ADR 0022](0022-route-agent-merges-through-the-shipped-guard.md) still controls the
trusted merge route, and [ADR 0023](0023-define-who-asks-the-owner.md) still controls who asks the owner.
No merge authority, grant delegation, archive procedure or merge-guard code changes here.

### Consequences

- Good: the record and item move reach the branch before the status, with no grant round trip for briefed work.
- Good: a record commit cannot carry a code fix or rewrite the brief under the reviewer's authority.
- Bad: the reviewer must inspect every intervening commit and the allowed fields, not only the final diff.
- Neutral: the gate cannot prove reviewer identity or honest review; the independent review and security lens remain required.

## More information

- [Escalation protocol](../../template/agents/protocols/escalation.md), "Grants and delegation"
- [Reviewer charter](../../template/agents/roles/reviewer/ROLE.md)
- [Landing procedure](../../template/agents/skills/orchestrate-work/references/review-tiers.md)
- [Decision index](README.md)
