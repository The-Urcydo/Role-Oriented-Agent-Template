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
    rule(step_4, r"review.*(?:yourself|own).*before step 5")
    rule(step_4, r"`review-work`.*1 and 3[–-]6.*own diff")
    rule(step_4, r"no `review.md`.*no verdict")
    rule(step_4, r"repeat until.*(?:nothing|no findings)")
    assert charter.index(step_4) < charter.index(steps(charter)["5"])


def test_review_work_lets_the_builder_borrow_its_checklist_without_being_the_review():
    skill = read("template/agents/skills/review-work/SKILL.md")
    preamble = skill.split("\n1. ", 1)[0]
    rule(preamble, r"(?:must not|cannot).*role that (?:built|implemented)")
    rule(preamble, r"builder.*1 and 3[–-]6.*own diff.*self-review")
    rule(preamble, r"not this review")
    rule(preamble, r"defer.*`Docs to update:`.*completion.*criteria.*after the docs return")
    checklist = steps(skill)
    for number, pattern in (("1", r"brief.*pull request.*diff"), ("3", r"checks yourself"),
                            ("4", r"acceptance criterion.*evidence"), ("5", r"rules.*ADRs.*ownership"),
                            ("6", r"criteria do not cover.*base commit")):
        rule(checklist[number], pattern)
    with pytest.raises(AssertionError, match="duplicate numbered steps"):
        steps("1. first\n1. second\n")


def test_the_builder_brief_asks_for_the_self_review_and_its_result():
    brief = read("template/agents/skills/orchestrate-work/assets/builder-brief.md")
    block = brief.split("## Before your final report\n", 1)[1].split("\n## ", 1)[0]
    for pattern in (r"review your own work first", r"each success criterion.*committed head",
                    r"list.*file.*brief did not name", r"new tests.*pass.*base commit",
                    r"repeat until.*(?:nothing|no findings)", r"no review record",
                    r"Tier 1 and 2.*independent review.*after your report"):
        rule(block, pattern)
    report = brief.split("## Final report", 1)[1]
    rule(report, r"self-review.*found.*fixed.*left.*why")
