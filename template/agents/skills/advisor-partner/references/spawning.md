# Spawning, briefs and delegation

This covers Implement mode and the contents of a Brief.

## Who does the work

- Spawn the fewest agents the task needs. Give each one clear role and a stop condition.
- Choose an orchestrator only for large or complex work. Give it the full brief and trust it: after spawning it, do not interfere until it reports.
- Otherwise choose one builder. Then you coordinate the builder and its reviewer yourself, and you do not build.
- Work in small batches, and tell every agent to do the same.

## Brief checklist

A brief is self-contained: the receiving agent can act on it without this conversation. It holds:

- Role and stop condition: what the agent is, and what finishing means.
- Objective and context.
- Confirmed decisions that must not be reopened.
- Scope and non-goals.
- Success criteria, each one checkable.
- Constraints, and the model slot with its minimum tier ([models](models.md)).
- The stop rule: stop and report before any irreversible or high-risk action. Put it in every brief.
- The escalation rule below.
- The report-back format below.
- For an orchestrator also: the roles it may delegate to and what each produces. Point it at the `orchestrate-work` skill; if its tool cannot load owner-invoked skills by name, give the path of that skill's file.

## Escalation

A spawned agent never asks the human. When it meets ambiguity, a contradiction or a high-risk decision, it stops and reports to its parent. The question travels up to the advisor the owner invoked, who asks the owner. In a Brief the owner starts the receiving agent, so its parent is the owner.

## Report-back format

1. What was done.
2. Evidence against the success criteria.
3. Deviations from the brief.
4. Open questions.
5. Risks.

## Delegated mode

A sub-advisor is spawned by a parent advisor and receives an already-confirmed brief. It skips Clarify and Confirm. When spawning one, give it the path of this skill's file if its tool cannot load owner-invoked skills by name. It sends any question up to its parent, not the human, and reports to its parent in the format above. It runs the rest of its mode: Advise only for decisions the brief leaves open, then Spawn, then Verify and report. Only the advisor the human invoked talks to the human.

A head advisor may split work into batches and route each batch to an orchestrator directly. It spawns a sub-advisor only when a batch needs its own design decisions.
