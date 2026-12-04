---
title: Protect the repository
type: how-to
status: active
summary: Apply the shipped branch and tag rulesets on GitHub and turn on the security settings that no file in the repo can set.
related_code: [.github/rulesets/protect-default-branch.json, .github/rulesets/protect-release-tags.json, tools/merge_guarded.py]
---
# Protect the repository

Goal: the default branch cannot be deleted, rewritten or merged without a pull request and green required statuses (`check`, and `agent-review` under the `agent` merge policy), release tags stay put, and the security features GitHub keeps outside the repo are on.

Before you start: the repo is on GitHub, you are an admin of it, and you kept the `github` module (it ships the files below). `check.yml` has run at least once, so GitHub knows the status `check`. Rulesets are available on public repositories with GitHub Free; a private repository needs GitHub Pro, Team or Enterprise Cloud.

## Apply the shipped rulesets

`.github/rulesets/` holds two rulesets in the format GitHub imports. Nothing applies them for you.

1. Open the repository **Settings**, then under "Code, planning, and automation" click **Rulesets** and **Rulesets** again.
2. Open the **New ruleset** dropdown, choose **Import a ruleset**, pick `.github/rulesets/protect-default-branch.json`, review it and click **Create**.
3. Repeat with `.github/rulesets/protect-release-tags.json`.
4. From a command line instead: `gh api repos/{owner}/{repo}/rulesets --input .github/rulesets/protect-default-branch.json`, then the same for the tag file. `gh` fills in `{owner}` and `{repo}` when you run it inside the repository.

| Ruleset | Does |
|---|---|
| `protect-default-branch.json` | The default branch cannot be deleted or force-pushed; changes arrive by pull request, merged with a merge commit; a push to the pull request dismisses stale approvals; the status `check` must pass, and so must `agent-review` when the merge policy is `agent`. **0 approvals required** |
| `protect-release-tags.json` | Tags matching `v*` cannot be moved or deleted. Creating one is still allowed |

Neither ruleset names a bypass actor, so while a ruleset is active even an administrator goes through it. An administrator can still edit or disable the ruleset; that is the escape hatch below. To cut a release tag you do not need a bypass. To fix a wrong tag, set the ruleset to **Disabled**, fix the tag, set it back to **Active**.

The default-branch ruleset allows merge commits only. Keep **Allow merge commits** enabled under **Settings → General → Pull Requests**. If the project squashes or rebases, change `allowed_merge_methods` in the JSON before importing, or edit the ruleset after.

Why 0 approvals: a repository with one human cannot approve its own pull request, so a required approval would block every merge. The required statuses are the gate, plus whatever review your process asks for (see `AGENTS.md`).

### The merge policy and the ruleset

The shipped `protect-default-branch.json` was rendered for the merge policy you chose: the `merge_policy` answer in `.copier-answers.yml`, named in rule 8 of `AGENTS.md` and explained in `docs/dev/explanation/merge-policy.md`.

- `owner` (the default): the ruleset requires `check`. The owner's grant lives outside GitHub, in the session or in a record the owner wrote (`agents/skills/merge-work/SKILL.md`). After the grant the orchestrator may run `tools/merge_guarded.py` too, with `--owner-granted`; it checks the same conditions, never the grant.
- `agent` (opt-in): the ruleset requires the statuses `check` and `agent-review`. A reviewer posts `agent-review` on the exact head after its review (`agents/skills/orchestrate-work/references/review-tiers.md`), so a pull request cannot merge without one, a Dependabot pull request included. A push after the review leaves the status on the old commit, so GitHub blocks the merge until a new one is posted. GitHub cannot prove who posted the status: any token that can write commit statuses can post it, for its own change too. The ruleset makes the gate visible; it does not make the reviewer independent. Next to the ruleset, the module ships `tools/merge_guarded.py`, the orchestrator's merge command: it refuses unless the head, the files, the checks and the `agent-review` tier match what was reviewed, then merges with a merge commit pinned to the head. The orchestrator runs it only through the merge-guard recipe in `agents/skills/merge-work/references/github.md`, taken from the default branch: `python3 -I -B` from a fresh checkout of the default branch's head, never from the item branch, keeping the guard's exit code. A source consistency check compares the guard's files with that head; it runs after Python imported them, so the isolation comes from the fresh checkout and `-I`. The ruleset binds everyone, the guard only the agent that runs it. This trades away a human reading each change, and a pull request is text an agent reads (the risks are in the merge policy page). Keep forks out of agent merges, and opt in only when you accept those risks.

To change the policy, update the project with `python3 -m copier update --trust --data merge_policy=owner` or
`--data merge_policy=agent`, then import the new ruleset again: replace the live one, because the live ruleset does
not change by itself.

### A stricter variant

For a team (at least two accounts that can approve), edit the imported ruleset, or the JSON before importing, in the `pull_request` rule:

- `required_approving_review_count`: `1`
- `require_code_owner_review`: `true` (needs real owners in `.github/CODEOWNERS`)
- `require_last_push_approval`: `true` (the approval must come after the last push, so nobody approves and then adds code)
- `required_review_thread_resolution`: `true`

Keep `dismiss_stale_reviews_on_push` on. The shipped JSON sets `require_extra_approval_for_unattributed_changes` to `false`; GitHub's default is `true`, which would make an agent-authored pull request need one more approval when `required_approving_review_count` is non-zero. Set it to `true` if you want that.

If you add more required checks, use the name GitHub reports for the job: the `name:` value if set, otherwise the job id.

`check.yml` runs on a push only to `main`, and `tools/merge_guarded.py` waits for `check` on the merge commit. If the default branch has another name, the guard refuses before it merges: change the workflow's `push` branches and `CI_PUSH_BRANCH` in `tools/merge_guarded.py` together first. The guard cannot see a push workflow that is disabled or edited to skip `check`: that shows up only after the merge, as exit 3.

## Settings no file can set

Do each once per repository (or once per organization, where GitHub offers that). Availability depends on repository visibility and plan: if a setting is missing, your plan or visibility does not include it. The path is how GitHub's documentation names it; GitHub moves these pages around, so if a label is missing, search the settings page for the feature name.

| Setting | Where | Notes |
|---|---|---|
| Secret scanning and push protection | **Settings → Security and quality → Advanced Security**: enable **Secret Protection** if it is not already on (a private repository needs a plan that includes it), then enable **Push protection** | Verified. Public repositories are scanned automatically. Push protection is not enabled by default, even for public repositories. Private repositories need a plan that includes GitHub Secret Protection; if the setting is not shown, the plan or repository type is not eligible |
| Private vulnerability reporting | **Settings → Security and quality → Advanced Security → Private vulnerability reporting → Enable** | Verified. Public repositories only |
| Dependabot alerts and security updates | **Settings → Security and quality → Advanced Security**: enable **Dependabot alerts**, then **Dependabot security updates** | Verified. Neither is enabled by default, even for public repositories; alerts need the dependency graph |
| Code scanning | **Settings → Security and quality → Advanced Security → Code Security → CodeQL analysis → Set up → Default → Enable CodeQL** | Verified. Public repositories, or private repositories covered by GitHub Code Security; if the setting is not shown, the repository type or plan is not eligible |
| Workflow permissions read-only | **Settings → Actions → General → Workflow permissions**: choose **Read repository contents and packages permissions**, then **Save** | Verified for the repository page. New personal repositories already default to read-only; organization repositories inherit the organization setting. Every workflow here also sets `permissions:` itself |
| Automatically delete head branches | **Settings → General → Pull Requests → Automatically delete head branches** | Needed by `tools/merge_guarded.py`: it checks that the merged branch is gone. When the setting is visible and off, the guard refuses before it merges; when it is hidden from the guard's token and off, the guard merges and then exits 3 |
| Release immutability | **Settings**, scroll to the **Releases** section, select **Enable release immutability** | Verified. Applies only to releases published after you enable it |

Turn release immutability on once the project publishes releases: a release's tag and assets can then never be changed, which is the same promise `protect-release-tags.json` makes for the tag alone.

## Known limits

What this setup does not protect. Read it before you rely on it.

- The ruleset (required `check`, and `agent-review` under `agent`) is the enforced gate, and it is the owner's to set up: nothing in the repository applies it. Without it no merge route below is enforced.
- Without the guard (no `github` module, or a default branch that lacks `tools/merge_guarded.py`) the orchestrator follows the manual gate in `merge-work`. That depends on it following the published blocks and is weaker than the guard. Keep the `github` module so the guard ships.
- The guard computes its tier floor from GitHub's file records, which can be lower than the local `tools/review_tier.py` floor (a binary file has no line count there). The review procedure still requires the local floor.
- The guard does not detect a change of which branch is the default during its own run.
- `agent-review` is only as strong as the reviewer's independence: GitHub cannot prove who posted it.

## If something goes wrong

- The import fails: read the importer's message. GitHub rejects a file it cannot parse or validate. Compare with a ruleset exported from a working repository.
- The `check` status is not offered or never turns green: the ruleset waits for the status `check`. Run the workflow once on a pull request, and keep the job name that GitHub reports as `check` in `.github/workflows/check.yml`; if you rename the job, update the ruleset context and `REQUIRED_CHECK` in `tools/merge_guarded.py` too.
- A pull request waits for `agent-review` (merge policy `agent`): the reviewer has not posted it on the current head. It is a commit status, not an approval: a reviewer posts it with `gh api repos/{owner}/{repo}/statuses/<head sha> -f state=success -f context=agent-review -f description='tier=<n> reviewer=<vendor>/<model> verdict=pass'`. The orchestrator never posts it for the reviewer.
- You are locked out of merging: change the ruleset's enforcement to **Disabled** while you fix it. Do not leave it disabled.
- These files follow the shape of a live ruleset. Import them on a scratch repository first; tell the template if the import fails.
