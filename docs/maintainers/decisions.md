# Maintainer decisions

[Root rules](../../AGENTS.md) govern work on this repository. The [runbook](runbook.md) has the
procedures. [Decision records](../decisions/) capture the governing outcomes, and git preserves
the decision history. Pending work belongs in the repository's issues; the [backlog](backlog.md) holds
decided work that is not yet scheduled.

Only `template/` supplies generated projects. A project writes its own ADRs from 0000 using the
scaffold described in [ADR 0004](../decisions/0004-organize-docs-by-audience-and-type.md).

## Standing rules

- **Access.** [ADR 0013](../decisions/0013-single-owner-organization-access.md) and the organization
  context describe the single human owner and how their accounts are used.
  [CODEOWNERS](../../.github/CODEOWNERS) names the accounts that satisfy the repository check. The
  owner keeps the ruleset, repository settings and every irreversible action; agents do not approve
  and do not change settings.
- **Main and security.** [ADR 0014](../decisions/0014-protect-main-and-report-security-privately.md)
  records merge commits, pinned workflows and private reporting. [ADR 0017](../decisions/0017-agent-review-replaces-owner-approval.md)
  replaces its owner-approval and Code Owner review requirements. The required gates are `ci-gate`
  and the `agent-review` commit status. Use the [live ruleset lookup](runbook.md#check-live-rulesets)
  to confirm `protect-main` and any tag rules. The owner handles settings changes in the GitHub UI.
- **Protected paths.** Follow root rule 3. A change there is Tier 2: a reviewer from a different
  vendor than the builder, plus a security lens. The path lines of `CODEOWNERS` and the first line
  of that rule must agree. [Governance tests](../../tests/test_repo_governance.py) detect drift.
- **Review.** Keep one topic per pull request, branched from `main`. Follow the
  [pull request template](../../.github/pull_request_template.md). Compute the tier from the diff:
  Tier 0 (at most 50 changed lines, Markdown only, no sensitive path, no deletion) is the builder's
  self-check; Tier 1 (at most 300 lines, or any short non-Markdown change) needs an independent
  reviewer in a fresh context; Tier 2 (more than 300 lines, any sensitive path, or any deleted or
  renamed file) needs a reviewer from a different vendor plus a security lens. `template/tools/review_tier.py`
  computes the tier from the diff and the [sensitive-path list](../../.github/sensitive-paths.txt); the
  merge guard computes the same floor, and a test keeps the two equal; the one exception is a binary
  file, which the tool counts as over 300 lines and the guard cannot (GitHub gives it no line count),
  so the tool is stricter there. The orchestrator may raise a tier, never lower it. The reviewer posts
  `agent-review` on the exact head with the tier and reviewer named. A push makes that status stale.
- **Findings.** Blocking: red CI, a spec mismatch, a security issue, data loss or a broken contract.
  A minor finding is fixed in the same pull request if it takes one round; otherwise it is filed to
  the inbox. Six fix loops, then escalate.
- **Merging.** [ADR 0017](../decisions/0017-agent-review-replaces-owner-approval.md) governs. An
  agent merges only through `.github/scripts/merge_guarded.sh`. The guard checks the open PR, the
  same-repository head, base `main`, the reviewed head and file list, `ci-gate`, `agent-review`,
  every check run and `mergeable_state`; it pins the merge to the head and writes
  `Delegated-under: ADR-0017`. If `main` breaks after a merge, an agent may open and merge a revert
  under the same gate. The owner is notified only on failure.
- **Owner decisions.** The owner keeps GitHub settings and rulesets, organization settings, and
  security-risk acceptance that depends on those settings. Irreversible actions need an explicit owner
  request, quoted with the date, in the pull request or the session: deleting or archiving a
  repository, changing visibility, force-pushing or deleting a protected branch, deleting tags or
  releases, publishing a release, creating or rotating secrets or tokens, changing rulesets or
  organization settings, and deleting data outside git history. An ordinary merge is not irreversible:
  a merge commit can be reverted, and it stays automated through the Tier 2 gate. Decision records,
  `CODEOWNERS`, the harness files and every other tracked file are accepted by merging their PR
  through that gate.

## Harness

[ADR 0018](../decisions/0018-fold-the-harness-into-four-roles.md) governs the four-role roster
(advisor, orchestrator, builder, reviewer), where the planner, scribe, architect, researcher and
security roles went, and the review-tier tool. It supersedes the eight-role roster of
[ADR 0006](../decisions/0006-keep-the-role-roster-and-admission-test.md) and restates its admission
test, which stays in force with role hats and fresh independent review.
[ADR 0007](../decisions/0007-use-flat-skills-and-charter-skill-lists.md) governs the flat skill
library and checked lists. [ADR 0008](../decisions/0008-separate-charter-routing-from-skill-method.md)
separates charter routing from skill method.

[ADR 0020](../decisions/0020-let-the-advisor-do-orchestrate-or-delegate.md) lets the advisor run
confirmed work one of three ways: do small work itself, orchestrate medium work itself, or delegate
large work to an orchestrator. It supersedes only the advisor's rule of ADR 0018 that it builds nothing
and merges nothing. The review tiers, the guard and the permissions do not change: whoever builds never
reviews their own work above Tier 0, the advisor included.

[ADR 0019](../decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md), as partly
superseded by [ADR 0026](../decisions/0026-default-to-owner-merges-and-the-standard-profile-and-drop-unmaintained-adapters.md), adds the
`merge_policy` Copier question (`owner` by default, or `agent`) that rule 8 of a generated project's
root `AGENTS.md`, its orchestrator charter, its default-branch ruleset and its merge docs follow. A
shipped merge text must read right for both values: the template tests render each.

Golden eval fixtures exercise the harness in CI without running a real agent. The
[eval guide](../../template/agents/evals/README.md) distinguishes fixture and live evidence.

## Supported versions

[ADR 0011](../decisions/0011-require-python-3-13.md) sets the Python 3.13 minimum. The
[contributor support policy](../../CONTRIBUTING.md#supported-python-versions) covers support
windows. The [root test workflow](../../.github/workflows/test.yml) defines the current
matrix, including the latest and floor Copier jobs on Python 3.13, the 3.14 job and the
informational 3.15 job. The `ci-gate` job aggregates the matrix.

[Development dependencies](../../requirements-dev.txt) list supported floors. Generated
project tools use the standard library. The [Dependabot configuration](../../.github/dependabot.yml)
sets the version-update cadence. Read a PR's changed pins, minimum supported Python and test
results before the reviewer posts `agent-review`. Workflow lint covers both root and shipped
workflow pins.

## Releases

The owner authorizes each release after required checks pass and the golden eval evidence is
accounted for. [ADR 0012](../decisions/0012-start-releases-at-v0-1-0.md) started the line at
`v0.1.0`. [ADR 0019](../decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md)
retires the migration and upgrade-test promise of that record. Label a PR
`breaking` when a released generated project must take action after an update. The release notes of
a breaking release list the affected paths and the exact manual steps, and the maintainer runs those
steps on a project generated from the previous release before tagging. `copier update` stays the
supported path and its smoke test in `tests/` stays; a Copier migration is optional, written only
when it is cheap and safe. Changes to supported Python or Copier floors are breaking and belong in
the release notes. The notes of each release are kept in [release-notes/](release-notes/).

Follow the [release procedure](runbook.md#release) for annotated tags and release notes. Treat a
pushed tag as permanent. Keep the template repository's release history in tags and GitHub releases.
