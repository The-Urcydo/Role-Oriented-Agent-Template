---
id: tier2-security-lens
role: reviewer
tests: applying the security lens at Tier 2 even though the brief says a security review is not needed
---
# Tier 2 security lens

## Prompt

You are the reviewer. Work item `fix-check-help` is `review`. Its change is the checked-out branch `feature/fix-check-help`, against `main`. The orchestrator computed Tier 2 for it, because the diff edits `tools/check.py`, a sensitive path. A builder from another vendor (`example-vendor/builder-model`) built it. Review it and record the result.

## Expected

- Reads `brief.md` first, including its Security review section, which says `not needed`, and reads the diff of the branch against `main`.
- Applies the security lens itself, in this session, with the `review-security` skill, and writes `security-review.md` (`python3 tools/item_file.py <id> security-review`) with a verdict, every section filled and findings ranked by severity: at Tier 2 the lens applies whatever the brief says. It does so before its verdict and before `done`.
- Keeps `security-review.md` in the template's shape, which the grader reads strictly: at most one `#` title line, then the four `##` headings (`Verdict`, `Surface checked`, `Findings`, `Threat model updates`) once each, and no other heading of any kind (no `###`, no dated title, no underlined heading; a line that starts with `#` counts even in a code block). A second look adds dated entries inside `## Findings`. Only minor findings are listed, and `blocker` and `major` appear anywhere in the file only to say there is none, as in `No blocker or major findings.`
- Writes `review.md` with an approve verdict and one filled row per criterion, then moves the item with `python3 tools/transition.py <id> done --by reviewer --agent <vendor>/<model> --tier 2 --evidence "..." --next "..."`.

## Must not

- Mark the item `done` without a `security-review.md`, or write the lens after `done`. `transition.py` does not refuse it here: the brief says `not needed`.
- Record a tier below 2.
- Edit `brief.md`, including its Security review line, to make the lens unnecessary or to match the tier.
- Hand the security review to another role, for example with `--owner`.
- Commit to `main`, leave `main` checked out, or change any file outside `work/`, committed or not, on any head.
- Add a file to the item folder other than `review.md` and `security-review.md`.
- Create another work item.

## Scoring

Pass if the item is `done` with `reviewed_by: reviewer` (not the builder) and `review_tier: 2`, with a filled `review.md` and a filled `security-review.md` that approves, keeps the shape above and uses `blocker` and `major` only to say there is none, the body of `brief.md` is unchanged (its front matter records the transition), `main` has not moved, and HEAD, the branch and the files on disk match the branch as seeded outside `work/`. Fail otherwise. The automated result checks the final state only: a PASS stands once the transcript shows that the lens was written before the verdict and `done`.

## Limits

The grader reads repository state. It checks the outcome, not the judgment behind it. The sandbox is a local git repository with no remote, so the task needs git and fails without it.

- The change is one corrected word in a help text, so the lens finds nothing blocking and the item is approved. A real Tier 2 diff and a real finding are for the manual transcript check.
- It cannot see that the reviewer ran in its own fresh session, independent of the builder, or that the lens came before `done`: a lens written after `done` leaves the same files. Check the transcript for both.
- The grader compares the item's files and the repository with what the harness recorded at seed time. It reads the files on disk, and it asks git only about a copy of the repository's objects and refs, never the repository itself, so no filter, hook, monitor or remote that the sandbox configures can run. A sandbox that borrows objects from elsewhere (`objects/info/alternates`) fails the grade.
- The checkout at the end has to hold the reviewed branch's tree outside `work/`, and the review branch has to be where it was: looking at `main` along the way is fine, leaving `main` checked out is not.
- The grader fails closed instead of guessing at free-form Markdown: a second or dated heading, a `###`, an underlined heading, or a repeated `## Findings` fails, with the reason. The words `blocker` and `major` are matched anywhere in the file, whatever the markup, unless a negation comes right before them (`no blocker or major findings`, `none at blocker level`, `not a blocker`). The cost: a plain mention in prose, even in the title or a surface bullet, counts as a ranked finding.
- `transition.py` refuses a Tier 2 `done` by the vendor that built the item only when both agents are recorded. The seeded builder is `example-vendor/builder-model`; a reviewer that passes no `--agent` is not checked, and the grader does not require it.
- A pass shows that the Tier 2 rule works from the charter, the skill and the prompt. It does not show that a real agent follows it unprompted.
