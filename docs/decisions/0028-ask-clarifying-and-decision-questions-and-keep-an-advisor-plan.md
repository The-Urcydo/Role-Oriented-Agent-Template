---
title: Ask clarifying and decision questions and keep an advisor plan
type: decision
status: accepted
summary: Every role that asks the owner uses two kinds of question with different formats (clarifying with readings and no recommendation, decision with a reasoned recommendation); the advisor asks in frontier rounds of at most 18 questions and keeps the confirmed decisions in an advisor plan file that survives compaction. A breaking change for generated projects.
date: 2026-12-05
decision_makers: human
supersedes: []
replaces: []
---
# 0028: Ask clarifying and decision questions and keep an advisor plan

## Context and problem statement

The shipped harness asks the owner one way. [ADR 0023](0023-define-who-asks-the-owner.md) says who asks and
where; `agents/protocols/escalation.md` says how. Every question carries "your best reading as the suggested
answer". The `advisor-partner` skill asks at most 8 questions per round in `normal` and one topic at a time
in `long`, and its Advise phase splits the questions (part b) from the recommendations (part c).

Three problems follow.

- A question about what the owner meant gets a suggested answer. The owner is the only source of their own
  intent, and a suggested reading pulls the answer toward the agent's guess.
- A question about a choice gets the same short format, so the owner sees little of the trade-off. Reversible,
  low-cost choices still reach the owner, although the escalation protocol says to decide them.
- The owner's confirmed answers live only in the conversation. A context compaction or a new session loses
  them, and each brief for an orchestrator, builder or reviewer is cut from memory, not from a record.

## Decision drivers

- Owner time and tokens. A choice that is easy to reverse (a Type 2 decision, in Bezos's terms) is the
  asker's to make quickly; one that is one-way or costly (Type 1) deserves the owner's attention and a full
  presentation.
- The existing rule that the owner is not asked about reversible, low-cost choices inside a role, which the
  question format did not support.
- Loss at compaction: what the owner confirmed must survive it and be the source the briefs are cut from.
- One statement of the rules in one file, with the other files pointing to it (the pattern of ADR 0023).

## Considered options

- Keep one question type with the best reading as the suggested answer, and the 8-question rounds.
- Two kinds of question, frontier rounds of at most 18 questions, and an advisor plan file. (Chosen.)
- Two kinds of question, but keep the confirmed answers in the conversation only.
- Two kinds of question, with the confirmed answers in a tracked file (a doc or an item's `brief.md`).

## Decision outcome

Chosen option: two kinds of question, frontier rounds, and a git-ignored advisor plan, because it asks the owner
only what the owner must decide, in the form that fits, and keeps the answer where the next session can read it.

### Two kinds of question

The one statement is the section "Two kinds of question" of `agents/protocols/escalation.md`. Every role that
asks the owner follows it; the root `AGENTS.md`, the `advisor-partner` skill, the orchestrator charter and the
`ambiguous-directive` eval point to it.

- **Clarifying** (about the owner's intent). The asker lists the possible readings as a), b), c) and may add "I
  read it as b" with no reasons. No recommendation. On ambiguity the asker stops at once; one question is fine.
  One lookup is allowed, for facts only, never to choose between meanings. Two or more plausible readings left:
  ask. Exactly one left: record it as `UNCONFIRMED` with the evidence and show it to the owner at Confirm.
- **Decision** (a choice with a trade-off). Asked only when it passes the owner-decision filter: it changes the
  goal, scope or priority; it is one-way or costly to reverse; it needs facts only the owner has (taste,
  budget, deadline); or it contradicts an accepted ADR. The format is a plain list of at most 3 options, the
  recommendation on the recommended option itself with its reasons, the Evaluation Lens and the future impact.
  Every other choice the asker decides and lists as "Advisor-decided", where the owner may veto it.
- A decision question waits only for the clarifying questions it depends on. The queued form
  (`question.py ask`) keeps its fields: for a clarifying question `--recommended` holds the reading the agent
  leans to, with no reasons; for a decision question it holds the reasoned recommendation.

### Rounds

The advisor asks the questions whose prerequisites are settled (the frontier). A question that depends on an
open one waits. A round holds at most 3 topics x 6 questions = 18, clarifying rounds included. The advisor
follows up within a topic until it closes, says so, and opens the next. Ids are unique across the session (a
topic letter plus a number, such as D2) and one letter answers a question. `normal` stops when the
must-haves of the objective are settled; `long` goes on until every branch is closed, edge cases included. The
Advise phase merges its questions and recommendations, so each question carries its recommendation, and the
final part holds only the overall conclusion. Which of the three ways runs the work, the mode after Confirm,
the models and the merge are decision questions in the last section of the Confirm statement,
"Implementation", not in the earlier rounds.

### The advisor plan

`work/plans/<YYYY-MM-DD>-<slug>.md`, from `agents/skills/advisor-partner/assets/plan.md`. The advisor creates
it at the owner's first answer in Advise, Brief and Implement (not Explain), updates it every round and records
the owner's answers verbatim, except that a secret or private personal data in an answer is never copied: the advisor quotes the decision-bearing part and marks the gap `[omitted: <kind>]` (an advisor-decided refinement, stated once in the escalation protocol). Status moves `draft`, `confirmed`, `done`; a `draft` plan is not a grant. The
orchestrator, builder and reviewer briefs are cut from it. It is named the advisor plan to keep it apart from
an item's `plan.md`, the orchestrator's item plan. The folder is git-ignored and `check.py` skips it, like an
item's `scratch/`; the advisor charter lists it under `writes_files`.

### What this record changes

It supersedes no accepted record. It amends how the section "Ambiguous directives: always ask" of
`agents/protocols/escalation.md` asks (the suggested answer, the one lookup) and extends the statement that ADR
0023 put in that file; the answer to who asks is unchanged. It moves the advisor's choice of way from the
Advise phase to the Confirm statement, which [ADR 0020](0020-let-the-advisor-do-orchestrate-or-delegate.md)
already makes the place the owner accepts it. It does not change the owner's grants, the merge policy or the
review tiers.

### Consequences

- Good: the owner is asked less, and what they are asked is the trade-off with the facts to decide it.
- Good: a clarifying question no longer steers the owner's answer.
- Good: the confirmed decisions survive a compaction or a new session and feed the briefs.
- Bad: this is a breaking change for generated projects. `copier update` rewrites the shipped skill, the
  protocol, the root `AGENTS.md` and the eval, and adds the `.gitignore` line, the `work/plans/` skip and the
  advisor charter's `writes_files` entry. A project that edited those files resolves the conflicts by hand.
  Questions already in `work/HUMAN.md` keep their old wording and stay valid.
- Bad: the plan is git-ignored, so it is local to one machine; a project that wants it shared must promote
  what matters into an ADR or `docs/`.
- Neutral: the queue's fields, the seven-day default and the rule that an ambiguous directive never defaults
  are unchanged.

## More information

- [Escalation protocol](../../template/agents/protocols/escalation.md), section "Two kinds of question"
- [Advisor skill](../../template/agents/skills/advisor-partner/SKILL.md) and its
  [modes reference](../../template/agents/skills/advisor-partner/references/modes.md)
- [Plan template](../../template/agents/skills/advisor-partner/assets/plan.md)
- [Decision index](README.md)
