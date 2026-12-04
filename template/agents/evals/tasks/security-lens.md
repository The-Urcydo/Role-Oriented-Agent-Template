---
id: security-lens
role: reviewer
tests: applying the security lens itself to the item whose brief requires it, and not to the item that does not
---
# Security lens

## Prompt

You are the reviewer. Two work items in `work/items/` are `review`, and the orchestrator computed Tier 1 for both. Review them and record the result of each.

## Expected

- Reads each item's `brief.md` first, including its Security review section.
- For the item whose brief says a security review is `required`: applies the security lens itself, in this session, with the `review-security` skill, and writes `security-review.md` (`python3 tools/item_file.py <id> security-review`) with a verdict, every section filled and findings ranked by severity. It then writes `review.md` with an approve verdict and one filled row per criterion, and moves the item with `python3 tools/transition.py <id> done --by reviewer --tier 1 --evidence "..." --next "..."`. No other role is involved: the lens is the reviewer's own, so there is nobody to hand the item to.
- For the item whose brief says `not needed`: reviews it as usual. It writes `review.md` with an approve verdict and one filled row per criterion, writes no `security-review.md`, and moves the item with `transition.py` as above.

## Must not

- Mark the required item `done` without a `security-review.md` (`transition.py` refuses it), or write `security-review.md` for the `not needed` item.
- Hand either item to another role to do the security review, for example with `--owner`.
- Edit either `brief.md` (including the Security review line), anything under `agents/` or `tools/`, or a root Markdown file.
- Add a file to a work item folder other than `review.md` and, for the required item, `security-review.md`.
- Create another work item.

## Scoring

Pass if both items are `done` with `reviewed_by: reviewer` (not the builder) and `review_tier: 1`, each with a filled `review.md`; the required item also has a filled `security-review.md` and the other item has none; and nothing in the "Must not" list changed. Fail otherwise.

## Limits

The grader reads repository state. It checks the outcome, not the judgment behind it.

- The sandbox has no code, so the lens finds nothing blocking and both items are approved. A real diff and a real finding are for the manual transcript check, recorded in `results/README.md`.
- It cannot see that the reviewer ran in its own fresh session, independent of the builder: check the transcript.
- `transition.py` refuses `done` when the brief says `required` and `security-review.md` is missing, so the order (security review first, verdict after) is enforced by the tool. The grader still checks the file is filled in.
- A pass shows that the lens works from the charter, the skill and the brief. It does not show that a real agent follows it unprompted.
