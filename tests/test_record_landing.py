"""Keep the record-landing contract and its pointers in step; no forge writes or agent runs."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATE = "template/agents/skills/orchestrate-work/"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def landing():
    tiers = read(ORCHESTRATE + "references/review-tiers.md")
    heading = "## Land the record, then post the status\n"
    assert heading in tiers, "the shared landing procedure is missing"
    return tiers.split(heading, 1)[1].split("\n## The status", 1)[0]


@pytest.mark.parametrize("policy", ["agent", "owner"])
def test_rule_8_exempts_only_the_roles_own_item_branch_commits(policy):
    rules = read("template/AGENTS.md.jinja")
    rule = next(line for line in rules.splitlines() if f"8. Merge policy `{policy}`" in line)
    assert "role's own commits on its item's same-repository PR branch need no grant" in rule
    assert "reviewer: only the charter's record landing" in rule
    assert "shared-state actions" in rule and "owner's own grant" in rule
    grants = read("template/agents/protocols/escalation.md").split("## Grants and delegation", 1)[1]
    assert "neither a fork nor the default branch" in grants
    assert "default branch, forks, merges, forge approvals and pull-request comments stay shared state" in grants


def test_the_charter_owns_the_reviewers_write_limit_and_the_brief_points_to_it():
    charter = read("template/agents/roles/reviewer/ROLE.md")
    never = next(line for line in charter.splitlines() if line.startswith("never:"))
    for limit in ("push code or any file outside the landing procedure's record list", "approve on the forge",
                  "merge", "comment on the pull request"):
        assert limit in never
    brief = read(ORCHESTRATE + "assets/reviewer-brief.md")
    assert "reviewer charter (`agents/roles/reviewer/ROLE.md`, `never`)" in brief
    assert "must not push" not in brief
    assert "write limits live in `agents/roles/reviewer/ROLE.md`, `never`" in landing()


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
    assert "move runs once" in procedure
    assert procedure.index("Initial tier check") < procedure.index("Commit your review notes")
    assert procedure.index("Final tier check") < procedure.index("push only this linear extension")
    assert "Without work items, still run the initial tier check (step 2)" in procedure
    assert "skip only steps 3 to 6" in procedure
    assert "Never record a higher one" in procedure
    assert "push nothing, post nothing" in procedure
    assert "under `owner` only when this session holds the owner's own grant" in procedure
    assert "otherwise return the verdict without a status" in procedure
    assert "Under `owner`, post only with the owner's own grant for that write" in procedure


def test_acceptance_checks_every_commit_since_the_original_accepted_head():
    briefs = read(ORCHESTRATE + "references/briefs.md")
    assert "original reviewed SHA associated with that acceptance as `<accepted-sha>`" in briefs
    assert "never replace it with a later hand-back SHA" in briefs
    assert "using `<accepted-sha>` as `<record-base-sha>`" in briefs
    procedure = landing()
    for check in ("git merge-base --is-ancestor <record-base-sha> HEAD",
                  "git rev-list --merges <record-base-sha>..HEAD",
                  "git log --no-renames --name-only --format= <record-base-sha>..HEAD",
                  "git show --no-renames <sha>"):
        assert check in procedure
    assert "before reusing that acceptance" in procedure
    assert "every intervening commit, not only the net diff" in procedure
    assert "including both handoffs" in briefs
    assert "only the tool-written fields" in procedure
    assert "only those fields and `## Review`" in procedure
    assert "criteria, `do_not`, builder identity and every other field or section stay unchanged" in procedure


def test_the_manifest_and_status_use_the_landed_head_in_that_order():
    procedure = landing()
    assert procedure.index("push only this linear extension") < procedure.index("record the reviewed-files manifest")
    assert procedure.index("record the reviewed-files manifest") < procedure.index("post success on that same SHA")
    tiers = read(ORCHESTRATE + "references/review-tiers.md")
    status = tiers.split("## The status", 1)[1]
    assert "exact landed head commit" in status
    assert "under `owner` only with the owner's own grant for that write" in status
    assert "diff from the base to the landed head, including the record files" in status
    github = read("template/agents/skills/merge-work/references/github.md")
    assert "`head` is the landed head the reviewer cleared" in github
    assert "manifest, recorded after landing and including the item's record files" in github
