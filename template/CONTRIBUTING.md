# Contributing

One workflow for humans and agents.

## The loop

1. **Intake.** A request lands in `work/inbox/` or is stated directly. The orchestrator turns it into a work item:
   `python3 tools/new_item.py <slug>`.
2. **Plan.** The orchestrator writes `brief.md` (goal, acceptance criteria; its front matter is the item's record) and, if needed, `plan.md` and `tasks.md`.
3. **Build.** The builder implements on a branch named `item/<item-id>`, in small commits, and writes its `Docs to update:` line in the pull request description. If the line lists docs, the orchestrator (or the builder at its request) updates the docs and `CHANGELOG.md` on that branch before review. `Docs to update: none, behavior unchanged.` needs no change.
4. **Review.** A different role runs `python3 tools/check.py`, verifies each acceptance criterion, checks the `Docs to update:` line and the docs against the diff, and writes `review.md`, then marks the item `done` with the review tier. At Tier 0 the builder's own check is the review.
5. **Close.** Code and docs merge together as the merge policy allows, and the orchestrator archives the item.

Every status change goes through `python3 tools/transition.py`, which enforces the rules in
`agents/protocols/lifecycle.md`. Small tasks (under about an hour) use a single-file item: `new_item.py --light`.

## Git

- Branch per work item: `item/<item-id>`, created when building starts. Parallel agents each use their own `git worktree`
  (see `agents/protocols/parallel-work.md`).
- Commit messages: imperative mood, one logical change, mention the item id.
- Never commit secrets. `.env` files are ignored; keep real values out of the repo.
- Merge only after the item is `done`; with no item, after an independent review at the computed tier.
- With the `github` module, `.github/workflows/check.yml` runs two jobs: `check` (the health check and the tooling tests) and `workflow-lint` (actionlint and zizmor on the workflows). A newer push to a pull request cancels its older run. Dependabot waits 7 days before it proposes a new release. Bump the two pinned linters by hand.

## Before you hand off

```
python3 tools/sync_indexes.py && python3 tools/sync_agents.py
python3 tools/check.py
```

The tools in `tools/` are template-owned: their tests live in the template repository, not in this project.
Put tests for your project's own tools under this project's `tests/`.

Optional: `just hooks` (or `git config core.hooksPath .githooks`) runs the health check before every commit, in every worktree of the clone. It is never on by default, and `git commit --no-verify` skips it once; with the `github` module, CI is the gate.

## Changing the harness itself

Edits anywhere under `agents/` — roles, skills, protocols, adapters — and to `AGENTS.md` change how every agent behaves.
They are Tier 2 by default and merge as the project's merge policy says. The human owns `AGENTS.md`: agents change it only when asked, or propose the change with `question.py ask`. If the `evals` module is installed, also run its golden tasks before and after.
