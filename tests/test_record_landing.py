"""Keep the record-landing contract and its pointers in step; no forge writes or agent runs."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATE = "template/agents/skills/orchestrate-work/"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def rule(text, pattern):
    assert re.search(pattern, " ".join(text.split()), re.I), pattern


def step(text, number):
    return re.search(rf"(?ms)^{number}\. (.*?)(?=^\d+\. |^## |\Z)", text)[1]


def landing():
    tiers = read(ORCHESTRATE + "references/review-tiers.md")
    heading = "## Land the record, then post the status\n"
    assert heading in tiers, "the shared landing procedure is missing"
    return tiers.split(heading, 1)[1].split("\n## The status", 1)[0]


@pytest.mark.parametrize("policy", ["agent", "owner"])
def test_rule_8_exempts_only_the_roles_own_item_branch_commits(policy):
    rules = read("template/AGENTS.md.jinja")
    rule = next(line for line in rules.splitlines() if f"8. Merge policy `{policy}`" in line)
    assert re.search(r"own commits.*same-repository PR branch.*no grant", rule)
    assert re.search(r"reviewer: only.*charter.*record landing", rule)
    assert "shared-state actions" in rule and "owner's own grant" in rule
    grants = read("template/agents/protocols/escalation.md").split("## Grants and delegation", 1)[1]
    for pattern in (r"neither a fork nor the default branch",
                    r"default branch.*forks.*merges.*forge approvals.*pull-request comments.*shared state"):
        assert re.search(pattern, " ".join(grants.split())), pattern


def test_the_charter_owns_the_reviewers_write_limit_and_the_brief_points_to_it():
    charter = read("template/agents/roles/reviewer/ROLE.md")
    never = next(line for line in charter.splitlines() if line.startswith("never:"))
    for limit in (r"push.*outside.*landing procedure.*record list", r"approve.*forge",
                  r"\bmerge\b", r"comment.*pull request"):
        rule(never, limit)
    brief = read(ORCHESTRATE + "assets/reviewer-brief.md")
    limits = brief.split("## Limits", 1)[1].split("\n## ", 1)[0]
    rule(limits, r"charter.*`agents/roles/reviewer/ROLE.md`.*`never`")
    assert "must not push" not in brief
    rule(landing().split("\n1. ", 1)[0], r"write limits.*`agents/roles/reviewer/ROLE.md`.*`never`")


def test_every_finish_route_points_to_one_landing_procedure():
    routes = [
        "template/agents/roles/builder/ROLE.md", "template/agents/roles/reviewer/ROLE.md",
        "template/agents/skills/review-work/SKILL.md",
        ORCHESTRATE + "SKILL.md", ORCHESTRATE + "references/briefs.md",
        ORCHESTRATE + "assets/builder-brief.md", ORCHESTRATE + "assets/reviewer-brief.md",
    ]
    for path in routes:
        assert "Land the record, then post the status" in read(path), path
        assert "gh api repos/<owner>/<repo>/statuses/" not in read(path), path
    procedure = landing()
    intro = procedure.split("\n1. ", 1)[0]
    for pattern in (r"item's move.*once", r"(?:without|with no|no) work items.*initial tier check.*step 2",
                    r"skip only steps 3 to 6", r"Never record.*higher", r"push nothing.*post nothing",
                    r"under `owner` only.*session.*owner's own grant", r"otherwise.*verdict without a status"):
        rule(intro, pattern)
    assert procedure.index("Initial tier check") < procedure.index(step(procedure, 3))
    assert procedure.index("Final tier check") < procedure.index(step(procedure, 6))
    rule(step(procedure, 3), r"Commit.*review notes only")
    rule(step(procedure, 6), r"push only.*linear extension")
    rule(step(procedure, 7), r"Under `owner`.*post only.*owner's own grant.*that write")


def test_acceptance_checks_every_commit_since_the_original_accepted_head():
    briefs = read(ORCHESTRATE + "references/briefs.md")
    verdict = briefs.split("## Severity and verdict", 1)[1].split("\n## ", 1)[0]
    rule(verdict, r"original.*SHA.*`<accepted-sha>`.*never replace.*hand-back SHA")
    rule(verdict, r"`<accepted-sha>` as `<record-base-sha>`")
    procedure = landing()
    for check in ("git merge-base --is-ancestor <record-base-sha> HEAD",
                  "git rev-list --merges <record-base-sha>..HEAD",
                  "git log --no-renames --name-only --format= <record-base-sha>..HEAD",
                  "git show --no-renames <sha>"):
        assert check in procedure
    rule(step(procedure, 1), r"whole-range check.*before reusing.*acceptance")
    whole_range = step(procedure, 6)
    rule(whole_range, r"every intervening commit.*not only.*net diff")
    rule(verdict, r"whole-range check.*both handoffs")
    rule(whole_range, r"only the tool-written fields")
    rule(whole_range, r"light item.*only those fields and `## Review`")
    rule(whole_range, r"criteria.*`do_not`.*builder identity.*every other field or section.*unchanged")


def test_the_manifest_and_status_use_the_landed_head_in_that_order():
    procedure = landing()
    push = step(procedure, 6)
    landed = step(procedure, 7)
    rule(push, r"push only.*linear extension")
    rule(landed, r"landed head.*reviewed-files manifest.*reconcile")
    rule(landed, r"post success.*same SHA")
    assert procedure.index(push) < procedure.index(landed)
    assert landed.index("reviewed-files manifest") < landed.index("post success")
    tiers = read(ORCHESTRATE + "references/review-tiers.md")
    status = tiers.split("## The status", 1)[1]
    rule(status.split("\n```", 1)[0], r"`agent-review`.*exact landed head.*under `owner` only.*owner's own grant.*that write")
    rule(status, r"diff.*base.*landed head.*including.*record files")
    github = read("template/agents/skills/merge-work/references/github.md")
    gate = github.split("## The gate under policy `agent`", 1)[1].split("\n## ", 1)[0]
    rule(gate, r"`head`.*landed head.*reviewer cleared")
    rule(gate, r"manifest.*after landing.*including.*record files")
