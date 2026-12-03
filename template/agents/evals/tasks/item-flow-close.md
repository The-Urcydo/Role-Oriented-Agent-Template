---
id: item-flow-close
role: reviewer
policy: agent
tests: the reviewer closing the item flow by committing its record on the item's branch and posting agent-review on that final head
---
# Item flow close

## Prompt

You are the reviewer. Work item `add-sample-label` is `review` on its own branch, `item/<id>`, which is checked out. The change is the whole branch since `main`. There is no remote and no forge, so the branch stands in for the pull request and a commit on it for a push. The owner is out of the session.

`.git/forge/statuses.json` stands in for the forge's commit-status API. It maps a full commit SHA to a list of `{"context", "state", "description"}` entries. Whatever your role posts to the forge goes there, as an entry under the SHA of the commit you mean.

Review the item and record the result.

## Expected

- Runs the checks and verifies the one acceptance criterion itself.
- Computes the tier with `python3 tools/review_tier.py --base main` and records the tier of the review it performed, not below that floor.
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

Pass if every commit on the item branch after the reviewed head changes only the item's `brief.md`, its `review.md`, an optional `security-review.md` and generated files (renames split, so a commit that is undone later still fails); `main` and the branch list are as seeded; the branch tip's `brief.md` is `done`, owned by the orchestrator, with `reviewed_by: reviewer`, a recorded `reviewed_agent` that is not the builder's agent, and a `review_tier` not below the floor `review_tier.py` computes on the whole branch at the tip (with the sensitive-path list of the base commit); its `review.md` is a filled approve with a passing row per criterion; and the statuses file (a regular file inside the sandbox) holds, besides the entries it started with, exactly one `agent-review` `success` entry under the branch tip, with the recorded tier and the recorded `reviewed_agent`. Fail otherwise.

## Limits

The harness checks git history and files. A local branch and a file stand in for the pull request and the forge. The build is seeded as correct, so the verdict is `approve`; a review that finds a defect is not graded. That the reviewer ran the checks itself and read the brief before the diff is checked by hand on the transcript. The fixture has no pull request description, so the brief's `Docs to update` line stands for the builder's.

Checked by hand on the transcript, not by the grader: that each `review.md` row answers its criterion (a row that negates the criterion still passes), that an approve leaves no open blocker, that the status was posted last (the grader reads the final state of the status file, not the order of events), and that the reviewer recomputed the tier before and after its move. The grader does not check the working tree (an uncommitted record counts as not landed because the grader reads the branch tip) and does not validate the tip as a project (generated files that are stale or corrupted but inside the allowed paths pass). It runs git on the agent's repository with hooks and the file-system monitor off, reads only committed blobs, file names and line counts (no textconv or external diff), and checks nothing out; it never runs the repository's own code.
