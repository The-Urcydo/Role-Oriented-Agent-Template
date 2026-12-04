"""Tests for `.github/scripts/merge_guarded.sh`.

Each test runs the real script against a fake `gh` and a fake `git` placed first on `PATH`.
The fakes answer from a scenario file and record every call, so no test contacts GitHub and
no test can merge anything. A refusal test also asserts that the merge call was never made.

The script lives outside `template/`: it guards this repository's merges only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / ".github/scripts/merge_guarded.sh"
REVIEW_TIER_TOOL = ROOT / "template/tools/review_tier.py"
REPO = "nguyenquocduyloc/workcharter"
HEAD = "0123456789abcdef0123456789abcdef01234567"
MERGE = "fedcba9876543210fedcba9876543210fedcba98"
OTHER = "9999999999999999999999999999999999999999"
TRUSTED_MAIN = "1234567890abcdef1234567890abcdef12345678"
BRANCH = "chore/example"
POLICY_PATH = "docs/decisions/0017-agent-review-replaces-owner-approval.md"
OLD_POLICY_PATH = "docs/decisions/0015-delegate-merges-under-a-guard.md"
DECISION_BLOB = "blob 5865815db4d54b1d32cddbab4df4aaa7872ce860"
POLICY_TREE_ROW = f"100644 {DECISION_BLOB}\t{POLICY_PATH}"
OLD_POLICY_TREE_ROW = f"100644 {DECISION_BLOB}\t{OLD_POLICY_PATH}"
SENSITIVE_PATHS = (ROOT / ".github/sensitive-paths.txt").read_text(encoding="utf-8")

GIT_FETCH = ("fetch", "--quiet", "origin", "main")
GIT_RESOLVE_MAIN = ("rev-parse", "--verify", "refs/remotes/origin/main^{commit}")
GIT_LIST_DECISIONS = ("ls-tree", "-z", "--full-tree", TRUSTED_MAIN, "--", "docs/decisions/")
GIT_SHOW_SENSITIVE = ("show", f"{TRUSTED_MAIN}:.github/sensitive-paths.txt")
GIT_READ_SEQUENCE = (GIT_FETCH, GIT_RESOLVE_MAIN, GIT_LIST_DECISIONS, GIT_SHOW_SENSITIVE)

FAKE_GH = r'''
import json
import os
import sys
from pathlib import Path

scenario_dir = Path(os.environ["FAKE_GH_DIR"])
argv = sys.argv[1:]
with (scenario_dir / "calls.jsonl").open("a") as log:
    log.write(json.dumps(argv) + "\n")

url = next((a for a in argv if a.startswith("repos/")), "")
scenario = json.loads((scenario_dir / "scenario.json").read_text())
route = next((r for r in scenario["routes"] if r["match"] in url), None)
if route is None:
    print(f"fake gh: no route for {url}", file=sys.stderr)
    sys.exit(1)

state_path = scenario_dir / "state.json"
state = json.loads(state_path.read_text()) if state_path.exists() else {}
key = route["match"]
index = state.get(key, 0)
state[key] = index + 1
state_path.write_text(json.dumps(state))

item = route["responses"][min(index, len(route["responses"]) - 1)]
if isinstance(item, dict) and "__fail__" in item:
    print(item["__fail__"], file=sys.stderr)
    sys.exit(1)
if isinstance(item, dict) and "__status__" in item:
    print(item.get("__body__", ""), file=sys.stderr)
    sys.exit(item["__status__"])
if isinstance(item, dict) and "__raw__" in item:
    print(item["__raw__"])
    sys.exit(0)
if "--paginate" in argv:
    for page in item:
        print(json.dumps(page))
else:
    print(json.dumps(item))
'''

FAKE_GIT = r'''
import json
import os
import sys
from pathlib import Path

scenario_dir = Path(os.environ["FAKE_GIT_DIR"])
argv = sys.argv[1:]
with (scenario_dir / "git-calls.jsonl").open("a") as log:
    log.write(json.dumps(argv) + "\n")

scenario = json.loads((scenario_dir / "scenario.json").read_text())
route = next((r for r in scenario["git_routes"] if r["argv"] == argv), None)
if route is None:
    print(f"fake git: unexpected arguments {argv!r}", file=sys.stderr)
    sys.exit(1)
sys.stdout.buffer.write(route["stdout"].encode("utf-8"))
if route["error"] is not None:
    print(route["error"], file=sys.stderr)
    sys.exit(1)
'''

WRITE_FLAGS = ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input")


def has_write_flag(call: list[str]) -> bool:
    """True if a `gh` argv could mutate, in any spelling gh accepts."""
    if not call or call[0] != "api":
        return True  # `gh pr merge`, `gh pr review`, and anything else outside `gh api`
    for token in call:
        for flag in WRITE_FLAGS:
            if token == flag or token.startswith(flag + "="):
                return True
        if token.startswith(("-X", "-f", "-F")) and token not in ("-X", "-f", "-F"):
            return True
    return False


@dataclass
class Result:
    code: int
    out: str
    err: str
    calls: list[list[str]]
    git_calls: tuple[tuple[str, ...], ...]

    @property
    def writes(self) -> list[list[str]]:
        return [call for call in self.calls if has_write_flag(call)]

    @property
    def merge_calls(self) -> list[list[str]]:
        return [c for c in self.writes if any(a.endswith("/merge") for a in c)]

    @property
    def urls(self) -> list[str]:
        return [next((a for a in c if a.startswith("repos/")), "") for c in self.calls]


def head(sha: str = HEAD, ref: str = BRANCH, repo: str = REPO) -> dict:
    return {"sha": sha, "ref": ref, "label": f"nguyenquocduyloc:{ref}", "repo": {"full_name": repo}}


def pull_request(**over) -> dict:
    value = {
        "number": 7,
        "state": "open",
        "draft": False,
        "title": "chore: example",
        "base": {"ref": "main"},
        "head": head(),
        "mergeable_state": "clean",
    }
    value.update(over)
    return value


def check_run(name: str = "ci-gate", status: str = "completed", conclusion: str | None = "success",
              run_id: int = 1, app: int = 15368) -> dict:
    return {"name": name, "status": status, "conclusion": conclusion, "id": run_id, "app": {"id": app}}


def check_page(checks) -> dict:
    return {"total_count": len(checks), "check_runs": list(checks)}


def changed_file(name: str = "README.md", additions: int = 1, deletions: int = 0,
                 status: str = "modified", previous_filename: str | None = None) -> dict:
    value = {"filename": name, "additions": additions, "deletions": deletions, "status": status}
    if previous_filename is not None:
        value["previous_filename"] = previous_filename
    return value


def agent_review(state: str = "success", description: str = "tier=2 reviewer=anthropic/claude-opus-4.5",
                 status_id: int = 1, context: str = "agent-review") -> dict:
    return {"id": status_id, "context": context, "state": state, "description": description}


def status_page(statuses) -> dict:
    statuses = list(statuses)
    return {"state": statuses[-1]["state"] if statuses else "pending", "statuses": statuses}


def build_scenario(*, prs=None, files=("README.md",), file_objects=None, checks=None, statuses=None,
                   merge=None, commit=None, main_checks=None, branch_exists=False,
                   branch_error: str | None = None,
                   trusted_tree_rows: tuple[str, ...] = (POLICY_TREE_ROW,),
                   git_failures: dict[tuple[str, ...], str] | None = None,
                   sensitive_paths: str | None = None) -> dict:
    """Build fake responses. Give native tree rows without NULs and key Git failures by exact argv.
    `sensitive_paths` replaces the list the guard reads from trusted main (default: this repository's own)."""
    prs = list(prs) if prs is not None else [pull_request()]
    checks = list(checks) if checks is not None else [check_run()]
    statuses = list(statuses) if statuses is not None else [agent_review()]
    main_checks = list(main_checks) if main_checks is not None else [check_run()]
    merge = merge if merge is not None else {"merged": True, "sha": MERGE}
    commit = commit if commit is not None else {"parents": [{"sha": HEAD}, {"sha": "1" * 40}]}
    if file_objects is None:
        file_objects = [changed_file(name=name) for name in files]
    if branch_exists:
        branch = [{}]
    elif branch_error is not None:
        branch = [{"__status__": 1, "__body__": branch_error}]
    else:
        branch = [{"__status__": 404, "__body__": "gh: Not Found (HTTP 404)"}]
    git_stdout = {
        GIT_FETCH: "",
        GIT_RESOLVE_MAIN: f"{TRUSTED_MAIN}\n",
        GIT_LIST_DECISIONS: "".join(f"{row}\0" for row in trusted_tree_rows),
        GIT_SHOW_SENSITIVE: SENSITIVE_PATHS if sensitive_paths is None else sensitive_paths,
    }
    git_errors = git_failures or {}
    return {
        "git_routes": [
            {"argv": argv, "stdout": stdout, "error": git_errors.get(argv)}
            for argv, stdout in git_stdout.items()
        ],
        "routes": [
            {"match": "pulls/7/files", "responses": [[file_objects]]},
            {"match": "pulls/7/merge", "responses": [merge]},
            {"match": f"commits/{HEAD}/check-runs", "responses": [[check_page(checks)]]},
            {"match": f"commits/{HEAD}/status", "responses": [status_page(statuses)]},
            {"match": f"commits/{MERGE}/check-runs", "responses": [[check_page(main_checks)]]},
            {"match": f"commits/{MERGE}", "responses": [commit]},
            {"match": "git/ref/heads/", "responses": branch},
            {"match": "pulls/7", "responses": prs},
        ],
    }


def route(scenario: dict, match: str) -> dict:
    return next(r for r in scenario["routes"] if r["match"] == match)


def run_guard(tmp_path: Path, scenario: dict | None = None, *, args=None,
              files=("README.md",), head_sha: str = HEAD, env_overrides: dict | None = None,
              guard: Path = GUARD) -> Result:
    scenario = scenario if scenario is not None else build_scenario()
    bin_dir = tmp_path / "bin"
    scenario_dir = tmp_path / "scenario"
    bin_dir.mkdir(parents=True)
    scenario_dir.mkdir(parents=True)

    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\n{FAKE_GH}")
    gh.chmod(0o755)
    git = bin_dir / "git"
    git.write_text(f"#!{sys.executable}\n{FAKE_GIT}")
    git.chmod(0o755)

    (scenario_dir / "scenario.json").write_text(json.dumps(scenario))

    if args is None:
        reviewed = tmp_path / "reviewed-files.txt"
        reviewed.write_text("".join(f"{name}\n" for name in files))
        args = ["7", head_sha, str(reviewed)]

    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_GH_DIR": str(scenario_dir),
        "FAKE_GIT_DIR": str(scenario_dir),
        "MERGEABLE_POLLS": "2",
        "MERGEABLE_SLEEP": "0",
        "MAIN_CI_POLLS": "2",
        "MAIN_CI_SLEEP": "0",
        "BRANCH_DELETE_POLLS": "2",
        "BRANCH_DELETE_SLEEP": "0",
        **(env_overrides or {}),
    }
    proc = subprocess.run([str(guard), *args], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=60)
    log = scenario_dir / "calls.jsonl"
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    git_log = scenario_dir / "git-calls.jsonl"
    git_calls = (
        tuple(tuple(json.loads(line)) for line in git_log.read_text().splitlines())
        if git_log.exists() else ()
    )
    return Result(proc.returncode, proc.stdout, proc.stderr, calls, git_calls)


def assert_refused(result: Result, needle: str) -> None:
    assert result.code == 2, f"exit {result.code}\nstdout:\n{result.out}\nstderr:\n{result.err}"
    assert "REFUSE:" in result.err
    assert needle in result.err, result.err
    assert result.writes == [], result.writes


# ---------------------------------------------------------------- the happy path

def test_a_reviewed_pr_merges(tmp_path):
    # A nested lookalike and a filename with an embedded row are each irrelevant tree entries.
    tree_rows = (
        f"100644 {DECISION_BLOB}\tdocs/decisions/nested/{Path(POLICY_PATH).name}",
        OLD_POLICY_TREE_ROW,
        POLICY_TREE_ROW,
        f"100644 {DECISION_BLOB}\tdocs/decisions/unrelated\n{POLICY_TREE_ROW}",
    )
    result = run_guard(tmp_path, build_scenario(trusted_tree_rows=tree_rows))

    assert result.code == 0, result.err
    assert "DONE: #7 merged" in result.out
    [call] = result.writes
    assert call[:4] == ["api", "-X", "PUT", f"repos/{REPO}/pulls/7/merge"], call
    assert "merge_method=merge" in call
    assert f"sha={HEAD}" in call
    message = next(a for a in call if a.startswith("commit_message=")).split("=", 1)[1]
    assert message == "chore: example\n\nDelegated-under: ADR-0017", message
    assert not message.startswith("Merge pull request"), "GitHub would duplicate the title line"
    title_line = next(a for a in call if a.startswith("commit_title=")).split("=", 1)[1]
    assert title_line == "Merge pull request #7 from nguyenquocduyloc/chore/example"
    assert f"repos/{REPO}/commits/{HEAD}/status?per_page=100" in result.urls
    assert f"repos/{REPO}/commits/{MERGE}/check-runs" in result.urls
    assert f"repos/{REPO}/git/ref/heads/{BRANCH}" in result.urls
    assert result.git_calls == GIT_READ_SEQUENCE


def test_the_script_is_executable_and_parses(tmp_path):
    assert os.access(GUARD, os.X_OK)
    parsed = subprocess.run(["bash", "-n", str(GUARD)], capture_output=True, text=True)
    assert parsed.returncode == 0, parsed.stderr


def test_the_policy_record_is_read_from_origin_main(tmp_path):
    result = run_guard(tmp_path, build_scenario())
    assert result.code == 0, result.err
    assert result.git_calls == GIT_READ_SEQUENCE


def test_the_sensitive_path_config_lists_the_required_prefixes():
    prefixes = {line.split("#", 1)[0].strip() for line in SENSITIVE_PATHS.splitlines()}
    for required in ("AGENTS.md", "CLAUDE.md", "template/AGENTS.md.jinja", "template/agents/",
                     "template/**/AGENTS.md", ".github/", "copier.yml", "template/tools/",
                     "docs/decisions/", "tests/", "requirements-dev.txt", "pytest.ini"):
        assert required in prefixes, f"{required} is missing from .github/sensitive-paths.txt"


# ---------------------------------------------------------------- trusted policy snapshot

@pytest.fixture
def guard_in_stale_checkout(tmp_path):
    script = tmp_path / GUARD.relative_to(ROOT)
    script.parent.mkdir(parents=True)
    shutil.copy2(GUARD, script)
    local_decision = tmp_path / OLD_POLICY_PATH
    local_decision.parent.mkdir(parents=True)
    local_decision.write_text("# Stale guarded merge decision\n")
    (tmp_path / ".github/CODEOWNERS").write_text("* @local-owner\n")
    return script


def test_the_policy_record_is_selected_from_trusted_main(tmp_path, guard_in_stale_checkout):
    scenario = build_scenario(trusted_tree_rows=(OLD_POLICY_TREE_ROW, POLICY_TREE_ROW))
    result = run_guard(tmp_path, scenario, guard=guard_in_stale_checkout)

    assert result.code == 0, result.err
    assert "DONE: #7 merged" in result.out
    [call] = result.writes
    message = next(a for a in call if a.startswith("commit_message=")).split("=", 1)[1]
    assert message == "chore: example\n\nDelegated-under: ADR-0017", message
    assert result.git_calls == GIT_READ_SEQUENCE


@pytest.mark.parametrize(("tree_rows", "diagnostic"), [
    pytest.param((OLD_POLICY_TREE_ROW,), "found 0", id="old-record-only"),
    pytest.param((), "found 0", id="empty"),
    pytest.param((POLICY_TREE_ROW,
                  f"100644 {DECISION_BLOB}\tdocs/decisions/0021-agent-review-replaces-owner-approval.md"),
                 "found 2", id="ambiguous"),
    pytest.param((f"120000 {DECISION_BLOB}\t{POLICY_PATH}",),
                 "must be a regular file", id="symlink"),
])
def test_trusted_tree_requires_one_regular_policy_record(tmp_path, guard_in_stale_checkout,
                                                         tree_rows, diagnostic):
    scenario = build_scenario(trusted_tree_rows=tree_rows)
    result = run_guard(tmp_path, scenario, guard=guard_in_stale_checkout)

    assert_refused(result, diagnostic)
    assert "agent-review merge-policy decision in docs/decisions/ from origin/main" in result.err, result.err
    assert result.git_calls == GIT_READ_SEQUENCE[:3]


@pytest.mark.parametrize(("failed_command", "diagnostic"), [
    pytest.param(GIT_FETCH, "cannot fetch origin/main", id="fetch"),
    pytest.param(GIT_RESOLVE_MAIN, "cannot resolve origin/main to a commit", id="resolve"),
    pytest.param(GIT_LIST_DECISIONS, "cannot read docs/decisions/ from origin/main", id="tree"),
    pytest.param(GIT_SHOW_SENSITIVE, "cannot read .github/sensitive-paths.txt from origin/main",
                 id="sensitive-paths"),
])
def test_a_failed_trusted_policy_read_exits_1(tmp_path, failed_command, diagnostic):
    # A failed read can emit valid-looking stdout, including a complete decision tree row.
    scenario = build_scenario(trusted_tree_rows=(POLICY_TREE_ROW,),
                              git_failures={failed_command: "simulated Git read error"})
    result = run_guard(tmp_path, scenario)

    assert result.code == 1, (result.code, result.err)
    assert f"ERROR: {diagnostic}" in result.err, result.err
    assert result.writes == [], result.writes
    assert result.git_calls == GIT_READ_SEQUENCE[:GIT_READ_SEQUENCE.index(failed_command) + 1]


# ---------------------------------------------------------------- PR state

def test_a_closed_pr_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pull_request(state="closed")])),
                   "the PR is not open")


def test_a_draft_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pull_request(draft=True)])),
                   "the PR is a draft")


def test_a_fork_is_refused(tmp_path):
    pr = pull_request(head=head(repo="someone/fork"))
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pr])), "not a branch of")


def test_a_base_other_than_main_is_refused(tmp_path):
    pr = pull_request(base={"ref": "develop"})
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pr])), "the base is develop, not main")


def test_a_moved_head_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pull_request(head=head(sha=OTHER))])),
                   "not the reviewed")


# ---------------------------------------------------------------- the reviewed file list

def test_an_extra_live_file_is_refused(tmp_path):
    scenario = build_scenario(files=("README.md", "AGENTS.md"))
    assert_refused(run_guard(tmp_path, scenario, files=("README.md",)),
                   "the changed-file list differs from the reviewed list")


def test_a_missing_live_file_is_refused(tmp_path):
    scenario = build_scenario(files=("README.md",))
    assert_refused(run_guard(tmp_path, scenario, files=("README.md", "AGENTS.md")),
                   "the changed-file list differs from the reviewed list")


def test_the_reviewed_file_order_does_not_matter(tmp_path):
    scenario = build_scenario(files=("README.md", "AGENTS.md"))
    result = run_guard(tmp_path, scenario, files=("AGENTS.md", "README.md"))
    assert result.code == 0, result.err
    assert len(result.merge_calls) == 1


def test_a_pr_at_the_file_list_cap_is_refused(tmp_path):
    capped = tuple(f"file-{number:04d}.txt" for number in range(3000))
    result = run_guard(tmp_path, build_scenario(files=capped), files=capped)
    assert_refused(result, "3000 or more files")


@pytest.mark.parametrize("name", ["README.md\nEXTRA.md", "README.md\rEXTRA.md"])
def test_a_file_name_with_a_line_break_is_refused(tmp_path, name):
    # One live name can print as two reviewed lines; without the refusal the diff would match and merge.
    scenario = build_scenario(files=(name,))
    assert_refused(run_guard(tmp_path, scenario, files=("README.md", "EXTRA.md")),
                   "contains a newline")


# ---------------------------------------------------------------- check runs

def test_a_pending_check_is_refused(tmp_path):
    checks = [check_run(status="in_progress", conclusion=None)]
    assert_refused(run_guard(tmp_path, build_scenario(checks=checks)),
                   "the latest run of a check is not completed green")


def test_a_failed_check_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(checks=[check_run(conclusion="failure")])),
                   "the latest run of a check is not completed green")


def test_a_failed_non_required_check_is_refused(tmp_path):
    checks = [check_run(), check_run(name="optional", conclusion="failure", run_id=2)]
    assert_refused(run_guard(tmp_path, build_scenario(checks=checks)),
                   "the latest run of a check is not completed green")


def test_neutral_and_skipped_checks_merge(tmp_path):
    checks = [check_run(), check_run(name="optional", conclusion="neutral", run_id=2),
              check_run(name="docs", conclusion="skipped", run_id=3)]
    result = run_guard(tmp_path, build_scenario(checks=checks))
    assert result.code == 0, result.err


def test_an_older_failed_run_of_a_green_rerun_is_ignored(tmp_path):
    checks = [check_run(conclusion="failure", run_id=1), check_run(conclusion="success", run_id=2)]
    result = run_guard(tmp_path, build_scenario(checks=checks))
    assert result.code == 0, result.err


def test_a_newer_failed_rerun_of_a_green_check_is_refused(tmp_path):
    checks = [check_run(conclusion="success", run_id=1), check_run(conclusion="failure", run_id=2)]
    assert_refused(run_guard(tmp_path, build_scenario(checks=checks)),
                   "the latest run of a check is not completed green")


def test_a_missing_ci_gate_is_refused(tmp_path):
    checks = [check_run(name="template (3.14)")]
    assert_refused(run_guard(tmp_path, build_scenario(checks=checks)),
                   "ci-gate on the head is none")


def test_ci_gate_from_another_app_is_refused(tmp_path):
    checks = [check_run(app=999)]
    assert_refused(run_guard(tmp_path, build_scenario(checks=checks)),
                   "ci-gate on the head is none")


def test_a_neutral_ci_gate_is_refused(tmp_path):
    checks = [check_run(conclusion="neutral")]
    assert_refused(run_guard(tmp_path, build_scenario(checks=checks)),
                   "ci-gate on the head is completed neutral")


def test_paginated_checks_are_all_read(tmp_path):
    # The green check on page 1 is not enough: page 2 carries a failing check.
    scenario = build_scenario()
    route(scenario, f"commits/{HEAD}/check-runs")["responses"] = [[
        check_page([check_run()]),
        check_page([check_run(name="optional", conclusion="failure", run_id=2)]),
    ]]
    assert_refused(run_guard(tmp_path, scenario),
                   "the latest run of a check is not completed green")


# ---------------------------------------------------------------- agent-review status

def test_a_missing_agent_review_status_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(statuses=[])),
                   "the agent-review status on the head is missing, not success")


def test_a_failed_agent_review_status_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(statuses=[agent_review(state="failure")])),
                   "the agent-review status on the head is failure, not success")


def test_a_pending_agent_review_status_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(statuses=[agent_review(state="pending")])),
                   "the agent-review status on the head is pending, not success")


def test_another_context_does_not_count_as_agent_review(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(
        statuses=[agent_review(context="agent-review-copy")])),
        "the agent-review status on the head is missing, not success")


def test_an_empty_agent_review_description_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(statuses=[agent_review(description="")])),
                   "the agent-review status has no description")


def test_an_agent_review_description_without_a_tier_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(
        statuses=[agent_review(description="reviewer=anthropic/claude-opus-4.5")])),
        "does not name tier=0, tier=1 or tier=2")


@pytest.mark.parametrize("description", ["tier=10 reviewer=a/b", "tier=3 reviewer=a/b"])
def test_an_agent_review_description_with_an_unknown_tier_is_refused(tmp_path, description):
    assert_refused(run_guard(tmp_path, build_scenario(statuses=[agent_review(description=description)])),
                   "does not name tier=0, tier=1 or tier=2")


def test_an_agent_review_description_without_a_reviewer_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(
        statuses=[agent_review(description="tier=1")])),
        "does not name reviewer=<vendor>/<model>")


def test_the_newest_agent_review_status_wins(tmp_path):
    statuses = [agent_review(state="success", status_id=1),
                agent_review(state="failure", status_id=2)]
    assert_refused(run_guard(tmp_path, build_scenario(statuses=statuses)),
                   "the agent-review status on the head is failure, not success")


def test_a_later_green_agent_review_status_wins(tmp_path):
    statuses = [agent_review(state="failure", status_id=1),
                agent_review(state="success", status_id=2)]
    result = run_guard(tmp_path, build_scenario(statuses=statuses))
    assert result.code == 0, result.err


def test_the_agent_review_description_is_echoed(tmp_path):
    description = "tier=2 reviewer=anthropic/claude-opus-4.5"
    result = run_guard(tmp_path, build_scenario(statuses=[agent_review(description=description)]))
    assert result.code == 0, result.err
    assert f"agent-review: {description}" in result.out


def test_the_agent_review_is_read_on_the_exact_head(tmp_path):
    result = run_guard(tmp_path, build_scenario())
    assert result.code == 0, result.err
    assert f"repos/{REPO}/commits/{HEAD}/status?per_page=100" in result.urls
    assert f"repos/{REPO}/commits/{OTHER}/status" not in result.urls


# ---------------------------------------------------------------- review tier floor

def test_a_tier_below_the_floor_is_refused(tmp_path):
    scenario = build_scenario(
        file_objects=[changed_file(additions=100)],
        statuses=[agent_review(description="tier=0 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario),
                   "the agent-review tier 0 is below the computed floor 1")


def test_the_at_floor_tier_passes(tmp_path):
    scenario = build_scenario(
        file_objects=[changed_file(additions=100)],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    result = run_guard(tmp_path, scenario)
    assert result.code == 0, result.err
    assert "tier floor: 1 (100 changed lines, 0 sensitive file(s), 0 non-markdown file(s))" in result.out


def test_the_fifty_line_boundary_stays_tier_zero(tmp_path):
    scenario = build_scenario(
        file_objects=[changed_file(additions=50)],
        statuses=[agent_review(description="tier=0 reviewer=anthropic/claude-opus-4.5")],
    )
    result = run_guard(tmp_path, scenario)
    assert result.code == 0, result.err
    assert "tier floor: 0 (50 changed lines, 0 sensitive file(s), 0 non-markdown file(s))" in result.out


def test_a_non_markdown_file_floors_at_tier_one(tmp_path):
    scenario = build_scenario(
        files=("tools/check.py",),
        file_objects=[changed_file(name="tools/check.py")],
        statuses=[agent_review(description="tier=0 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario, files=("tools/check.py",)),
                   "the agent-review tier 0 is below the computed floor 1")


def test_a_non_markdown_file_at_tier_one_passes(tmp_path):
    scenario = build_scenario(
        files=("tools/check.py",),
        file_objects=[changed_file(name="tools/check.py")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    result = run_guard(tmp_path, scenario, files=("tools/check.py",))
    assert result.code == 0, result.err
    assert "tier floor: 1 (1 changed lines, 0 sensitive file(s), 1 non-markdown file(s))" in result.out


def test_the_three_hundred_line_boundary_stays_tier_one(tmp_path):
    scenario = build_scenario(
        file_objects=[changed_file(additions=300)],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    result = run_guard(tmp_path, scenario)
    assert result.code == 0, result.err
    assert "tier floor: 1 (300 changed lines, 0 sensitive file(s), 0 non-markdown file(s))" in result.out


def test_more_than_three_hundred_lines_forces_tier_two(tmp_path):
    scenario = build_scenario(
        file_objects=[changed_file(additions=301)],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario),
                   "the agent-review tier 1 is below the computed floor 2")


def test_a_sensitive_path_forces_tier_two(tmp_path):
    scenario = build_scenario(
        files=("AGENTS.md",),
        file_objects=[changed_file(name="AGENTS.md")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario, files=("AGENTS.md",)),
                   "the agent-review tier 1 is below the computed floor 2")


def test_a_sensitive_path_at_tier_two_passes(tmp_path):
    scenario = build_scenario(
        files=("AGENTS.md",),
        file_objects=[changed_file(name="AGENTS.md")],
        statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")],
    )
    result = run_guard(tmp_path, scenario, files=("AGENTS.md",))
    assert result.code == 0, result.err
    assert "tier floor: 2 (1 changed lines, 1 sensitive file(s), 0 non-markdown file(s))" in result.out


def test_a_nested_template_agents_file_forces_tier_two(tmp_path):
    scenario = build_scenario(
        files=("template/docs/AGENTS.md",),
        file_objects=[changed_file(name="template/docs/AGENTS.md")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario, files=("template/docs/AGENTS.md",)),
                   "the agent-review tier 1 is below the computed floor 2")


def test_a_deleted_file_forces_tier_two(tmp_path):
    scenario = build_scenario(
        files=("README.md",),
        file_objects=[changed_file(status="removed", additions=0, deletions=10)],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario),
                   "the agent-review tier 1 is below the computed floor 2")


def test_a_rename_from_a_sensitive_path_forces_tier_two(tmp_path):
    scenario = build_scenario(
        files=("README.md",),
        file_objects=[changed_file(previous_filename="AGENTS.md")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
    )
    assert_refused(run_guard(tmp_path, scenario),
                   "the agent-review tier 1 is below the computed floor 2")


def _floor_line(result: Result) -> str:
    return next(line for line in result.out.splitlines() if line.startswith("tier floor:"))


def test_a_rename_is_a_deletion_plus_an_addition_and_forces_tier_two(tmp_path):
    # A pure rename has no changed lines and no sensitive path: only the rename itself raises the floor.
    renamed = changed_file(name="docs/guide.md", status="renamed", previous_filename="docs/old-guide.md",
                           additions=0, deletions=0)
    low = build_scenario(files=("docs/guide.md",), file_objects=[renamed],
                         statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")])
    assert_refused(run_guard(tmp_path / "low", low, files=("docs/guide.md",)),
                   "the agent-review tier 1 is below the computed floor 2")
    enough = build_scenario(files=("docs/guide.md",), file_objects=[renamed],
                            statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path / "enough", enough, files=("docs/guide.md",))
    assert result.code == 0, result.err
    assert "tier floor: 2 (0 changed lines, 1 sensitive file(s), 0 non-markdown file(s))" in result.out


def test_a_rename_from_python_to_markdown_is_not_tier_zero(tmp_path):
    # The new name is Markdown; the old one was not, so the file still counts as non-Markdown.
    renamed = changed_file(name="notes.md", status="renamed", previous_filename="tools/gen.py",
                           additions=0, deletions=0)
    scenario = build_scenario(files=("notes.md",), file_objects=[renamed],
                              statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path, scenario, files=("notes.md",))
    assert result.code == 0, result.err
    assert "1 non-markdown file(s)" in _floor_line(result), _floor_line(result)


def test_a_copy_from_a_non_markdown_file_floors_at_tier_one(tmp_path):
    # A copy is not a deletion, so only the old path's extension tells that this is not a Markdown-only change.
    copied = changed_file(name="notes.md", status="copied", previous_filename="tools/gen.py", additions=1)
    low = build_scenario(files=("notes.md",), file_objects=[copied],
                         statuses=[agent_review(description="tier=0 reviewer=anthropic/claude-opus-4.5")])
    assert_refused(run_guard(tmp_path / "low", low, files=("notes.md",)),
                   "the agent-review tier 0 is below the computed floor 1")
    enough = build_scenario(files=("notes.md",), file_objects=[copied],
                            statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")])
    result = run_guard(tmp_path / "enough", enough, files=("notes.md",))
    assert result.code == 0, result.err
    assert "tier floor: 1 (1 changed lines, 0 sensitive file(s), 1 non-markdown file(s))" in result.out


def test_a_double_star_pattern_crosses_a_newline_in_the_old_path(tmp_path):
    # `template/**/AGENTS.md` must still match when the old path has a newline in its directory part.
    # Only the new name is checked for a line break earlier, so the old name reaches the matcher.
    copied = changed_file(name="README.md", status="copied", previous_filename="template/a\nb/AGENTS.md")
    scenario = build_scenario(files=("README.md",), file_objects=[copied],
                              statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")])
    assert_refused(run_guard(tmp_path, scenario), "the agent-review tier 1 is below the computed floor 2")


def test_a_glob_pattern_ending_in_a_slash_is_a_prefix(tmp_path):
    scenario = build_scenario(
        files=("src/app/main.md",), file_objects=[changed_file(name="src/app/main.md")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
        sensitive_paths="# a glob that names directories\nsrc/*/\n",
    )
    assert_refused(run_guard(tmp_path, scenario, files=("src/app/main.md",)),
                   "the agent-review tier 1 is below the computed floor 2")


def test_a_glob_pattern_ending_in_a_slash_does_not_match_other_trees(tmp_path):
    scenario = build_scenario(
        files=("lib/app/main.md",), file_objects=[changed_file(name="lib/app/main.md")],
        statuses=[agent_review(description="tier=0 reviewer=anthropic/claude-opus-4.5")],
        sensitive_paths="src/*/\n",
    )
    result = run_guard(tmp_path, scenario, files=("lib/app/main.md",))
    assert result.code == 0, result.err
    assert "tier floor: 0 (1 changed lines, 0 sensitive file(s), 0 non-markdown file(s))" in result.out


def test_regex_metacharacters_in_a_pattern_are_literal(tmp_path):
    patterns = "src/*/gen+1.py\n"
    hit = build_scenario(
        files=("src/a/gen+1.py",), file_objects=[changed_file(name="src/a/gen+1.py")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
        sensitive_paths=patterns,
    )
    assert_refused(run_guard(tmp_path / "hit", hit, files=("src/a/gen+1.py",)),
                   "the agent-review tier 1 is below the computed floor 2")
    miss = build_scenario(
        files=("src/a/gennn1.py",), file_objects=[changed_file(name="src/a/gennn1.py")],
        statuses=[agent_review(description="tier=1 reviewer=anthropic/claude-opus-4.5")],
        sensitive_paths=patterns,
    )
    result = run_guard(tmp_path / "miss", miss, files=("src/a/gennn1.py",))
    assert result.code == 0, result.err
    assert "tier floor: 1 (1 changed lines, 0 sensitive file(s), 1 non-markdown file(s))" in result.out


# ---------------------------------------------------------------- the review-tier tool agrees with the guard

def _load_review_tier():
    """Import template/tools/review_tier.py by path: the template's tools are not on this suite's import path.

    The tool puts its own folder on `sys.path` and imports `_lib`. The template tree must stay free of bytecode
    (`test_template_has_no_stray_artifacts` runs in parallel with this suite), so nothing is written while it loads,
    and the path entry and the `_lib` module are removed again afterwards.
    """
    name = "review_tier_under_test"
    if name not in sys.modules:
        path_before = list(sys.path)
        had_lib = "_lib" in sys.modules
        write_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec = importlib.util.spec_from_file_location(name, REVIEW_TIER_TOOL)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module  # a dataclass looks its own module up while the class is built
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
        finally:
            sys.dont_write_bytecode = write_bytecode
            sys.path[:] = path_before
            if not had_lib:
                sys.modules.pop("_lib", None)
    return sys.modules[name]


def test_loading_the_review_tier_tool_leaves_no_bytecode_behind(tmp_path):
    # Run in a fresh interpreter that writes bytecode by default, so the check does not depend on this process's flags.
    template_tools = ROOT / "template" / "tools"
    probe = (
        "import sys, importlib.util\n"
        f"sys.path.insert(0, {str(Path(__file__).parent)!r})\n"
        "import test_merge_guard\n"
        "test_merge_guard._load_review_tier()\n"
        "assert '_lib' not in sys.modules, 'the tool left _lib imported'\n"
        f"assert {str(template_tools)!r} not in sys.path, 'the tool left its folder on sys.path'\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    before = sorted(template_tools.rglob("*.pyc")) + sorted(template_tools.rglob("__pycache__"))
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, env=env, cwd=tmp_path)
    after = sorted(template_tools.rglob("*.pyc")) + sorted(template_tools.rglob("__pycache__"))
    assert result.returncode == 0, result.stderr
    assert after == before, f"loading the tool wrote bytecode into the template tree: {sorted(set(after) - set(before))}"


# GitHub's file status -> the letter git prints. The guard reads GitHub's list, the tool reads git's.
_GIT_STATUS = {"added": "A", "modified": "M", "removed": "D", "renamed": "R", "copied": "C"}
EXTRA_SENSITIVE = "# extra patterns the repository list does not have\nsrc/*/\nvendor/**/gen+1.py\n"
PARITY_CASES = {
    "one small Markdown file": [changed_file("docs/note.md", 3)],
    "fifty lines of Markdown": [changed_file("docs/note.md", 30), changed_file("docs/b.md", 10, 10)],
    "fifty-one lines of Markdown": [changed_file("docs/note.md", 30), changed_file("docs/b.md", 10, 11)],
    "three hundred lines": [changed_file("docs/note.md", 150), changed_file("docs/b.md", 100, 50)],
    "three hundred and one lines": [changed_file("docs/note.md", 150), changed_file("docs/b.md", 100, 51)],
    "a short Python file": [changed_file("src/app.py", 1)],
    "a root sensitive file": [changed_file("AGENTS.md", 1)],
    "a sensitive prefix": [changed_file("template/agents/roles/x/ROLE.md", 1)],
    "a nested double-star pattern": [changed_file("template/docs/AGENTS.md", 1)],
    "the root of a double-star pattern is not matched": [changed_file("template/AGENTS.md", 1)],
    "a deleted Markdown file": [changed_file("docs/old.md", 0, 4, status="removed")],
    "a rename without edits": [changed_file("docs/new.md", 0, 0, status="renamed", previous_filename="docs/old.md")],
    "a rename from Python to Markdown": [
        changed_file("notes.md", 0, 0, status="renamed", previous_filename="tools/gen.py")],
    "a rename out of a sensitive path": [
        changed_file("docs/a.md", 2, 1, status="renamed", previous_filename="template/tools/a.md")],
    "a copy from Python to Markdown": [
        changed_file("notes.md", 1, 0, status="copied", previous_filename="tools/gen.py")],
    "a copy from a sensitive path": [
        changed_file("docs/a.md", 1, 0, status="copied", previous_filename=".github/workflows/test.yml")],
    "a copy from a path with a newline": [
        changed_file("README.md", 1, 0, status="copied", previous_filename="template/a\nb/AGENTS.md")],
    "a glob pattern that ends in a slash": [changed_file("src/app/main.md", 1)],
    "a glob pattern that ends in a slash, outside it": [changed_file("lib/app/main.md", 1)],
    "regex characters in a pattern are literal": [changed_file("vendor/x/gen+1.py", 1)],
    "regex characters are not operators": [changed_file("vendor/x/gennn1.py", 1)],
    "a mix": [changed_file("docs/a.md", 20), changed_file("README.md", 20), changed_file("src/x.py", 20)],
}


@pytest.mark.parametrize("name", sorted(PARITY_CASES))
@pytest.mark.parametrize("sensitive", [None, EXTRA_SENSITIVE], ids=["repo-list", "extra-patterns"])
def test_the_review_tier_tool_agrees_with_the_guard_floor(tmp_path, name, sensitive):
    # The guard (bash and jq) and the tool (Python) each compute the minimum tier from the same changed files and
    # the same sensitive list. They must never disagree: a tool that says Tier 0 while the guard refuses Tier 1 sends
    # the orchestrator to a reviewer who then cannot merge, and the reverse lets a status below the floor through.
    tool = _load_review_tier()
    files = PARITY_CASES[name]
    patterns = SENSITIVE_PATHS + (sensitive or "")
    changes = [
        tool.Change(_GIT_STATUS[f["status"]], f["filename"], f.get("previous_filename"), f["additions"], f["deletions"])
        for f in files
    ]
    expected = tool.compute_tier(changes, tool.parse_patterns(patterns))["tier"]
    scenario = build_scenario(
        files=tuple(f["filename"] for f in files), file_objects=files, sensitive_paths=patterns,
        statuses=[agent_review(description="tier=2 reviewer=anthropic/claude-opus-4.5")],
    )
    result = run_guard(tmp_path, scenario, files=tuple(f["filename"] for f in files))
    assert result.code == 0, result.err
    line = next(l for l in result.out.splitlines() if l.startswith("tier floor:"))
    assert line.startswith(f"tier floor: {expected} ("), f"{name}: the tool says Tier {expected}, the guard says {line}"


def test_the_parity_cases_cover_every_tier():
    tool = _load_review_tier()
    tiers = {
        tool.compute_tier(
            [tool.Change(_GIT_STATUS[f["status"]], f["filename"], f.get("previous_filename"), f["additions"], f["deletions"])
             for f in files],
            tool.parse_patterns(SENSITIVE_PATHS + EXTRA_SENSITIVE),
        )["tier"]
        for files in PARITY_CASES.values()
    }
    assert tiers == {0, 1, 2}


# ---------------------------------------------------------------- mergeability

def test_mergeable_state_is_polled_until_clean(tmp_path):
    prs = [pull_request(mergeable_state="unknown"), pull_request(mergeable_state="clean")]
    result = run_guard(tmp_path, build_scenario(prs=prs))
    assert result.code == 0, result.err
    reads = [u for u in result.urls if u == f"repos/{REPO}/pulls/7"]
    assert len(reads) == 2, result.urls


def test_mergeable_state_that_stays_unknown_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pull_request(mergeable_state="unknown")])),
                   "mergeable_state is unknown, not clean")


def test_a_dirty_mergeable_state_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(prs=[pull_request(mergeable_state="dirty")])),
                   "mergeable_state is dirty, not clean")


# ---------------------------------------------------------------- the merge call and after it

def test_a_merge_refused_by_github_exits_2(tmp_path):
    merge = {"merged": False, "message": "Pull request is not mergeable"}
    result = run_guard(tmp_path, build_scenario(merge=merge))
    assert result.code == 2, (result.code, result.err)
    assert "GitHub did not merge: Pull request is not mergeable" in result.err
    assert len(result.merge_calls) == 1
    assert f"repos/{REPO}/commits/{MERGE}" not in result.urls


def test_a_merge_http_error_exits_1(tmp_path):
    merge = {"__status__": 422, "__body__": "not mergeable"}
    result = run_guard(tmp_path, build_scenario(merge=merge))
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: the merge call failed" in result.err


def test_an_unparseable_merge_response_exits_1(tmp_path):
    # HTTP 200 with a body that is not JSON: the merge may have happened, so this must not be exit 2.
    result = run_guard(tmp_path, build_scenario(merge={"__raw__": "<html>proxy error</html>"}))
    assert result.code == 1, (result.code, result.err)
    assert "cannot parse the merge response" in result.err


def test_a_merge_response_that_is_not_an_object_exits_1(tmp_path):
    # Valid JSON but not the documented merge object: its `merged` flag cannot be trusted.
    result = run_guard(tmp_path, build_scenario(merge={"__raw__": "[]"}))
    assert result.code == 1, (result.code, result.err)
    assert "cannot parse the merge response" in result.err


def test_a_merge_response_without_a_sha_exits_3(tmp_path):
    result = run_guard(tmp_path, build_scenario(merge={"merged": True}))
    assert result.code == 3, (result.code, result.err)
    assert "the merge response has no sha" in result.err


def test_a_one_parent_merge_exits_3(tmp_path):
    result = run_guard(tmp_path, build_scenario(commit={"parents": [{"sha": HEAD}]}))
    assert result.code == 3, (result.code, result.err)
    assert "parents, not 2" in result.err


def test_a_branch_left_behind_exits_3(tmp_path):
    result = run_guard(tmp_path, build_scenario(branch_exists=True))
    assert result.code == 3, (result.code, result.err)
    assert "still exists" in result.err


def test_an_unreadable_branch_ref_exits_3(tmp_path):
    # Only an explicit 404 means deleted; a 500 or 403 is not verification, even after polling.
    result = run_guard(tmp_path, build_scenario(branch_error="gh: Server Error (HTTP 500)"))
    assert result.code == 3, (result.code, result.err)
    assert "cannot verify the branch was deleted" in result.err
    probes = [u for u in result.urls if "git/ref/heads/" in u]
    assert len(probes) == 2, probes


def test_the_default_branch_poll_allows_for_async_deletion(tmp_path):
    # The harness sets BRANCH_DELETE_POLLS=2; the shipped default must also allow a retry.
    script = GUARD.read_text(encoding="utf-8")
    match = re.search(r'^BRANCH_DELETE_POLLS="\$\{BRANCH_DELETE_POLLS:-(\d+)\}"$', script, re.MULTILINE)
    assert match, "the default branch-delete poll count is missing"
    assert int(match.group(1)) >= 2, "one probe cannot tolerate GitHub's async branch deletion"


def test_a_slow_branch_deletion_is_polled(tmp_path):
    # GitHub deletes merged branches asynchronously: a first 200 then a 404 must not be a false failure.
    scenario = build_scenario()
    route(scenario, "git/ref/heads/")["responses"] = [
        {}, {"__status__": 404, "__body__": "gh: Not Found (HTTP 404)"}]
    result = run_guard(tmp_path, scenario)
    assert result.code == 0, result.err
    assert "branch deleted: chore/example" in result.out
    probes = [u for u in result.urls if "git/ref/heads/" in u]
    assert len(probes) == 2, probes


def test_a_branch_error_mentioning_404_is_not_treated_as_deleted(tmp_path):
    result = run_guard(tmp_path, build_scenario(
        branch_error="gh: Server Error (HTTP 500) while asking about HTTP 404"))
    assert result.code == 3, (result.code, result.err)
    assert "cannot verify the branch was deleted" in result.err


def test_a_404_line_with_trailing_space_is_not_treated_as_deleted(tmp_path):
    result = run_guard(tmp_path, build_scenario(
        branch_error="gh: Not Found (HTTP 404) "))
    assert result.code == 3, (result.code, result.err)
    assert "cannot verify the branch was deleted" in result.err


@pytest.mark.parametrize("ref, encoded", [
    ("feature/#42", "feature/%2342"),
    ("feature/100%", "feature/100%25"),
    ("feature/%23", "feature/%2523"),
])
def test_a_branch_name_is_encoded_in_the_ref_url(tmp_path, ref, encoded):
    pr = pull_request(head=head(ref=ref))
    result = run_guard(tmp_path, build_scenario(prs=[pr]))
    assert result.code == 0, result.err
    assert f"repos/{REPO}/git/ref/heads/{encoded}" in result.urls, result.urls


def test_failed_main_ci_exits_3(tmp_path):
    result = run_guard(tmp_path, build_scenario(main_checks=[check_run(conclusion="failure")]))
    assert result.code == 3, (result.code, result.err)
    assert "main ci-gate is completed failure" in result.err


def test_main_ci_from_another_app_does_not_mask_the_required_check(tmp_path):
    # The ruleset pins ci-gate to app 15368; a later green from another app is not that check.
    checks = [check_run(conclusion="failure", run_id=1, app=15368),
              check_run(conclusion="success", run_id=2, app=999)]
    result = run_guard(tmp_path, build_scenario(main_checks=checks))
    assert result.code == 3, (result.code, result.err)
    assert "main ci-gate is completed failure" in result.err


def test_main_ci_without_the_required_app_exits_3(tmp_path):
    result = run_guard(tmp_path, build_scenario(main_checks=[check_run(app=999)]))
    assert result.code == 3, (result.code, result.err)
    assert "main ci-gate: none" in result.out
    assert "did not finish green" in result.err


def test_main_ci_uses_the_latest_run_from_the_required_app(tmp_path):
    checks = [check_run(conclusion="success", run_id=1, app=15368),
              check_run(conclusion="failure", run_id=2, app=15368)]
    result = run_guard(tmp_path, build_scenario(main_checks=checks))
    assert result.code == 3, (result.code, result.err)
    assert "main ci-gate is completed failure" in result.err


def test_main_ci_that_never_finishes_exits_3(tmp_path):
    pending = check_run(status="in_progress", conclusion=None)
    result = run_guard(tmp_path, build_scenario(main_checks=[pending]))
    assert result.code == 3, (result.code, result.err)
    assert "did not finish green" in result.err


def test_main_ci_is_polled_until_green(tmp_path):
    pending = check_run(status="in_progress", conclusion=None)
    green = check_run()
    scenario = build_scenario()
    route(scenario, f"commits/{MERGE}/check-runs")["responses"] = [
        [check_page([pending])], [check_page([green])],
    ]
    result = run_guard(tmp_path, scenario)
    assert result.code == 0, result.err
    assert "main ci-gate: completed success" in result.out


# ---------------------------------------------------------------- arguments and reads

def test_usage_errors_exit_2(tmp_path):
    cases = ([], ["seven", HEAD, "/dev/null"], ["7", "abc", "/dev/null"],
             ["7", HEAD.upper(), "/dev/null"], ["7", HEAD, "/nonexistent/files.txt"])
    for index, args in enumerate(cases):
        result = run_guard(tmp_path / f"case-{index}", build_scenario(), args=args)
        assert result.code == 2, (args, result.code, result.err)
        assert "REFUSE:" in result.err
        assert result.writes == []


def test_a_bad_poll_setting_is_refused(tmp_path):
    result = run_guard(tmp_path, build_scenario(), env_overrides={"MERGEABLE_POLLS": "0"})
    assert result.code == 2, (result.code, result.err)
    assert "MERGEABLE_POLLS must be a positive integer" in result.err
    assert result.writes == []


def test_a_failed_pr_read_exits_1(tmp_path):
    prs = [{"__fail__": "HTTP 500: server error"}]
    result = run_guard(tmp_path, build_scenario(prs=prs))
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: cannot read PR #7" in result.err
    assert result.writes == []


def test_a_failed_file_read_exits_1(tmp_path):
    scenario = build_scenario()
    route(scenario, "pulls/7/files")["responses"] = [{"__fail__": "HTTP 502"}]
    result = run_guard(tmp_path, scenario)
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: cannot read the PR files" in result.err
    assert result.writes == []


def test_a_failed_check_read_exits_1(tmp_path):
    scenario = build_scenario()
    route(scenario, f"commits/{HEAD}/check-runs")["responses"] = [{"__fail__": "HTTP 502"}]
    result = run_guard(tmp_path, scenario)
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: cannot read the check runs" in result.err
    assert result.writes == []


def test_a_failed_status_read_exits_1(tmp_path):
    scenario = build_scenario()
    route(scenario, f"commits/{HEAD}/status")["responses"] = [{"__fail__": "HTTP 502"}]
    result = run_guard(tmp_path, scenario)
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: cannot read the commit statuses" in result.err
    assert result.writes == []


def test_the_guard_only_reads_and_merges(tmp_path):
    result = run_guard(tmp_path, build_scenario())
    assert result.code == 0, result.err
    assert len(result.writes) == 1, result.writes
    [merge] = result.writes
    assert merge[:4] == ["api", "-X", "PUT", f"repos/{REPO}/pulls/7/merge"], merge
    assert "merge_method=merge" in merge
    assert result.git_calls == GIT_READ_SEQUENCE
