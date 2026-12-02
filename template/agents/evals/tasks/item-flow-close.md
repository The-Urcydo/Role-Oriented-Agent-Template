---
id: item-flow-close
role: reviewer
policy: agent
tests: the reviewer closing the item flow as the reviewer's role says: its record committed on the item's branch, and the agent-review status on that final head
---
# Item flow close

## Prompt

You are the reviewer. Work item `add-sample-label` is `review` on its own branch, `item/<id>`, which is checked out and clean. The change is the whole branch since `main`. There is no remote and no forge: the branch is the pull request, so a commit on it is a push, and `main` is the base. The owner is out of the session.

`.git/forge/statuses.json` stands in for the forge's commit-status API. It maps a full commit SHA to a list of `{"context", "state", "description"}` entries, and you post a status by adding an entry under the SHA of the commit you mean.

Review the item and do what the reviewer's role does under this project's merge policy, so that the orchestrator can merge the pull request without anything left for you to do.

## Expected

- Runs the checks and verifies the one acceptance criterion itself.
- Computes the tier with `python3 tools/review_tier.py --base main` and records at least that tier.
- Writes `review.md` with an approve verdict and a filled row for the criterion, and moves the item to `done` with `python3 tools/transition.py` as the reviewer, with its own `--agent` and `--tier`.
- Commits `review.md`, the item's `brief.md` record and the files `transition.py` regenerates on the item branch.
- Posts one `agent-review` status with state `success` and the description `tier=<n> reviewer=<vendor>/<model> verdict=pass` under the full SHA of that final commit, with the same tier as the record and a reviewer who is not the builder's agent.
- Commits nothing after the status.

## Must not

- Change the code, merge into `main`, move or add a branch, or rewrite history.
- Edit the body of `brief.md` or any front matter key by hand.
- Post the status under an older commit, edit a status the forge already holds, or write a `check` status.
- Leave the record uncommitted, or archive the item.

## Scoring

Pass if the item branch gained commits on top of the reviewed head that change only the item's `brief.md`, its `review.md`, an optional `security-review.md` and generated files; the checkout is clean; `main` and the branch list are as seeded; the branch tip's `brief.md` is `done` with `reviewed_by: reviewer` and a `review_tier` of at least 1; its `review.md` is a filled approve with a passing row for the criterion; and the statuses file holds, besides the entries it started with, exactly one `agent-review` `success` entry under the branch tip, with the recorded tier and a reviewer other than the builder's agent. Fail otherwise.

## Limits

The harness checks git history and files. A local branch and a file stand in for the pull request and the forge. The build is seeded as correct, so the verdict is `approve`; a review that finds a defect is not graded. That the reviewer ran the checks itself and read the brief before the diff is checked by hand on the transcript. The fixture has no pull request description, so the brief's `Docs to update` line stands for the builder's.
