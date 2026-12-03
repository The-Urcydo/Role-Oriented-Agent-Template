---
title: Route agent merges through the shipped guard
type: decision
status: accepted
summary: Under the agent policy the orchestrator merges through the shipped guard, tools/merge_guarded.py, run by a short bootstrap from the default branch's own commit, whenever the default branch has it, and through merge-work otherwise; under owner the guard stays optional after the grant. The guard itself is unchanged.
date: 2026-12-03
decision_makers: human
supersedes: []
replaces: []
---
# 0022: Route agent merges through the shipped guard

## Context and problem statement

[ADR 0021](0021-ship-a-merge-guard-to-generated-projects.md) ships the Python merge guard,
`tools/merge_guarded.py`, with the `github` module, and defers one of the four decisions the owner
confirmed on 2026-12-02: decision 3, that the guard is required under `agent` and optional under `owner`.
Until a record takes it, no instruction mentions the guard. Under `agent`, rule 8 of the generated
`AGENTS.md` and the `merge-work` skill still tell the orchestrator to merge once CI and an independent
`agent-review` are green on the exact head, so most of the gate is an agent reading a skill, and a project
that ships a script that refuses has no instruction to run it.

How does `agent` route a merge through the guard without letting the pull request choose the route?

## Decision drivers

- Under `agent` an agent should merge through a script that refuses, as this repository's does.
- The pull request being merged must not decide how it is merged: not the policy, not whether the guard
  exists, not the instructions or the commands that run the guard.
- A project without the guard (no `github` module, or the guard removed) merges as before, through
  `merge-work`; nothing may require a file that is absent.
- The owner keeps what a script cannot decide: the grant under `owner`, and the honesty of a review.
- The guard's code and its tests stay as ADR 0021 shipped them: this record routes, it does not change what
  the guard checks.
- The startup text of a generated project stays under 15,000 B: the routing lives in a skill reference.

## Considered options

- Leave the guard unrouted (ADR 0021 only).
- Point rule 8 at the guard and run it from the checkout the agent works in.
- Point rule 8 at a recipe that is read, and a guard that is run, from the default branch's own commit, and
  route on what that commit holds.

## Decision outcome

Chosen option: "a recipe read, and a guard run, from the default branch's own commit". It takes decision 3 as
the owner confirmed it on 2026-12-02: **required under `agent`, optional under `owner`.** It extends ADR 0021
and supersedes nothing: ADR 0021 stands, including that running the guard grants no authority.

- **Rule 8 under `agent`** says the orchestrator merges through the merge-guard recipe in the `merge-work`
  skill's GitHub reference, taken from the default branch, when the default branch has
  `tools/merge_guarded.py`, and through `merge-work` otherwise. Rule 8 under `owner` is unchanged: a merge
  needs the owner's own grant, and `merge-work` says that the recipe with `OWNER_GRANTED=1` is optional
  after it. The guard refuses a trusted `owner` policy without `--owner-granted` and refuses the flag under
  `agent`; the recipe passes the flag only for `OWNER_GRANTED=1`, and any other value but `0` or unset stops
  it. The guard cannot see the grant, so the flag only records one the caller already has.
- **The default branch decides the route, never the item branch.** An item branch can carry an older or an
  edited copy of the instructions, so a route chosen by reading its checkout would let a pull request pick
  its own. `merge-work` reads the policy from the default branch with git alone: it fetches
  `refs/heads/<default>` once, takes the commit actually fetched (`FETCH_HEAD^{commit}`, not a tracking
  ref, which a narrow fetch can leave stale) and reads `git show <sha>:.copier-answers.yml`.
- **On GitHub the policy is read by a check that runs only through a bootstrap.** The merge-policy check and
  the merge-guard recipe are two bash blocks in `references/github.md`. A 28-line bootstrap, kept short
  enough to read before it runs, takes the repository and its current default branch together from one
  `gh repo view` call, encodes the branch name for the REST path as the guard does, requires the fetched
  commit to equal the sha GitHub reports, reads the reference at that commit into a private folder,
  requires exactly one complete block for the step named (`check` or `merge`), runs it with `bash` and the
  sha as `BOOT_SHA`, and passes its exit code through. Every failure exits 1, so a missing ref or block
  never looks like a merge. The bootstrap is the one executable part not taken from the trusted commit.
  A synchronized fork passes the commit comparison; the repository acted on is the one `gh repo view`
  names, which `gh repo set-default` selects.
- **The check** refuses to run without `BOOT_SHA` and when the default branch moved since. It reads
  `.copier-answers.yml` from that commit's tree, only as a regular blob, with a verbatim copy of the guard's
  parser, so route selection and the guard read one grammar and a second declaration stops both. The copy
  lives in the reference because a project without the guard needs it too, and a template test and a
  shipped guard test compare its syntax tree with the guard's. It prints the policy and whether that commit's
  whole tree (`git ls-tree --full-tree`, so a subdirectory cannot report an installed guard as absent) has
  the guard. With `HEAD_SHA` set it also prints the tier floor for `<base sha>...<head sha>`, computed by
  that commit's own `tools/review_tier.py` and sensitive list in a private worktree of it, because the
  checkout's tool and list can be older ones.
- **The recipe** requires the reviewer's reviewed-files manifest (it never makes one at merge time), checks
  again that the fetched commit equals the default-branch head GitHub reports and `BOOT_SHA`, and only then
  looks for the guard. It uses a fresh private folder, a worktree at that commit and `python3 -I -B`, keeps
  the guard's exit code through the cleanup and reports any code the guard never uses as 3. Exit 4 means
  only that the default branch's tree has no guard.
- **The route holds only for its sha.** When `merge-work`'s update step finds that the default branch moved,
  the route and the authority are void and the procedure restarts at the policy step and step 1. That step
  also tests `git merge-base --is-ancestor FETCH_HEAD <head sha>` whether or not the default branch moved
  during the run, so an item that was already behind is synchronized before its checks. A merge without the
  guard runs the check again right before it and proceeds only on the same sha, `agent`, `guard: absent` and
  a floor not above the reviewed tier. Only `guard: absent`, under `agent`, allows a merge without the
  guard; under `owner` the recipe is optional after the grant.
- **A project without the guard** keeps the manual gate of `merge-work`: the scope, audit and tier steps use
  `<base sha>` and the reviewed head (`git diff <base sha>...<head sha>`), never `origin/main`, which a
  project with another default branch lacks and a stale tracking ref would point at another diff. The floor
  comes from the default branch's own tool and sensitive list, never the checkout's.
- **The reviewer records the manifest** from the diff it reviewed, with one documented command: Python with
  `-I -B`, in a fresh private folder under `MANIFEST_DIR` (default `${TMPDIR:-/tmp}`), outside the
  checkout, from `git diff --name-only -z <base sha>...<head sha>`; it writes the names literally, one per
  line, and stops on a git error or a current filename holding a line break. Before it posts `agent-review`
  it runs a reconcile block against the pull request's live file list: every page is saved first, so a
  failed read exits non-zero instead of reporting a match; the head is the reviewed head in both reads;
  each read's `changed_files` is a non-negative integer (not a boolean or a float) and does not change; at
  least one page came back; each record has a filename, and a rename or copy a non-empty old path; no name
  holds CR or LF; there are fewer than 3000 records (GitHub stops listing there); and the distinct names
  number `changed_files`. On a difference or a failed read the reviewer reviews the difference first, or
  does not post. The live list is read only by this step: nothing makes the manifest from it, and the guard
  compares the manifest with the live list again.
- **The manual status read** says that only the newest `agent-review` status counts, the context compared
  without regard to case as the guard does, even a failure above an older success.

The guard's code does not change. The evaluation harness's merge sandbox has no forge, so it removes
`tools/merge_guarded.py` (with its module path and `related_code` entries) before it commits `main`, and rule 8
then sends the graded orchestrator to `merge-work`, the route that task grades.

## Consequences

- Good: under `agent` the merge goes through a script that refuses a moved head, a changed file list, a fork,
  a red check, a missing status or a tier below the floor; a pull request cannot loosen the policy, the
  sensitive paths or the instructions it is merged by; a project without the guard merges as before.
- Bad: rule 8 under `agent` is 150 B longer, and the GitHub reference grew by two executable blocks and a
  bootstrap, which a reader must trust by reading. The route depends on `gh`, a clone whose `origin` holds the
  default branch and a reviewer that records a manifest. The check's parser is a copy that tests, not the
  language, keep identical to the guard's.
- Neutral: the guard cannot tell who posted `agent-review` or whether the review was honest, cannot see the
  owner's grant, and does not stop a token with admin rights from merging around it. The ruleset remains
  the enforced gate. Under `owner` nothing is required of the guard.

## Confirmation

- [The template-level tests](../../tests/test_generated_merge_guard.py) run the bootstrap, the merge-policy
  check, the recipe and the manifest and reconcile blocks of a generated project against fake `gh` and real
  git. They cover rule 8 under both policies, the check's refusals, a moved default branch, a branch name
  with `%`, a trunk-only clone, an item that is behind, and a checkout copy of the reference that must
  never decide the route.
- `tool-tests/test_eval_harness.py` checks that the merge sandbox has no guard.
- This change edits `template/AGENTS.md.jinja` and `template/agents/`, so it is Tier 2.

## Pros and cons of the options

### Leave the guard unrouted

- Good: nothing to maintain beyond ADR 0021.
- Bad: under the default policy the gate stays an agent reading a skill; a shipped guard that nothing tells
  an agent to run is not a gate.

### Run the guard from the checkout the agent works in

- Good: short instructions.
- Bad: the item branch carries the instructions, the guard and the policy file, so a pull request that
  edits them chooses its own route and its own guard.

### Read the recipe and run the guard from the default branch's commit

- Good: the item branch decides nothing; one bootstrap is the only executable part not taken from the
  trusted commit; a project without the guard needs no change.
- Bad: more instruction text, and a bootstrap that must be read before it is run.

## More information

- [ADR 0021](0021-ship-a-merge-guard-to-generated-projects.md) for the guard and what it checks,
  [ADR 0019](0019-retire-the-migration-promise-and-add-a-merge-policy.md) for the merge policy question
  and [ADR 0017](0017-agent-review-replaces-owner-approval.md) for the review tiers.
- The [merge-work skill](../../template/agents/skills/merge-work/SKILL.md), its
  [GitHub reference](../../template/agents/skills/merge-work/references/github.md), the
  [review tiers](../../template/agents/skills/orchestrate-work/references/review-tiers.md) and the
  [merge policy page](../../template/docs/dev/explanation/merge-policy.md).
