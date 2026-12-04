---
title: Define who asks the owner
type: decision
status: accepted
summary: Asking the owner is chat, done by the advisor or by any session the human started; an agent that another agent spawned reports to its parent instead, and may also queue the question; work/HUMAN.md is the record, not the channel. It amends the advisor-only rule of ADR 0018 in part.
date: 2026-12-04
decision_makers: human
supersedes: ["0018"]
replaces: []
---
# 0023: Define who asks the owner

## Context and problem statement

[ADR 0018](0018-fold-the-harness-into-four-roles.md) calls the advisor "the only role that talks to the owner".
The shipped harness then holds three rules at once. Root rules, `agents/protocols/escalation.md`, the orchestrator
charter, `merge-work`, the reviewer charter and `review-security` tell every role to ask the human, in chat or
through the queue. `orchestrate-work`, its briefs and the advisor's spawning reference say a spawned agent never
asks and reports to its parent. The generated root `AGENTS.md` sends a plain request from the human to an
orchestrator, which the charter then tells to ask the human. Each `escalate_when` list names a condition and no
target.

An orchestrator spawned by the advisor that queues a question leaves the live advisor unaware of it, and the
orchestrator's own seven-day default can fire first. One that stops and reports halts the run on a reversible
question.

Who asks the owner, and where?

## Decision drivers

- The owner's words outrank an agent's inference, and an ambiguous directive is always asked, never guessed.
- A question must reach someone who can put it to the human now, not sit in a file nobody reads.
- A human who starts an orchestrator or a reviewer directly is in that session and should be asked there.
- Unattended work (inbox, scheduled runs) has no one to chat with and still needs a way to ask.
- One statement, kept in one file, that the other files point to.

## Considered options

- Keep "the advisor is the only role that talks to the owner".
- Every role asks the owner wherever it runs.
- Asking is chat, done by the advisor or any session the human started; a spawned agent reports to its parent.

## Decision outcome

Chosen option: "asking is chat, done by the advisor or any session the human started", because it gives each
question one owner of the conversation and covers a human who starts a role directly.

- **Ask.** To ask is to put the question to the human in chat, in a session they are in. The advisor asks, and so
  does any session the human started, such as an orchestrator or a reviewer they invoked directly.
- **Spawned agents.** An agent that another agent spawned never asks. It stops and reports the question to its
  parent, which asks. It may also queue the question.
- **The queue.** `work/HUMAN.md` (`tools/question.py`) is the record, not the channel. With no human in the
  session (inbox, scheduled or unattended work) it is the only way to ask.
- **Where it lives.** The statement is the section "Who asks the human" of `agents/protocols/escalation.md`. The
  charters (including `escalate_when`), the skills and the root `AGENTS.md` point to it and do not restate it.

### What this record supersedes

It supersedes ADR 0018 only for the sentence that the advisor is the only role that talks to the owner, in the
roster table and in the advisor charter. The four roles, the chain of command, the ownership table and the review
rules of ADR 0018 stand. Grants are not touched: a grant is still the owner's own words in the session that
holds it, and it is never relayed (`agents/protocols/escalation.md`, "Grants and delegation"). The
accepted body of ADR 0018 is not edited; the decision index notes the amendment.

### Consequences

- Good: one answer to who asks the owner, in every file that gives a charter, a skill or a brief.
- Good: a human who starts a role directly is asked in that session.
- Bad: the advisor charter no longer says "only"; a reader of ADR 0018 alone must also read this record.
- Neutral: the seven-day default and the rule that an ambiguous directive never defaults are unchanged.

## More information

- [Escalation protocol](../../template/agents/protocols/escalation.md), section "Who asks the human"
- [Decision index](README.md)
