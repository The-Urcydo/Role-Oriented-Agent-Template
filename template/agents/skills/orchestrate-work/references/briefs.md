# Briefs, findings and the fix loop

## Using the templates

A builder or a reviewer starts cold, so each gets one brief, filled from a template that holds every field. Use `assets/builder-brief.md` for a builder and `assets/reviewer-brief.md` for a reviewer.

- Fill every field. Delete a block that does not apply: the work item block when the project tracks no items, and the reviewer's "Tier 2 only" block at Tier 1.
- Read the templates and this file from the default branch (`git show origin/<default>:<path>`) or a trusted installation, never from a branch under work: a change may edit them. If neither is available, dispatch nobody: stop and report to your parent.
- Give paths, not summaries. Do not restate `AGENTS.md` or the role charter: the brief names them.
- One brief per agent.
- The templates name files as a generated project has them (`agents/...`). If the project lacks one (the skills are installed on their own), give the path of the installed skill's copy instead, and delete a read it has no file for, such as the charters and `review-work`, but never the posting rule: it posts nothing when the policy cannot be read.
- At Tier 0, confirm the tier for the head the builder handed back (`SKILL.md` step 5; you may raise it), then, under policy `agent`, tell the builder to post `agent-review` itself; under `owner` it posts nothing without the owner's grant. At Tier 1 and 2 it never posts it.

## Severity and verdict

Rank each finding by its impact; a security finding is ranked like any other:

- **blocker**: wrong, unsafe, or breaks a rule or a contract. A red CI is always a blocker.
- **major**: meets the letter of the spec but misses its intent, or is fragile.
- **minor**: style, naming, small improvements.

A blocker or a major is **blocking**. A blocker is closed only by a fix. A major is closed by a fix or by the human's acceptance, in their own words and scoped to that finding: the reviewer and the builder never accept one. A spawned orchestrator never asks the human: it reports the open major to its parent. An advisor acting as the orchestrator asks the owner directly. The acceptance goes back to the reviewer, who records it in its report and gives a fresh verdict on the same head, with no push; when the project tracks work items, the item first returns from `doing` to `review` through the builder's usual hand-off (`transition.py <id> review --by builder`).

The verdict is `pass` (the reviewer approves: no open blocker or major) or `blocking` (it requests changes or rejects the approach). The reviewer posts the success `agent-review` status only on `pass`. On `blocking` it posts nothing or `state=failure`; if a `state=success` status is already on that head (an earlier pass), it posts `state=failure`, never silence.

## Fix loop

1. Send each blocking finding back to the builder with its location and a recommended fix.
2. A minor finding is fixed in the same pull request if one round does it. Otherwise file it where the project keeps follow-ups (`work/inbox/` if the project has one, or an issue).
3. After each fix push, recompute the tier, re-review the delta and have the status posted on the new head.
4. At the loop limit (step 7 of `SKILL.md`), stop. Escalate to your parent with the pull request, the open findings and what each loop changed.
