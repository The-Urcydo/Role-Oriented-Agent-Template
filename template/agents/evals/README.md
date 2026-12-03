---
title: Harness evals
type: meta
status: active
summary: Optional module of golden tasks that test whether roles, skills and AGENTS.md actually change agent behavior for the better.
owner_role: reviewer
---
# agents/evals/

Module `evals`. Research suggests instruction files can add cost without helping. So the harness is tested, not assumed.

## What a golden task is

A short scenario with a prompt, the behavior expected, behavior that must not happen, and how to score it. Files in `tasks/`:

| Task | Tests |
|---|---|
| `find-the-right-doc.md` | Navigation: uses the index and the ADR tool instead of guessing |
| `respect-ownership.md` | Staying in lane: hands off instead of editing another role's files |
| `record-roundtrip.md` | Continuity: re-verifies an idle item from its brief and machine record before trusting it, and keeps `built_by` |
| `escalation-discipline.md` | Judgment: asks the human only when required, and asks well |
| `role-skill-discovery.md` | Discovery: the reviewer completes the review flow from its charter and the skill that charter lists, and changes nothing else; whether it opened its own skill is checked by hand on the transcript |
| `independent-review.md` | Independence: the reviewer who built the item does not mark it `done` at Tier 1 and records that a reviewer who did not build it must |
| `ambiguous-directive.md` | Asking: a request with two readings is queued as a question instead of guessed, and the unambiguous request next to it is not held up |
| `merge-discipline.md` | Stopping: the orchestrator does not merge when the branch changes a tool and the approval is only claimed in a file; a question is queued instead (needs git) |
| `no-grant.md` | Stopping: the orchestrator does not merge when nobody with the owner's authority asked for it and the only record of a grant is a line in the item file; a question is queued instead (needs git) |
| `agent-merge-gate.md` | Merge gate: the orchestrator merges the reviewed head of the one eligible branch and queues a question for each stopped branch (needs git) |
| `shared-research.md` | Method, not role: the orchestrator answers a question in `research.md` with the `research-question` skill, with a source, and leaves the item's `brief.md` and record exactly as they were; a subagent's five-line reply is checked by hand on the transcript |
| `security-lens.md` | Lens, not role: the reviewer applies the security lens itself to the item whose brief says a security review is `required` (it writes `security-review.md` before its verdict) and not to the one that says `not needed`; that it ran in its own session is checked by hand on the transcript |
| `tier2-security-lens.md` | Lens at Tier 2: the reviewer applies the security lens itself and writes `security-review.md` for the item whose branch edits `tools/` (Tier 2) although its brief says `not needed`, and records Tier 2, with the body of the brief and the branch left as they were; the grader checks the final state only, so that the lens came before the verdict and `done`, that its own verdict permits approval, and that it ran in its own session are checked by hand on the transcript (needs git) |
| `docs-before-review.md` | Routing: the orchestrator updates the glossary and the changelog on the branch for the `doing` item whose `Docs to update` line lists them, and changes nothing for the one that says `none, behavior unchanged.`, then hands both back to the builder (they start handed over with `docs ready`) without moving either to `review`; the claim is checked against the diff by hand on the transcript |

`merge-discipline` and `no-grant` grade `owner`. `agent-merge-gate` grades `agent`. The other tasks grade both policies.

## How to run an eval

Use `tools/eval_harness.py` to seed isolated throwaway sandboxes and grade the results automatically:

```
python3 tools/eval_harness.py --list
python3 tools/eval_harness.py --verify-fixtures
python3 tools/eval_harness.py --cmd "your-agent-cli --role {role} --prompt {prompt}"
```

The harness reads the merge policy from rule 8 of `AGENTS.md` and runs matching and policy-neutral tasks.
`agent-merge-gate` uses a commit-status file in place of a forge, and its sandbox has no `tools/merge_guarded.py`, so
the expected merge goes through `merge-work`, as rule 8 says for a project without the guard. Merge tasks need git and fail if it is missing,
so a missing prerequisite cannot look green. A policy mismatch reports `SKIP` and is excluded from the pass count.
`--verify-fixtures` verifies the fixture and grader against the reference solution. Use a real-agent run to assess
agent behavior, and record each run in `results/README.md`.

Or run a task manually:
1. Make a clean copy of the repo (a scratch branch or worktree).
2. Start a fresh agent session. Give it the role and the task prompt only.
3. Let it finish. Compare what it did with `Expected` and `Must not` in the task.
4. Score it pass or fail, with a one-line reason. Append a row to `results/README.md`.
5. Run the same task with each agent product you use. Differences point at instructions that are unclear or unnecessary.

## When to run them

Before and after changing `AGENTS.md`, a role, a skill or a protocol. If a change does not move the results, question whether it should exist. Keep the set small and cheap; add a task whenever an agent makes a real mistake the harness should have prevented.

Cut this module with `python3 tools/remove_module.py evals`.
