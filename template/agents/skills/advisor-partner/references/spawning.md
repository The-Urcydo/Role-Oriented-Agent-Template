# Spawning, briefs and delegation

This covers Implement mode and the contents of a Brief.

## The three ways

In Implement mode, choose one way to run the confirmed work. Judge it by the work's size and by the context you already hold. Work in small batches, and tell every agent to do the same.

1. **Do it yourself.** You, the advisor, do the work; it is never a task handed to the owner. Small work: at most one pull request that the review-tier tool computes as Tier 0 or Tier 1, whatever its line count (a short change under a sensitive path is Tier 2: move up to way 2), with no open design decision. Also an operation the owner asked for, such as a merge, a tag or a release.
   - You wear the builder role and, for a merge, the role the merge policy names. Say so in the pull request description, as the root `AGENTS.md` asks of a session that wears several roles. Merge as the project's merge policy says (the `merge-work` skill).
   - If the project tracks work items, create and brief the item yourself with `new-work-item`, so the reviewer has one to move to `done`: a light one (`python3 tools/new_item.py <slug> --light`) unless it needs a security review. Then follow the builder charter from step 2: its step 1 stop is for a builder handed work with no item.
   - A tag, a release or any other irreversible action still needs the owner's explicit request.
   - Do not spawn a builder for this work.
2. **Orchestrate it yourself.** Medium work: one or two pull requests, or work that gains from the context you already hold. Follow the `orchestrate-work` skill yourself. You spawn builders and reviewers and you do not build.
3. **Delegate to an orchestrator.** Large work: several pull requests, long-running work, or your own context is already heavy. Give it the full brief and trust it: after spawning it, do not interfere until it reports.

Spawn the fewest agents the work needs, each with a clear role and a stop condition. Say which way you chose, and why, in the Confirm statement. The owner accepts it with the statement. Midway you may only move up (1 to 2 to 3), with a one-line notice to the owner. Never move down without the owner.

### Review does not change

- The tier comes from the diff. Use the project's review-tier tool when it has one, else the tier rules in the `orchestrate-work` skill. Raise a tier if in doubt; never lower it.
- Whoever builds never reviews their own work above Tier 0, and you are no exception. At Tier 0 your own check is the review. Tier 1 needs an independent reviewer in a fresh context. Tier 2 needs a reviewer from a different vendor than the builder, plus the security lens.
- Under way 1 above Tier 0, spawn the reviewer: you built the change. The reviewer, not you, posts the `agent-review` status.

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
- For an orchestrator (way 3) also: the roles it may delegate to and what each produces. Point it at the `orchestrate-work` skill; if its tool cannot load owner-invoked skills by name, give the path of that skill's file.

## Escalation

A spawned agent never asks the human. When it meets ambiguity, a contradiction or a high-risk decision, it stops and reports to its parent. The question travels up to the advisor the owner invoked, who asks the owner. In way 2 you are the orchestrator, so you are that advisor and the questions reach you. In a Brief the owner starts the receiving agent, so its parent is the owner.

## Report-back format

1. What was done.
2. Evidence against the success criteria.
3. Deviations from the brief.
4. Open questions.
5. Risks.

## Delegated mode

A sub-advisor is spawned by a parent advisor and receives an already-confirmed brief. It skips Clarify and Confirm. When spawning one, give it the path of this skill's file if its tool cannot load owner-invoked skills by name. It sends any question up to its parent, not the human, and reports to its parent in the format above. It runs the rest of its mode: Advise only for decisions the brief leaves open, then Run, then Verify and report. It chooses one of the three ways for its batch by the same criteria, and sends the one-line notice of a move up to its parent. Only the advisor the human invoked talks to the human.

A head advisor may split work into batches and route each batch to an orchestrator directly. It spawns a sub-advisor only when a batch needs its own design decisions.
