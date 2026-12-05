# Decision records

This is the template repository's decision sequence. A generated project has its own
[decision directory](../../template/docs/decisions/README.md) and
[ADR scaffold](../../template/docs/_templates/adr.md). Its first project ADR is 0000.

Follow [ADR 0000](0000-use-madr-for-decision-records.md) when writing a root decision. Take the
next number from `main` and check open pull requests for the same number first. The next number
after this sequence is 0029. An accepted outcome changes through a new numbered record that
supersedes it. The `replaces` list records the origin of consolidated decisions. Local links
resolve from this directory. Shipped files cited here are under `../../template/`.

| Record | Decision |
|---|---|
| [0000](0000-use-madr-for-decision-records.md) | Use MADR for decision records |
| [0001](0001-consolidate-the-template-and-harness.md) | Consolidate the template and harness |
| [0002](0002-use-template-as-the-single-source.md) | Use `template/` as the single source |
| [0003](0003-separate-docs-work-and-harness.md) | Separate docs, work and harness |
| [0004](0004-organize-docs-by-audience-and-type.md) | Organize docs by audience and type |
| [0005](0005-keep-the-harness-tool-neutral.md) | Keep the harness tool-neutral (the sentence retaining three disabled adapters superseded by 0026; the rest stands) |
| [0006](0006-keep-the-role-roster-and-admission-test.md) | Keep the role roster and admission test (roster superseded by 0018; admission test restated there) |
| [0007](0007-use-flat-skills-and-charter-skill-lists.md) | Use flat skills and charter skill lists |
| [0008](0008-separate-charter-routing-from-skill-method.md) | Separate charter routing from skill method |
| [0009](0009-declare-skill-dependencies-for-standalone-installation.md) | Declare skill dependencies for standalone installation |
| [0010](0010-curate-third-party-skill-imports.md) | Curate third-party skill imports |
| [0011](0011-require-python-3-13.md) | Require Python 3.13 |
| [0012](0012-start-releases-at-v0-1-0.md) | Start releases at v0.1.0 (migration and upgrade-test promise superseded by 0019; the start at v0.1.0 stands) |
| [0013](0013-single-owner-organization-access.md) | Keep single-owner organization access (superseded by 0025) |
| [0014](0014-protect-main-and-report-security-privately.md) | Protect main and report security privately |
| [0015](0015-delegate-merges-under-a-guard.md) | Delegate merges to the orchestrator under a guard (superseded by 0017) |
| [0016](0016-delegate-authority-by-grant.md) | Delegate authority by grant (superseded by 0018) |
| [0017](0017-agent-review-replaces-owner-approval.md) | Agent review replaces owner approval for merges |
| [0018](0018-fold-the-harness-into-four-roles.md) | Fold the harness into four roles (advisor builds-nothing and merges-nothing rule superseded by 0020; the advisor-only rule for talking to the owner superseded by 0023; the rest stands) |
| [0019](0019-retire-the-migration-promise-and-add-a-merge-policy.md) | Retire the migration promise and add a merge policy question (the sentence that a generated project gets no merge guard superseded by 0021; the default answer `agent` superseded by 0026; the rest stands) |
| [0020](0020-let-the-advisor-do-orchestrate-or-delegate.md) | Let the advisor do, orchestrate or delegate the work |
| [0021](0021-ship-a-merge-guard-to-generated-projects.md) | Ship a merge guard to generated projects (the tool only; it changes no instruction about how to merge; the routing it deferred is taken by 0022) |
| [0022](0022-route-agent-merges-through-the-shipped-guard.md) | Route agent merges through the shipped guard (extends 0021) |
| [0023](0023-define-who-asks-the-owner.md) | Define who asks the owner (supersedes 0018 only for the advisor-only rule; the rest of 0018 stands) |
| [0024](0024-let-a-role-land-its-own-record.md) | Let a role land its own record on the item branch (clarifies rule 8; supersedes no accepted record) |
| [0025](0025-move-the-repository-to-the-owners-personal-account.md) | Move the repository to the owner's personal account (supersedes 0013) |
| [0026](0026-default-to-owner-merges-and-the-standard-profile-and-drop-unmaintained-adapters.md) | Default to owner merges and the standard profile, and drop unmaintained adapters (supersedes 0005 only for its adapter-support sentence and 0019 only for the default `merge_policy` answer) |
| [0027](0027-publish-the-skills-through-a-generated-mirror-repository.md) | Publish the skills through a generated mirror repository (relates to 0002, 0005 and 0009; supersedes none) |
| [0028](0028-ask-clarifying-and-decision-questions-and-keep-an-advisor-plan.md) | Ask clarifying and decision questions and keep an advisor plan (extends 0023 and amends how the escalation protocol asks; supersedes none; a breaking change for generated projects) |

Use the [guard audit instructions](0015-delegate-merges-under-a-guard.md#audit-across-the-cutover)
to resolve a historical `Delegated-under: ADR-0015` trailer against the guard decision effective
when the merge ran. New merges carry `Delegated-under: ADR-0017`. Record 0017 also replaces the
owner-approval requirement in records 0013, 0014 and 0016; their other decisions stand unless later superseded.
Record 0025 supersedes the remaining access model of 0013. Record 0018
replaces the eight-role roster of 0006 and supersedes 0016; the admission test of 0006 stays in force.
Record 0019 retires the migration and upgrade-test promise of 0012 (its start at v0.1.0 stands) and adds the
`merge_policy` question that 0017 announced.
Record 0020 lets the advisor build or merge in small work and orchestrate medium work itself, and supersedes only the advisor's
builds-nothing and merges-nothing rule of 0018; the review rules stand.
Record 0021 ships a Python merge guard tool to generated projects with the `github` module, and supersedes only the
sentence of 0019 that says a generated project does not get the guard. It changes no instruction about how to
merge, the ruleset stays the enforced gate, and this repository keeps its bash guard.
Record 0022 extends 0021 and takes the routing decision it deferred: under `agent` the orchestrator merges through the shipped guard, run from the default branch's own commit, when the default branch has it, and under `owner` the guard stays optional. It supersedes nothing, and the guard's code does not change.
Record 0023 defines who asks the owner: chat, by the advisor or any session the human started; a spawned agent reports to its parent; `work/HUMAN.md` is the record, not the channel. It supersedes only the sentence of 0018 that makes the advisor the only role that talks to the owner.
Record 0024 treats a role's own commits on its item's same-repository pull-request branch as briefed work, and limits the reviewer to one checked record-landing procedure. It changes neither merge authority nor grant delegation.
Record 0025 moves the repository to the owner's personal account. ADR 0017's merge gate and review tiers stand; the organization access context no longer applies.
Record 0026 sets new-project defaults and removes three unmaintained adapters, with only the partial supersessions listed in its body.
Record 0028 gives every role that asks the owner two kinds of question (clarifying, decision), moves the advisor to frontier rounds of at most 18 questions and adds the git-ignored advisor plan. It supersedes no accepted record: it extends the statement 0023 put in the escalation protocol, and the advisor's choice of way moves into the Confirm statement that 0020 already names. It is a breaking change for generated projects.
