"""Keep the builder's self-review before its hand-over in step with review-work; no agent runs."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def steps(text):
    """Keep step numbers meaningful while allowing wrapped paragraphs."""
    found = re.findall(r"(?ms)^(\d+)\. (.*?)(?=^\d+\. |^## |\Z)", text)
    numbers = [number for number, _ in found]
    assert len(numbers) == len(set(numbers)), f"duplicate numbered steps: {numbers}"
    return dict(found)


def rule(text, pattern):
    assert re.search(pattern, " ".join(text.split()), re.I), pattern


def test_the_builder_charter_self_reviews_before_the_docs_hand_over():
    charter = read("template/agents/roles/builder/ROLE.md")
    step_4 = steps(charter)["4"]
    rule(step_4, r"review it yourself before step 5")
    rule(step_4, r"`review-work` steps 1 and 3[–-]6 on your own diff as a checklist")
    rule(step_4, r"no `review.md`, no verdict")
    rule(step_4, r"repeat until a pass finds nothing")
    assert charter.index(step_4) < charter.index(steps(charter)["5"])


def test_review_work_lets_the_builder_borrow_its_checklist_without_being_the_review():
    skill = read("template/agents/skills/review-work/SKILL.md")
    preamble = skill.split("\n1. ", 1)[0]
    rule(preamble, r"You must not be the role that built the item")
    rule(preamble, r"A builder runs steps 1 and 3[–-]6 on its own diff as its self-review")
    rule(preamble, r"that is not this review")
    rule(preamble, r"defer checking the `Docs to update:` claim, their completion and criteria that depend on them to its pass after the docs return")
    checklist = steps(skill)
    for number, pattern in (("1", r"Read the brief first, then the pull request description, then the diff"),
                            ("3", r"Run the checks yourself"),
                            ("4", r"For each acceptance criterion, verify it and record the evidence"),
                            ("5", r"Check the rules: accepted ADRs and file ownership respected"),
                            ("6", r"Look for what the criteria do not cover") ):
        rule(checklist[number], pattern)
    with pytest.raises(AssertionError, match="duplicate numbered steps"):
        steps("1. first\n1. second\n")


def test_the_builder_brief_asks_for_the_self_review_and_its_result():
    brief = read("template/agents/skills/orchestrate-work/assets/builder-brief.md")
    block = brief.split("## Before your final report\n", 1)[1].split("\n## ", 1)[0]
    for pattern in (r"Review your own work first, as the reviewer will",
                    r"show each success criterion met on your committed head",
                    r"list any file you changed that this brief did not name",
                    r"new tests that pass on the base commit",
                    r"repeat until a pass finds nothing", r"Write no review record",
                    r"at Tier 1 and 2 the independent review starts after your report"):
        rule(block, pattern)
    report = brief.split("## Final report", 1)[1]
    rule(report, r"What your self-review found and fixed, and what it left and why")
