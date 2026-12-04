"""Keep the builder's self-review before its hand-over in step with review-work; no agent runs."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_the_builder_charter_self_reviews_before_the_docs_hand_over():
    charter = read("template/agents/roles/builder/ROLE.md")
    step_4 = next(line for line in charter.splitlines() if line.startswith("4. "))
    assert "review it yourself before step 5" in step_4
    assert "`review-work` steps 1 and 3–6 on your own diff" in step_4
    assert "no `review.md`, no verdict" in step_4
    assert "repeat until a pass finds nothing" in step_4


def test_review_work_lets_the_builder_borrow_its_checklist_without_being_the_review():
    skill = read("template/agents/skills/review-work/SKILL.md")
    assert "You must not be the role that built the item." in skill
    assert "A builder runs steps 1 and 3–6 on its own diff as its self-review" in skill
    assert "that is not this review" in skill
    assert "defer checking the `Docs to update:` claim, their completion and criteria that depend on them" in skill
    assert "to its pass after the docs return" in skill
    for step in ("1. Read the brief first", "3. Run the checks yourself", "4. For each acceptance criterion",
                 "5. Check the rules", "6. Look for what the criteria do not cover"):
        assert step in skill, f"the steps the builder borrows moved: {step}"


def test_the_builder_brief_asks_for_the_self_review_and_its_result():
    brief = read("template/agents/skills/orchestrate-work/assets/builder-brief.md")
    block = brief.split("## Before your final report\n", 1)[1].split("\n## ", 1)[0]
    assert block.startswith("Review your own work first, as the reviewer will")
    for phrase in ("show each success criterion met on your committed head",
                   "list any file you changed that this brief did not name",
                   "new tests that pass on the base commit",
                   "repeat until a pass finds nothing",
                   "Write no review record; at Tier 1 and 2 the independent review starts after your report"):
        assert phrase in block
    report = brief.split("## Final report", 1)[1]
    assert "What your self-review found and fixed, and what it left and why." in report
