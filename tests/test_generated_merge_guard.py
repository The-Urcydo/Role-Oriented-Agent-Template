"""Template-level tests for the merge guard that generated projects get: `template/tools/merge_guarded.py`.

The guard ships with the `github` module. Its unit tests live in root-level `tool-tests/test_merge_guarded.py`
and run inside a generated project, like the other tool tests. This file checks what only the template can:
the guard ships under both merge policies and disappears with the `github` module, its required-check name
matches the shipped workflow and ruleset, and it computes the same tier floor as `review_tier.py` and this
repository's own bash guard (`.github/scripts/merge_guarded.sh`) on the same changed files.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_merge_guard import (  # this repository's bash guard harness: the third side of the parity check
    EXTRA_SENSITIVE,
    PARITY_CASES,
    SENSITIVE_PATHS,
    _load_review_tier,
    agent_review,
    build_scenario,
    changed_file,
    run_guard,
)

TEMPLATE = Path(__file__).resolve().parents[1]
TOOLS = TEMPLATE / "template" / "tools"
GUARD = TOOLS / "merge_guarded.py"
BASH_GUARD = TEMPLATE / ".github" / "scripts" / "merge_guarded.sh"
SHIPPED_TESTS = TEMPLATE / "tool-tests" / "test_merge_guarded.py"
GENERATED_SENSITIVE = (TEMPLATE / "template" / "agents" / "sensitive-paths.txt").read_text(encoding="utf-8")
GUARD_ROWS = ("tools/README.md", "docs/dev/reference/commands.md")


def generate(dest: Path, **answers: str) -> Path:
    answers.setdefault("project_name", "Guard Probe")
    data = [x for k, v in answers.items() for x in ("--data", f"{k}={v}")]
    r = subprocess.run([sys.executable, "-m", "copier", "copy", "--defaults", "--trust", "-q", *data,
                        "--vcs-ref", "HEAD", str(TEMPLATE), str(dest)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, f"copier copy failed:\n{r.stdout}\n{r.stderr}"
    return dest


def py(project: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", *args], cwd=project, capture_output=True, text=True, timeout=300,
                          env={**os.environ, "REPO_ROOT": str(project)})


def _healthy(project: Path) -> None:
    for args in (("tools/check.py", "--strict"), ("tools/sync_indexes.py", "--check"), ("tools/sync_agents.py", "--check")):
        r = py(project, *args)
        assert r.returncode == 0, f"{project.name}: {' '.join(args)}\n{r.stdout}{r.stderr}"


def _rule8(project: Path) -> str:
    [line] = [ln for ln in (project / "AGENTS.md").read_text(encoding="utf-8").splitlines() if ln.startswith("8. ")]
    return line


def _constant(name: str):
    tree = ast.parse(GUARD.read_text(encoding="utf-8"))
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)]
    assert len(values) == 1, f"{name} must be assigned once at module level"
    return ast.literal_eval(values[0])


@pytest.fixture(scope="module")
def agent_project(tmp_path_factory) -> Path:
    return generate(tmp_path_factory.mktemp("guard-agent") / "p", profile="full")


@pytest.fixture(scope="module")
def owner_project(tmp_path_factory) -> Path:
    return generate(tmp_path_factory.mktemp("guard-owner") / "p", profile="full", merge_policy="owner")


# ---------------------------------------------------------------- shipping

def test_the_guard_ships_with_the_github_module_under_both_policies(agent_project, owner_project):
    for project in (agent_project, owner_project):
        assert (project / "tools/merge_guarded.py").is_file(), project
        for rel in GUARD_ROWS:
            assert "merge_guarded.py" in (project / rel).read_text(encoding="utf-8"), rel
        _healthy(project)
    # One plain file for both policies: the guard reads the policy from the default branch when it runs.
    assert (agent_project / "tools/merge_guarded.py").read_bytes() == (owner_project / "tools/merge_guarded.py").read_bytes()
    assert not (TOOLS / "merge_guarded.py.jinja").exists()
    r = py(agent_project, "tools/merge_guarded.py", "--help")
    assert r.returncode == 0 and "Merged-under: merge_policy=<policy>" in r.stdout, r.stderr


def test_rule_8_names_the_guard_under_agent_and_keeps_the_owner_rule(agent_project, owner_project):
    agent, owner = _rule8(agent_project), _rule8(owner_project)
    assert ("`tools/merge_guarded.py` run from a clean checkout of the default branch, when that branch has it, else "
            "`agents/skills/merge-work/SKILL.md`") in agent
    assert owner.startswith("8. Merge policy `owner`: merge, and any other action on shared state, only with the "
                            "owner's own grant"), owner
    assert "merge_guarded" not in owner, "the owner rule keeps its meaning; merge-work says the guard is optional"
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    assert "python3 -B tools/merge_guarded.py <PR> <reviewed head sha> <reviewed files file>" in skill
    assert "Under `owner` you may run it the same way after the grant; it cannot check the grant." in skill


def test_every_instruction_runs_the_guard_from_the_default_branch(agent_project):
    # A PR checked out on the item branch would run its own copy of the guard: every route says where to run it.
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    assert "the default branch has `tools/merge_guarded.py`" in skill
    assert "never the item branch: `git fetch origin && git worktree add --detach <tmp> origin/<default>`" in skill
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    assert "git worktree add --detach ../merge-guard-<n> origin/<default>" in github
    assert "(cd ../merge-guard-<n> && python3 -B tools/merge_guarded.py <n>" in github
    assert "git cat-file -e origin/<default>:tools/merge_guarded.py" in github
    assert "The default branch decides, never the item branch" in github
    how_to = (agent_project / "docs/dev/how-to/protect-the-repo.md").read_text(encoding="utf-8")
    assert "with `python3 -B` from a clean checkout of the default branch's head, never from the item branch" in how_to
    commands = (agent_project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    assert "Run it with `python3 -B` from a clean checkout of the default branch's head" in commands
    for rel, text in (("merge-work", skill), ("github.md", github), ("protect-the-repo.md", how_to)):
        assert not re.search(r"(?<!-B )tools/merge_guarded\.py <", text), f"{rel} runs the guard without -B"


def test_the_raw_merge_command_is_only_for_a_project_without_the_guard(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    raw = [line for line in github.splitlines() if "-X PUT" in line]
    assert raw and all("only when the default branch has no `tools/merge_guarded.py`" in line for line in raw), raw
    gate = github.split("## The gate under policy `agent`", 1)[1].split("## The merge guard", 1)[0]
    assert "the guard is the only merge route" in gate and "Only without it, merge with the pinned merge commit" in gate


def test_the_guard_prerequisites_are_documented(agent_project):
    how_to = (agent_project / "docs/dev/how-to/protect-the-repo.md").read_text(encoding="utf-8")
    assert "**Settings → General → Pull Requests → Automatically delete head branches**" in how_to
    assert "the guard merges and then exits 3" in how_to
    assert "change the workflow's `push` branches and `CI_PUSH_BRANCH` in `tools/merge_guarded.py` together" in how_to
    policy = (agent_project / "docs/dev/explanation/merge-policy.md").read_text(encoding="utf-8")
    assert "may run `tools/merge_guarded.py`, when installed, as an extra machine check" in policy


def test_the_shipped_guard_tests_pass_in_a_generated_project(tmp_path):
    project = generate(tmp_path / "p", profile="full")
    target = project / "tools" / "tests"
    target.mkdir(parents=True)
    shutil.copyfile(SHIPPED_TESTS, target / SHIPPED_TESTS.name)
    r = py(project, "-m", "unittest", "discover", "-s", "tools/tests", "-p", SHIPPED_TESTS.name)
    assert r.returncode == 0, r.stderr[-3000:]
    ran = re.search(r"^Ran (\d+) tests?", r.stderr, re.M)
    assert ran and int(ran.group(1)) >= 80 and "skipped" not in r.stderr, r.stderr[-1000:]


@pytest.mark.parametrize("answers", [{"profile": "lean"}, {"profile": "lean", "merge_policy": "owner"}],
                         ids=["lean-agent", "lean-owner"])
def test_a_project_without_the_github_module_has_no_guard(tmp_path, answers):
    project = generate(tmp_path / "p", **answers)
    assert not (project / "tools/merge_guarded.py").exists()
    for rel in GUARD_ROWS:
        assert "merge_guarded.py" not in (project / rel).read_text(encoding="utf-8"), rel
    assert py(project, "tools/check.py", "--strict").returncode == 0


def test_cutting_the_github_module_removes_the_guard_and_its_rows(tmp_path):
    project = generate(tmp_path / "p", profile="full")
    dry = py(project, "tools/remove_module.py", "github")
    assert "would remove: tools/merge_guarded.py" in dry.stdout, dry.stdout
    r = py(project, "tools/remove_module.py", "github", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "no longer contains the marker" not in r.stdout, r.stdout
    assert not (project / "tools/merge_guarded.py").exists() and not (project / ".github").exists()
    for rel in GUARD_ROWS:
        assert "merge_guarded" not in (project / rel).read_text(encoding="utf-8"), rel
    assert py(project, "tools/check.py", "--strict").returncode == 0


def test_the_guard_is_a_github_module_path_with_a_copier_exclude():
    modules = json.loads((TOOLS / "modules.json").read_text(encoding="utf-8"))["modules"]
    assert "tools/merge_guarded.py" in modules["github"]["paths"]
    assert "merge_guarded.py" in modules["github"]["removal_notes"]
    excludes = (TEMPLATE / "copier.yml").read_text(encoding="utf-8")
    assert "\"{% if 'github' not in enabled_modules %}/tools/merge_guarded.py{% endif %}\"" in excludes


def test_the_required_check_matches_the_shipped_workflow_and_ruleset(agent_project, owner_project):
    yaml = pytest.importorskip("yaml")
    required = _constant("REQUIRED_CHECK")
    jobs = yaml.safe_load((TEMPLATE / "template/.github/workflows/check.yml").read_text(encoding="utf-8"))["jobs"]
    assert required in jobs and jobs[required].get("name", required) == required, \
        "the guard's REQUIRED_CHECK must be the context GitHub reports for the shipped CI job"
    for project in (agent_project, owner_project):
        ruleset = json.loads((project / ".github/rulesets/protect-default-branch.json").read_text(encoding="utf-8"))
        rules = {r["type"]: r.get("parameters", {}) for r in ruleset["rules"]}
        contexts = [c["context"] for c in rules["required_status_checks"]["required_status_checks"]]
        assert contexts[0] == required, contexts
    assert _constant("REVIEW_CONTEXT") == "agent-review"
    push = yaml.safe_load((TEMPLATE / "template/.github/workflows/check.yml").read_text(encoding="utf-8"))[True]["push"]
    assert push["branches"] == [_constant("CI_PUSH_BRANCH")], "the guard waits for push CI on CI_PUSH_BRANCH"
    # The bash guard binds its required check to the same app; the shipped guard is no looser.
    assert f"(.app.id // 0) == {_constant('GITHUB_ACTIONS_APP_ID')}" in BASH_GUARD.read_text(encoding="utf-8")


# ---------------------------------------------------------------- parity of the tier floor

# GitHub's file status -> git's letter; `changed` is a mode or type change.
_GIT_STATUS = {"added": "A", "modified": "M", "removed": "D", "renamed": "R", "copied": "C", "changed": "T"}
GENERATED_CASES = {
    "the answers file": [changed_file(".copier-answers.yml", 1, 1)],
    "a tool": [changed_file("tools/check.py", 2, 1)],
    "a nested AGENTS.md": [changed_file("docs/AGENTS.md", 1)],
    "a nested manifest": [changed_file("apps/web/package.json", 1)],
    "a root requirements file": [changed_file("requirements-dev.txt", 1)],
    "a mode change of a Markdown file": [changed_file("docs/a.md", 0, 0, status="changed")],
    "an added Markdown file": [changed_file("docs/new.md", 12, status="added")],
    "a rename out of the harness": [changed_file("docs/x.md", 0, 0, status="renamed", previous_filename="agents/x.md")],
    # The bash guard swaps `**` for a placeholder while it builds its regex; a pattern that spells the placeholder.
    "a literal placeholder name, exact": [changed_file("lit/__DOUBLESTAR__.md", 1)],
    "a literal placeholder name in a glob": [changed_file("glob/a__DOUBLESTAR__.md", 1)],
}
PLACEHOLDER_PATTERNS = "lit/__DOUBLESTAR__.md\nglob/*__DOUBLESTAR__.md\n"
ALL_CASES = {**PARITY_CASES, **GENERATED_CASES}
LISTS = {"repo-list": SENSITIVE_PATHS, "extra-patterns": SENSITIVE_PATHS + EXTRA_SENSITIVE + PLACEHOLDER_PATTERNS,
         "generated-list": GENERATED_SENSITIVE}


@pytest.fixture(scope="module")
def python_guard_floors(tmp_path_factory) -> dict[str, int]:
    """Every case's floor from the shipped guard's own function, in one fresh interpreter that writes no bytecode."""
    cases = {f"{name}|{list_id}": {"files": files, "sensitive": LISTS[list_id]}
             for name, files in ALL_CASES.items() for list_id in LISTS}
    script = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(TOOLS)!r})\n"
        "import merge_guarded\n"
        "cases = json.load(sys.stdin)\n"
        "print(json.dumps({k: merge_guarded.tier_floor(v['files'], v['sensitive'])['tier'] for k, v in cases.items()}))\n"
    )
    r = subprocess.run([sys.executable, "-B", "-c", script], input=json.dumps(cases), capture_output=True, text=True,
                       cwd=tmp_path_factory.mktemp("floors"), timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.parametrize("name", sorted(ALL_CASES))
@pytest.mark.parametrize("list_id", sorted(LISTS))
def test_the_shipped_guard_the_tool_and_the_bash_guard_agree_on_the_floor(tmp_path, python_guard_floors, name, list_id):
    files, patterns = ALL_CASES[name], LISTS[list_id]
    tool = _load_review_tier()
    changes = [tool.Change(_GIT_STATUS[f["status"]], f["filename"], f.get("previous_filename"), f["additions"],
                           f["deletions"]) for f in files]
    expected = tool.compute_tier(changes, tool.parse_patterns(patterns))["tier"]
    names = tuple(f["filename"] for f in files)
    scenario = build_scenario(files=names, file_objects=files, sensitive_paths=patterns,
                              statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path, scenario, files=names)
    assert result.code == 0, result.err
    bash = next(line for line in result.out.splitlines() if line.startswith("tier floor:"))
    python = python_guard_floors[f"{name}|{list_id}"]
    assert bash.startswith(f"tier floor: {expected} ("), f"{name}: review_tier.py says {expected}, the bash guard {bash}"
    assert python == expected, f"{name}: review_tier.py says {expected}, merge_guarded.py says {python}"


def test_the_parity_cases_reach_every_tier_under_the_generated_list(python_guard_floors):
    floors = {python_guard_floors[f"{name}|generated-list"] for name in ALL_CASES}
    assert floors == {0, 1, 2}


def test_the_shipped_guard_refuses_a_list_the_bash_guard_reads_differently(tmp_path):
    # The bash guard turns a literal `__DOUBLESTAR__` inside a `*` pattern into `**`, so on `glob/a/b/c.md` its floor
    # is 2 while review_tier.py's is 0. The shipped guard must never be looser than the bash guard, so it refuses any
    # trusted list with such a pattern (tool-tests: test_a_pattern_holding_the_bash_placeholder_is_refused).
    files, patterns = [changed_file("glob/a/b/c.md", 1)], SENSITIVE_PATHS + PLACEHOLDER_PATTERNS
    tool = _load_review_tier()
    assert tool.compute_tier([tool.Change("M", "glob/a/b/c.md", None, 1, 0)], tool.parse_patterns(patterns))["tier"] == 0
    scenario = build_scenario(files=("glob/a/b/c.md",), file_objects=files, sensitive_paths=patterns,
                              statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path, scenario, files=("glob/a/b/c.md",))
    assert result.code == 0 and "tier floor: 2 (" in result.out, result.out + result.err
    script = (f"import sys\nsys.path.insert(0, {str(TOOLS)!r})\nimport merge_guarded\n"
              f"print(','.join(merge_guarded.ambiguous_patterns({patterns!r})))\n")
    r = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True, cwd=tmp_path, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "lit/__DOUBLESTAR__.md,glob/*__DOUBLESTAR__.md"
    assert "def test_a_pattern_holding_the_bash_placeholder_is_refused" in SHIPPED_TESTS.read_text(encoding="utf-8")
