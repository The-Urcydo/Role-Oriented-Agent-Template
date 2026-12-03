"""Template-level tests for the merge guard that generated projects get: `template/tools/merge_guarded.py`.

The guard ships with the `github` module as a tool; no instruction tells an agent to use it. Its unit tests live
in root-level `tool-tests/test_merge_guarded.py` and run inside a generated project, like the other tool tests.
This file checks what only the template can: the guard ships under both merge policies and disappears with the
`github` module, its required-check name matches the shipped workflow and ruleset, and it computes the same tier
floor as `review_tier.py` and this repository's own bash guard (`.github/scripts/merge_guarded.sh`) on the same
changed files.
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


def test_shipping_the_guard_changes_no_instruction_about_how_to_merge(agent_project, owner_project):
    # The guard is a tool a project may have; whether an agent merges through it is decided elsewhere. Nothing the
    # project's agents read names it, so every merge route is the one the project had without the tool.
    for project in (agent_project, owner_project):
        for rel in ("AGENTS.md", "agents"):
            files = [project / rel] if (project / rel).is_file() else sorted((project / rel).rglob("*"))
            for path in files:
                if path.is_file():
                    assert "merge_guarded" not in path.read_text(encoding="utf-8"), path
        for rel in ("docs/dev/explanation/merge-policy.md", "docs/dev/how-to/protect-the-repo.md"):
            assert "merge_guarded" not in (project / rel).read_text(encoding="utf-8"), rel


def test_the_guard_source_check_is_named_with_its_limit(agent_project):
    guard = (agent_project / "tools/merge_guarded.py").read_text(encoding="utf-8")
    adr = next((TEMPLATE / "docs/decisions").glob("0021-*.md")).read_text(encoding="utf-8")
    for name, text in (("guard", guard), ("ADR 0021", adr)):
        assert "source consistency check" in text.lower(), name
        assert "guard code: equal" not in text and "compares its own code" not in text, name
    assert "isolation comes from the fresh trusted" in guard


def test_the_commands_row_says_what_the_guard_checks_and_what_it_does_not_grant(agent_project):
    commands = (agent_project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    row = next(line for line in commands.splitlines() if "`merge_guarded.py" in line)
    assert "not below the floor the guard computes from GitHub's file records" in row
    assert "head branches are kept after a merge (when the token can read that setting)" in row
    assert "python3 -I -B tools/merge_guarded.py" in row and "clean checkout of the default branch's head" in row
    assert "grants no authority" in row and "only records a grant the caller already has" in row
    assert "reviewed-files manifest" in row and "never made from the pull request's live file list" in row
    assert "merge-guard recipe" not in row and "github.md" not in row
    assert "a binary file counts as 0 lines there, so this floor can be lower than the local `review_tier.py` floor" in row
    assert "the latest run of every check is success, neutral or skipped and the GitHub Actions job `check` is success" in row
    assert "every check is green" not in row
    assert "a missing final line feed is also read" in row
    assert "2 refused, nothing merged (also when GitHub answers `merged: false`)" in row
    assert "the outcome is uncertain" in row and "never retry after 3" in row
    assert "based on the branch identified as the default at startup" in row
    assert "based on the default branch" not in row and "when the default branch is not" not in row
    assert "from that branch's head, never from the PR" in row
    assert "a change of default during the run is not detected" in row and "when that branch is not `main`" in row


def test_the_commands_page_introduction_claims_only_what_every_command_does(agent_project, owner_project):
    for project in (agent_project, owner_project):
        text = (project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
        intro = next(line for line in text.splitlines() if line.startswith("Run `python3 tools/<name>.py`"))
        assert "unless the command's own row gives another invocation" in intro
        assert ("Exit 0 means success; any other exit means the command failed or refused, and its message says why. "
                "Where a row documents its exit codes, that row gives their meaning.") in intro
        for claim in ("exit 2 a usage error", "exit 2 means a usage error", "exit 1 a failed check",
                      "a command-specific condition", "that row decides"):
            assert claim not in intro, claim
        row = next(line for line in text.splitlines() if "`merge_guarded.py" in line)
        assert "python3 -I -B tools/merge_guarded.py" in row and "2 refused, nothing merged" in row


def test_a_command_that_refuses_exits_non_zero_with_a_message_as_the_commands_page_says(agent_project, tmp_path):
    """The intro promises only: exit 0 is success, any other exit is a failure or a refusal and says why. Several
    commands refuse with exit 2 (not 1) and `item_file.py` refuses to overwrite: run that refusal for real."""
    project = shutil.copytree(agent_project, tmp_path / "p")
    made = py(project, "tools/new_item.py", "refusal", "probe")
    assert made.returncode == 0, made.stderr
    item = "refusal-probe"
    first = py(project, "tools/item_file.py", item, "plan")
    assert first.returncode == 0, first.stderr
    second = py(project, "tools/item_file.py", item, "plan")
    assert second.returncode not in (0, 1), "the refusal is exit 2, so the page must not promise exit 1"
    assert second.returncode == 2 and "already exists" in second.stderr and second.stderr.startswith("error:")
    usage = py(project, "tools/new_item.py", "--no-such-flag")
    assert usage.returncode == 2 and "error" in usage.stderr


def test_the_tools_readme_row_stands_alone(agent_project):
    readme = (agent_project / "tools/README.md").read_text(encoding="utf-8")
    row = next(line for line in readme.splitlines() if line.startswith("| `merge_guarded.py`"))
    assert "the tier floor the guard computes from GitHub's file records" in row
    assert "can be lower than the local `review_tier.py` floor (a binary file), which the review procedure still requires" in row
    assert "reviewed-files manifest" in row and "clean, trusted checkout" in row and "python3 -I -B" in row
    assert "pinned to the reviewed head" in row and "grants no authority" in row
    assert "only records a grant the caller already has" in row
    assert "the policy's tier floor" not in row


def test_adr_0021_states_what_the_guard_does_and_does_not_do():
    adr = " ".join(next((TEMPLATE / "docs/decisions").glob("0021-*.md")).read_text(encoding="utf-8").split())
    assert f"GitHub Actions app id {_constant('GITHUB_ACTIONS_APP_ID')}" in adr and "has no host check of its own" in adr
    assert "on another GitHub host it refuses" not in adr
    assert "`remove_module.py github --apply` removes it" in adr
    assert "it does not detect a change of the default branch during its own run" in adr
    assert "Exit codes match the bash guard" not in adr and "parity is claimed only for the tier floor" in adr
    assert "(also when GitHub answers `merged: false`)" in adr and "After 3 the caller reads the pull request" in adr
    assert "3. **Deferred, not decided here: required under `agent`, optional under `owner`.**" in adr
    assert "4. **This repository keeps its bash guard**" in adr
    assert "the description of the ruleset as the only machine check available to a project" in adr
    assert "The ruleset remains the enforced gate; the guard is a further check a project may run" in adr


def test_the_guard_help_explains_unsupported_patterns_without_the_bash_guard(agent_project):
    r = py(agent_project, "-I", "tools/merge_guarded.py", "--help")
    assert r.returncode == 0
    assert "`__DOUBLESTAR__` is not supported (write `**` to cross directories" in r.stdout
    assert "bash" not in r.stdout.lower() and "template repository" not in r.stdout


def test_the_guard_help_states_its_prerequisites(agent_project):
    r = py(agent_project, "-I", "tools/merge_guarded.py", "--help")
    assert r.returncode == 0
    out = " ".join(r.stdout.split())  # the help wraps lines: compare the words, not the line breaks
    for text in ("a default branch named `main`", "(CI_PUSH_BRANCH; change both together)",
                 "automatic deletion of head branches", "python3 -I -B tools/merge_guarded.py",
                 "clean, trusted checkout", "Running the guard grants no authority",
                 "only records a grant the caller already", "merge commit pinned to the head",
                 "Exit codes: 0 merged and verified; 2 refused"):
        assert text in out, text
    for text in ("references/", "recipe", "orchestrator merges"):
        assert text not in out, text


def test_the_guard_prerequisite_in_the_workflow_is_documented():
    workflow = (TEMPLATE / "template/.github/workflows/check.yml").read_text(encoding="utf-8")
    assert "tools/merge_guarded.py waits for push CI here: keep this branch equal to its CI_PUSH_BRANCH" in workflow
    assert "and REQUIRED_CHECK in tools/merge_guarded.py; rename all three together." in workflow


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
# The same patterns written with CRLF line ends, trailing spaces and tabs, comments, blank lines and a `./` pattern:
# every reader normalises these the same way, so the floors must still agree.
NORMALISED = "".join(f"  {line}  \t\r\n" for line in GENERATED_SENSITIVE.splitlines()) + "\r\n# note\r\n./docs/\r\n\t\r\n"
LISTS = {"repo-list": SENSITIVE_PATHS, "extra-patterns": SENSITIVE_PATHS + EXTRA_SENSITIVE + PLACEHOLDER_PATTERNS,
         "generated-list": GENERATED_SENSITIVE, "normalised-list": NORMALISED}
# Lists the shipped guard refuses instead of computing a floor: their readers could see different patterns.
REFUSED_LISTS = {
    "no-break space": GENERATED_SENSITIVE + "\u00a0x/\n",
    "vertical tab": GENERATED_SENSITIVE + "a\x0bb/\n",
    "form feed": GENERATED_SENSITIVE + "a\x0cb/\n",
    "lone carriage return": GENERATED_SENSITIVE + "a\rb/\n",
    "line separator": GENERATED_SENSITIVE + "a\u2028b/\n",
    "next line": GENERATED_SENSITIVE + "a\x85b/\n",
    "byte-order mark": "\ufeff" + GENERATED_SENSITIVE,
    "reserved placeholder": GENERATED_SENSITIVE + PLACEHOLDER_PATTERNS,
    "a lone star": "*\n",
    "a star among others": GENERATED_SENSITIVE + "*\n",
    "a double star": "docs/\n**\n",
}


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


def test_the_shipped_guard_refuses_every_list_its_readers_could_split_differently(tmp_path):
    script = (f"import json, sys\nsys.path.insert(0, {str(TOOLS)!r})\nimport merge_guarded\n"
              "cases = json.load(sys.stdin)\n"
              "print(json.dumps({k: merge_guarded.sensitive_list_problem(v) for k, v in cases.items()}))\n")
    every = {**REFUSED_LISTS, **{f"accepted {k}": v for k, v in LISTS.items() if k != "extra-patterns"}}
    r = subprocess.run([sys.executable, "-B", "-c", script], input=json.dumps(every), capture_output=True, text=True,
                       cwd=tmp_path, timeout=60)
    assert r.returncode == 0, r.stderr
    problems = json.loads(r.stdout)
    for name in REFUSED_LISTS:
        assert problems[name], f"{name}: the shipped guard must refuse this list"
    for name in every:
        if name.startswith("accepted "):
            assert problems[name] is None, f"{name}: {problems[name]}"


def test_a_no_break_space_would_lower_the_floor_below_the_bash_guard(tmp_path):
    # Why U+00A0 is refused: str.strip() turns the pattern into `x/`, which misses the path; the bash guard keeps it.
    path = "\u00a0x/a.md"
    patterns = REFUSED_LISTS["no-break space"]
    tool = _load_review_tier()
    assert tool.compute_tier([tool.Change("M", path, None, 1, 0)], tool.parse_patterns(patterns))["tier"] == 0
    files = [changed_file(path, 1)]
    scenario = build_scenario(files=(path,), file_objects=files, sensitive_paths=patterns,
                              statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path, scenario, files=(path,))
    assert result.code == 0 and "tier floor: 2 (" in result.out, result.out + result.err


def test_a_star_list_would_lower_the_floor_below_the_bash_guard(tmp_path):
    # Why a pattern that matches "" is refused: the bash guard tests a missing old path as "", and `*` matches it.
    files, patterns = [changed_file("docs/note.md", 1)], "*\n"
    tool = _load_review_tier()
    assert tool.compute_tier([tool.Change("M", "docs/note.md", None, 1, 0)], tool.parse_patterns(patterns))["tier"] == 0
    scenario = build_scenario(files=("docs/note.md",), file_objects=files, sensitive_paths=patterns,
                              statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path, scenario, files=("docs/note.md",))
    assert result.code == 0 and "tier floor: 2 (" in result.out, result.out + result.err


EMPTY_SHAPES = ["*", "**", "***", "**/", "*/", "**/*", "*.md", "docs/", "docs/*", "a", "[x]", "?", "*?", "+*"]


@pytest.mark.parametrize("pattern", EMPTY_SHAPES)
def test_the_bash_guard_matches_the_empty_path_exactly_when_python_does(tmp_path, pattern):
    # The bash guard tests every file's missing old path as "". If it matched "" for a pattern review_tier does not,
    # the shipped guard would have to refuse that shape too; this pins that no such shape exists in the corpus.
    tool = _load_review_tier()
    path = "zz/q.md"
    expected = 2 if tool.matches(pattern, path) or tool.matches(pattern, "") else 0
    files = [changed_file(path, 1)]
    scenario = build_scenario(files=(path,), file_objects=files, sensitive_paths=pattern + "\n",
                              statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path, scenario, files=(path,))
    assert result.code == 0, result.err
    assert f"tier floor: {expected} (" in result.out, (pattern, result.out)
