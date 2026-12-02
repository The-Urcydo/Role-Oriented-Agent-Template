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
    assert ("the merge-guard recipe in `agents/skills/merge-work/references/github.md` when the default branch has "
            "`tools/merge_guarded.py`, else `agents/skills/merge-work/SKILL.md`") in agent
    assert owner.startswith("8. Merge policy `owner`: merge, and any other action on shared state, only with the "
                            "owner's own grant"), owner
    assert "merge_guarded" not in owner, "the owner rule keeps its meaning; merge-work says the guard is optional"
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    assert "merge only through the merge-guard recipe in `references/github.md`" in skill
    assert "Under `owner`, after the grant, the recipe with `OWNER_GRANTED=1` is optional." in skill


def test_merge_work_reads_the_policy_from_the_default_branch(agent_project):
    # A PR that flips `owner` to `agent` in its own checkout must not pick the grant-free route for itself.
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    policy = skill.split("**Policy.**", 1)[1].split("\n", 1)[0]
    assert "never from the item branch's checkout: `git fetch origin && git show origin/<default>:.copier-answers.yml`" in policy
    assert "A pull request that changes the policy does not change how it is merged." in policy


def test_every_instruction_points_to_the_one_recipe(agent_project):
    # The recipe is the only place that says how to run the guard; the other texts point to it.
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    how_to = (agent_project / "docs/dev/how-to/protect-the-repo.md").read_text(encoding="utf-8")
    commands = (agent_project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    assert "only through the merge-guard recipe in `agents/skills/merge-work/references/github.md`" in how_to
    assert "Run it only through the merge-guard recipe in `agents/skills/merge-work/references/github.md`" in commands
    assert "The default branch decides whether the project has the guard, never the item branch" in github
    for rel, text in (("merge-work", skill), ("protect-the-repo.md", how_to), ("commands.md", commands)):
        assert "tools/merge_guarded.py <" not in text and "worktree add" not in text, f"{rel} repeats the recipe"
    assert _recipe(agent_project).count("python3 -I -B tools/merge_guarded.py") == 1


def test_the_raw_merge_command_is_only_for_a_project_without_the_guard_or_under_owner(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    raw = [line for line in github.splitlines() if "-X PUT" in line]
    assert raw and all("under `agent` only when the default branch has no `tools/merge_guarded.py`, under `owner` "
                       "after the grant" in line for line in raw), raw
    gate = github.split("## The gate under policy `agent`", 1)[1].split("## Policy `owner`", 1)[0]
    assert "the merge-guard recipe below is the only merge route" in gate and "Only without the guard, merge" in gate
    owner = github.split("## Policy `owner`", 1)[1].split("## The merge guard", 1)[0]
    assert "merge with the pinned merge commit above" in owner and "optional extra machine check" in owner


def test_the_docs_say_which_prerequisites_the_guard_sees_before_the_write(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    assert "when **Automatically delete head branches** is off and the token can read that setting" in github
    assert "It cannot see a hidden deletion setting or a disabled or edited push workflow" in github
    how_to = (agent_project / "docs/dev/how-to/protect-the-repo.md").read_text(encoding="utf-8")
    assert "a push workflow that is disabled or edited to skip `check`: that shows up only after the merge" in how_to


def test_the_merge_policy_page_does_not_overstate_binary_files(agent_project):
    page = (agent_project / "docs/dev/explanation/merge-policy.md").read_text(encoding="utf-8")
    assert "the guard enforces the floor it can compute from GitHub's file records" in page
    assert "for one the guard's floor can be lower than the local tool's: Tier 1, or Tier 0 for a file named `.md`" in page


def test_the_source_check_is_named_with_its_limit(agent_project):
    guard = (agent_project / "tools/merge_guarded.py").read_text(encoding="utf-8")
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    adr = next((TEMPLATE / "docs/decisions").glob("0021-*.md")).read_text(encoding="utf-8")
    for name, text in (("guard", guard), ("github.md", github), ("ADR 0021", adr)):
        assert "source consistency check" in text.lower(), name
        assert "guard code: equal" not in text and "compares its own code" not in text, name
    assert "the fresh checkout of the trusted commit and `-I` are what keep a pull request's code out" in github


# ---------------------------------------------------------------- the merge-guard recipe

RECIPE_MARK = "# merge-guard recipe:"
FAKE_GIT = r"""#!/bin/bash
echo "git $*" >> "$FAKE_LOG"
case "$1" in
  fetch) exit 0 ;;
  rev-parse) echo 1234567890abcdef1234567890abcdef12345678 ;;
  cat-file) [ "$FAKE_GUARD" = present ] && exit 0; echo "fatal: path does not exist" >&2; exit 128 ;;
  ls-tree)
    case "$FAKE_GUARD" in
      present) echo tools/merge_guarded.py ;;
      absent) ;;
      *) echo "fatal: not a tree object" >&2; exit 128 ;;
    esac ;;
  worktree)
    if [ "$2" = add ]; then
      [ -n "${FAKE_WORKTREE_FAIL:-}" ] && { echo "fatal: already exists" >&2; exit 128; }
      mkdir -p "${@: -2:1}/tools"
    else
      rm -rf "${@: -1}"
    fi ;;
esac
"""
FAKE_GH = r"""#!/bin/bash
echo "gh $*" >> "$FAKE_LOG"
case "$*" in
  "repo view --json nameWithOwner --jq .nameWithOwner") echo acme/widget ;;
  "repo view --json defaultBranchRef --jq .defaultBranchRef.name") echo main ;;
  "api --paginate repos/acme/widget/pulls/7/files --jq .[].filename")
    [ -n "${FAKE_FILES_FAIL:-}" ] && { echo "gh: Server Error (HTTP 502)" >&2; exit 1; }
    printf 'b.md
a.md
' ;;
  *) echo "fake gh: unexpected $*" >&2; exit 1 ;;
esac
"""
FAKE_PYTHON = r"""#!/bin/bash
echo "python3 $* (cwd $PWD)" >> "$FAKE_LOG"
cp "${@: -1}" "$FAKE_MANIFEST"
exit "${FAKE_GUARD_RC:-0}"
"""


def _recipe(project: Path) -> str:
    text = (project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
    found = [b for b in blocks if b.startswith(RECIPE_MARK)]
    assert len(found) == 1, "references/github.md must hold exactly one merge-guard recipe block"
    return found[0]


def _run_recipe(project: Path, tmp_path: Path, **env: str):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("git", FAKE_GIT), ("gh", FAKE_GH), ("python3", FAKE_PYTHON)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    script = tmp_path / "recipe.sh"
    script.write_text(_recipe(project))
    log, manifest = tmp_path / "log", tmp_path / "manifest"
    run_env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_LOG": str(log),
               "FAKE_MANIFEST": str(manifest), "PR": "7", "HEAD_SHA": "0123456789abcdef0123456789abcdef01234567",
               "FAKE_GUARD": "present", "TMPDIR": str(tmp_path / "tmp"), **env}
    (tmp_path / "tmp").mkdir()
    r = subprocess.run(["bash", str(script)], cwd=tmp_path, env=run_env, capture_output=True, text=True, timeout=60)
    calls = log.read_text().splitlines() if log.exists() else []
    return r, calls, manifest


def _guard_runs(calls: list[str]) -> list[str]:
    return [c for c in calls if c.startswith("python3 ")]


@pytest.mark.parametrize("rc", [0, 2, 3])
def test_the_recipe_keeps_the_guard_exit_code_and_cleans_up(agent_project, tmp_path, rc):
    r, calls, manifest = _run_recipe(agent_project, tmp_path, FAKE_GUARD_RC=str(rc))
    assert r.returncode == rc, r.stderr
    [run] = _guard_runs(calls)
    assert run.startswith("python3 -I -B tools/merge_guarded.py 7 0123456789abcdef0123456789abcdef01234567 ")
    private = run.split(" (cwd ")[1].rstrip(")")
    assert private.startswith(str(tmp_path / "tmp")) and private.endswith("/tree"), run
    assert manifest.read_text() == "a.md\nb.md\n"
    assert any(c.startswith("git worktree remove --force ") for c in calls), calls
    assert list((tmp_path / "tmp").iterdir()) == [], "the private folder must be removed"


def test_the_recipe_passes_the_grant_flag_only_when_asked(agent_project, tmp_path):
    r, calls, _ = _run_recipe(agent_project, tmp_path, OWNER_GRANTED="1")
    assert r.returncode == 0, r.stderr
    assert _guard_runs(calls)[0].startswith("python3 -I -B tools/merge_guarded.py --owner-granted 7 ")


@pytest.mark.parametrize("failure", [{"FAKE_WORKTREE_FAIL": "1"}, {"FAKE_FILES_FAIL": "1"}], ids=["worktree", "files"])
def test_a_setup_failure_stops_before_the_guard(agent_project, tmp_path, failure):
    r, calls, _ = _run_recipe(agent_project, tmp_path, **failure)
    assert r.returncode != 0
    assert _guard_runs(calls) == [], "the guard must not run after a failed setup"
    assert list((tmp_path / "tmp").iterdir()) == []


def test_the_recipe_tells_an_absent_guard_from_a_failed_lookup(agent_project, tmp_path):
    (tmp_path / "a").mkdir()
    absent, calls, _ = _run_recipe(agent_project, tmp_path / "a", FAKE_GUARD="absent")
    assert absent.returncode == 4 and "NO-GUARD" in absent.stderr, absent.stderr
    assert _guard_runs(calls) == []
    (tmp_path / "b").mkdir()
    failed, calls, _ = _run_recipe(agent_project, tmp_path / "b", FAKE_GUARD="broken")
    assert failed.returncode == 1 and "cannot look up" in failed.stderr, failed.stderr
    assert _guard_runs(calls) == []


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
