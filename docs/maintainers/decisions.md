# Maintainer decisions

[Root rules](../../AGENTS.md) govern work on this repository. The [runbook](runbook.md) has the
procedures. [Decision records](../decisions/) capture the governing outcomes, and git preserves
the decision history. Pending work belongs in the repository's issues.

Only `template/` supplies generated projects. A project writes its own ADRs from 0000 using the
scaffold described in [ADR 0004](../decisions/0004-organize-docs-by-audience-and-type.md).

## Standing rules

- **Access.** [ADR 0013](../decisions/0013-single-owner-organization-access.md) and the organization
  context describe the single human owner and how their accounts are used.
  [CODEOWNERS](../../.github/CODEOWNERS) names the accounts that satisfy the repository check.
  Only the human approves, in person, on the exact latest head.
- **Main and security.** [ADR 0014](../decisions/0014-protect-main-and-report-security-privately.md)
  records Code Owner review, merge commits, pinned workflows and private reporting. The required
  check is `ci-gate`. Use the [live ruleset lookup](runbook.md#check-live-rulesets) to confirm
  `protect-main` and any tag rules. The owner handles settings changes in the GitHub UI.
- **Protected paths.** Follow root rule 3. The path lines of `CODEOWNERS` and the first line of
  that rule must agree. [Governance tests](../../tests/test_repo_governance.py) detect drift.
- **Review.** Keep one topic per pull request, branched from `main`. Follow the
  [pull request template](../../.github/pull_request_template.md). Use a reviewer that did not
  build the change. Any one-PR waiver of independent review belongs to the owner and is
  recorded on that PR. A push makes an existing approval stale. Flag that on the PR before pushing.
- **Merging.** [ADR 0015](../decisions/0015-delegate-merges-under-a-guard.md) governs delegated
  merges. The owner handles all other merges. The delegation ends on 2027-02-17,
  inclusive (UTC). The ADR records the revocation, renewal and Phase 2 gates.
  Use its [audit instructions](../decisions/0015-delegate-merges-under-a-guard.md#audit-across-the-cutover)
  to interpret a trailer against the merge's first parent.
- **Owner decisions.** The owner retains approvals, rulesets, repository and organization settings,
  tags and releases, `CODEOWNERS`, acceptance and revision of decision records, secrets and tokens,
  GitHub Apps, billing, visibility, licensing, repository deletion and other irreversible actions.

## Harness

[ADR 0006](../decisions/0006-keep-the-role-roster-and-admission-test.md) governs the eight-role
roster, role hats, conditional scribe, callable researcher and admission test.
[ADR 0007](../decisions/0007-use-flat-skills-and-charter-skill-lists.md) governs the flat skill
library and checked lists. [ADR 0008](../decisions/0008-separate-charter-routing-from-skill-method.md)
separates charter routing from skill method.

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
results before the owner approves it. Workflow lint covers both root and shipped workflow pins.

## Releases

The owner authorizes the first release, `v0.1.0`, after required checks pass and the golden eval
evidence is accounted for. Pre-tag copies are disposable probes.
[ADR 0012](../decisions/0012-start-releases-at-v0-1-0.md) defines when a breaking release requires
a migration and a real upgrade test. Label a PR `breaking` when a released generated project
must take action after an update. Changes to supported Python or Copier floors belong in the
release notes of the breaking release.

Follow the [release procedure](runbook.md#release) for annotated tags and release notes. Treat a
pushed tag as permanent. Keep the template repository's release history in tags and GitHub releases.
