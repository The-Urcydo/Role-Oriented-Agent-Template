---
title: Review protocol
type: reference
status: active
summary: How the reviewer verifies a work item independently and how findings are reported and ranked.
owner_role: advisor
---
# Review protocol

Independent review is the main quality gate in a repo with no human in the loop for every change.

## Independence

- The reviewer is never the role that built the item. With a single model playing both roles, use a fresh session with no memory of the build, and read the brief before the builder's summary.
- The reviewer does not fix findings. Fixing makes the reviewer a second builder and removes the second pair of eyes.
- How much independent review a change needs is its review tier, computed from the diff: a reviewer from a different vendor than the builder at Tier 2, a fresh same-vendor session at Tier 1 (`agents/skills/orchestrate-work/references/review-tiers.md`).
- The author of an item's brief is not its only independent reviewer. An important item (one that changes tools, workflows, the agent harness or root rules) is also reviewed by a fresh session that did not write or shape the brief. That reviewer recomputes every count and file list in the brief and the pull request description from the repository.

## Procedure

1. Read `brief.md`, then the pull request description, then the diff. Note anything the diff changes that the brief did not ask for. If the brief's Security review section says `required`, apply the security lens before any verdict ("The security lens" in `roles/reviewer/ROLE.md`, method in `review-security`).
2. Run the checks yourself: `python3 tools/check.py` and the project's tests.
3. For each acceptance criterion: verify it, and record the evidence. "Looks right" is not evidence.
4. Check the rules: ADRs respected, ownership respected, generated files in sync, and the builder's `Docs to update:` line holds against the diff, with the docs and the changelog line it names on the branch. Missing or wrong docs are a reason for `changes requested`.
5. Write `review.md` (template: `work/_templates/review.md`).

## Findings

| Severity | Meaning | Effect |
|---|---|---|
| blocker | Wrong, unsafe, or breaks a rule or ADR | Must fix before done |
| major | Meets the letter but misses the intent, or is fragile | Must fix or be accepted by the human |
| minor | Style, naming, small improvements | Fix now or log a new item |

Each finding states: what, where (file and line), why it matters, and a recommended fix. Do not inflate a style preference into a blocker, and do not soften a data-loss risk into a minor.

A blocker or a major is a **blocking** finding. A blocker is closed only by a fix. A major is closed by a fix or by the human's acceptance, in their own words (`agents/protocols/escalation.md`): the reviewer and the builder never accept it. An orchestrator running `orchestrate-work` does not ask the human: it reports the open major to its parent, and the session that talks to the owner gets the acceptance.

## Verdicts

- **approve**: move to `done` with evidence and the review tier.
- **changes requested**: move back to `doing` with the builder as owner and `--next "fix findings in review.md"`.
- **reject**: the approach is wrong; move to `blocked`, `todo` (to re-plan), or `canceled` (to drop it) with an explanation in `--next`.

In the `orchestrate-work` flow (`agents/skills/orchestrate-work/references/briefs.md`) the verdict is named `pass` or `blocking`: `approve` is `pass`, and `changes requested` or `reject` is `blocking`. The success `agent-review` status is posted only on `pass`, which needs no open blocker or major; on `blocking` the reviewer posts `state=failure` or nothing (`agents/skills/orchestrate-work/references/review-tiers.md`).

A second review is needed after changes requested if any blocker or major was found.

## Routing

Where the item goes after the verdict (the orchestrator after `approve`, the builder after `changes requested`, re-planning after `reject`) and when the security lens applies are in the reviewer's `ROLE.md`. The `review-work` skill is the method.
