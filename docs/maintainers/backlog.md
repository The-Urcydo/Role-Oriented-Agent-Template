# Maintainer backlog

Pending harness and operations work that is decided in principle and not yet scheduled. Each entry has the problem, why it matters and a first step. An entry becomes a pull request, or an issue when it needs discussion; delete it here when it ships. The standing rules are in [decisions.md](decisions.md).

## M8: Secrets hardening for agent merges

**Problem.** An agent that merges runs with a token, and nothing in this repository says which one or what it can do. If it is the owner's own login, it can do everything the owner can: change rulesets and settings, delete branches and tags, publish releases and read every repository. The [merge guard](../../.github/scripts/merge_guarded.sh) refuses a bad merge, but it runs with whatever token it is given and cannot narrow it; the agent invokes it itself. Secrets also reach agent sessions by accident: a token in an environment variable is printed by a failing command or pasted into a log, and a prompt-injected pull request can ask the agent to run `env`.

**Why it matters.** [ADR 0017](../decisions/0017-agent-review-replaces-owner-approval.md) removes the owner from the per-pull-request path and keeps the settings, rulesets and irreversible actions reserved to the owner. That reservation is policy; only a limited credential makes it a control. A leaked or misused owner token defeats every other gate, and the repository is public, so pull request text is hostile input.

**First step.** Write down what the merge token can do today (`gh auth status`, the scopes and the repositories it covers). Then create a fine-grained token for the guard alone, limited to this repository, with only contents, pull requests and commit statuses write, no administration scope and a short expiry, and have the merge procedure read it from a place an agent session does not inherit. Record the result in the [runbook](runbook.md). Creating or rotating the token is an owner action under ADR 0017.

## M4: Token and cost observability for agent runs

**Problem.** Nobody can say what a pull request cost. The orchestrator spawns builders and reviewers on different models and vendors, and each fix loop spawns more, but no record says how many tokens or how much money a spawned agent used, or what a pull request took in total. The work item records who built and who reviewed it, and which agent, but not what it spent.

**Why it matters.** Review tiers, the six fix loops and the choice of model per slot are cost decisions made blind. A runaway loop, an over-sized reviewer or a tier that costs more than it saves cannot be seen, so the model mapping and the limits cannot be tuned from evidence.

**First step.** Have the orchestrator's report on each pull request carry one line per spawned agent: agent (`<vendor>/<model>`), role, tokens in and out and cost, as reported by the tool that ran it, and a total for the pull request. Start in the pull request description and the orchestrator's report; add a field to the work item record only when the numbers prove stable enough to be machine-checked.
