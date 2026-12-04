---
title: Let the advisor do, orchestrate or delegate the work
type: decision
status: accepted
summary: In Implement mode the advisor runs confirmed work one of three ways, by its size: it does small work itself, orchestrates medium work itself or delegates large work to an orchestrator. The review rules do not change.
date: 2026-12-02
decision_makers: human
supersedes: ["0018"]
replaces: []
---
# 0020: Let the advisor do, orchestrate or delegate the work

## Context and problem statement

[ADR 0018](0018-fold-the-harness-into-four-roles.md) makes the advisor the only role that talks to the
owner, and says its `never` list holds that it builds nothing and merges nothing. The `advisor-partner`
skill follows it: in Implement mode the advisor spawns either one builder that it coordinates itself, or
an orchestrator. It never does the work, however small.

That costs more than it protects:

- A one-file fix, or a merge, a tag or a release that the owner asked for, takes a spawned session, a brief
  and a hand-over. The advisor already holds the context and the owner's words.
- Medium work (one or two pull requests) gains from the context the advisor already holds. Spawning an
  orchestrator throws that context away.
- The protection it was meant to give is the independence of review, and the review rules already give
  it: the tier comes from the diff, and the role that built a change never reviews it above Tier 0.
  Whether the builder is the advisor or a spawned agent does not change that.

Owner tests of the skill also found three gaps in its wording: the language of the reply, a "do not ask"
instruction that made the advisor list a remaining risk as an assumption instead of asking, and a builder
spawned for work that the advisor could do itself.

Who runs the work the owner has confirmed, and may the advisor build or merge?

## Decision drivers

- Small work should not cost a session and a hand-over.
- Work that benefits from the advisor's context should keep it.
- The owner stays in control: they should accept how the work is run, not find out afterwards.
- Review independence must not weaken: the tiers, the guard and the permissions are the gate, not the
  role that holds the pen.
- An agent that starts small and finds the work larger must be able to change course, and an agent that
  starts large must not quietly shrink its own review.
- The advisor charter, the skill, the orchestrator skill and this record must say the same thing.

## Considered options

- Keep "the advisor builds nothing and merges nothing": it always spawns.
- Three ways, chosen by the advisor from the size of the work and its own context, and accepted by the
  owner with the Confirm statement.
- Size-only rules with no choice: a fixed table of changed lines or pull requests picks the way.

## Decision outcome

Chosen option: "Three ways", because it keeps the owner's single confirmation point, spends a session only
when the work needs one, and leaves every review rule where it was.

### The three ways

In Implement mode the advisor chooses one way for the confirmed work.

| Way | For | The advisor |
|---|---|---|
| Do it yourself | Small work: at most one pull request of about Tier 0 or Tier 1 size (up to about 300 changed lines) with no open design decision. Also an operation the owner asked for, such as a merge, a tag or a release | Wears the builder role and, for a merge, the role the merge policy names. It says so in the pull request description, as the root `AGENTS.md` of a generated project already requires of a session that wears several roles. It spawns no builder |
| Orchestrate it yourself | Medium work: one or two pull requests, or work that gains from the context the advisor already holds | Follows `orchestrate-work` itself: it spawns builders and reviewers and does not build |
| Delegate to an orchestrator | Large work: several pull requests, long-running work, or an advisor context that is already heavy | Spawns an orchestrator with the confirmed brief and does not interfere until it reports. This is the earlier behaviour |

- **The choice.** The advisor states the way and the reason in the Confirm statement. The owner accepts
  the way together with the statement.
- **Switching.** Midway the advisor may move only up (do it yourself, then orchestrate, then delegate),
  with a one-line notice to the owner. It never moves down without the owner.
- **Irreversible actions.** A tag, a release or any other irreversible action still needs the owner's
  explicit request, as before. A merge follows the project's merge policy (`merge-work`): under `agent`
  the gate decides, under `owner` the owner's grant does.
- **Review.** The tier comes from the diff, computed with the project's review-tier tool when it has one.
  Whoever builds never reviews their own work above Tier 0, the advisor included. Tier 1 keeps an
  independent reviewer in a fresh context; the owner chose this explicitly, so a small change that the
  advisor built is still reviewed by another session. Tier 2 needs a reviewer from a different vendor than
  the builder, plus the security lens.

### Three wording fixes

- **Language.** The advisor replies in the language of the owner's latest message, even when the skill,
  the repository and the files are in English. Files stay in English.
- **"Do not ask".** When the owner says not to ask but a high-risk point, an ambiguity or a contradiction
  remains, the advisor still asks exactly that question, briefly, and says why. Listing it as an assumption
  is not enough.
- **Small work.** The advisor does not spawn a builder for work it can do itself. The three ways replace
  the earlier rule to choose one builder, coordinate it and not build.

### What this record supersedes

It supersedes ADR 0018 only for the advisor's rule that it builds nothing and merges nothing, in the roster
section and in the `never` list of the advisor charter. The four roles, the folding of the old roles, the
admission test and the review-tier tool of ADR 0018 stand, and so do the review tiers and the merge gate
of [ADR 0017](0017-agent-review-replaces-owner-approval.md) and the merge policy of
[ADR 0019](0019-retire-the-migration-promise-and-add-a-merge-policy.md). The accepted body of ADR 0018 is
not edited; the decision index notes the supersession.

### Consequences

- Good: small work and an owner-requested merge, tag or release cost no extra session; medium work keeps
  the advisor's context; the owner sees and accepts the way before anything starts; a one-way rule for
  switching stops a review from shrinking midway.
- Bad: an advisor that builds holds more in one context, and wears two roles in one session, which is
  declared in the pull request description but not enforced by a tool; a wrong size estimate costs a move
  up and a notice; the choice between way 2 and way 3 is a judgment, not a computed number.
- Neutral: the guard, the tier floors, the permissions, the workflows and `review_tier.py` are unchanged.
  The earlier behaviour remains as way 3.

### Confirmation

- The advisor charter, the `advisor-partner` skill with its references and the `orchestrate-work` skill
  of the shipped template say the same three ways. [Template tests](../../tests/test_template.py)
  generate projects and run `check.py --strict`, which keeps the skill body within its line limit. The
  stale statement that changes under `agents/` need the human's approval before merge, which the charter
  repeated, is replaced by the project's merge policy in the charter and the nested rules.
- This change is Tier 2 itself: it edits `template/agents/`, so a reviewer from a different vendor than the
  builder, with the security lens, posts `agent-review` before it merges.

## Pros and cons of the options

### Keep "the advisor builds nothing and merges nothing"

- Good: one simple rule; the advisor's context stays light; no change to any charter.
- Bad: every small change or owner-requested operation pays for a session and a hand-over; the advisor's
  context is thrown away for medium work; the review independence it protects is already given by the tier
  rules.

### Three ways

- Good: the work gets the cheapest way that keeps review independent; the owner accepts the choice; the
  largest work keeps today's path.
- Bad: a judgment call for the advisor at the boundaries; one more concept for an agent to read.

### Size-only rules with no choice

- Good: no judgment and nothing to explain to the owner.
- Bad: lines of change do not say whether the advisor's context helps or whether a design decision is
  open; a rule that ignores them misclassifies work in both directions, and the owner can no longer
  steer the choice.

## More information

- [ADR 0017](0017-agent-review-replaces-owner-approval.md) for the tiers and the merge gate, and
  [ADR 0018](0018-fold-the-harness-into-four-roles.md) for the roster this record adjusts.
- The shipped [advisor skill](../../template/agents/skills/advisor-partner/references/spawning.md), the
  [advisor charter](../../template/agents/roles/advisor/ROLE.md) and the
  [orchestrate-work skill](../../template/agents/skills/orchestrate-work/SKILL.md).
