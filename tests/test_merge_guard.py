"""Tests for `.github/scripts/merge_guarded.sh`.

Each test runs the real script against a fake `gh` and a fake `git` placed first on `PATH`.
The fakes answer from a scenario file and record every call, so no test contacts GitHub and
no test can merge anything. A refusal test also asserts that the merge call was never made.

The script lives outside `template/`: it guards this repository's merges only.
"""

from __future__ import annotations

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
REPO = "The-Urcydo/Role-Oriented-Agent-Template"
HEAD = "0123456789abcdef0123456789abcdef01234567"
MERGE = "fedcba9876543210fedcba9876543210fedcba98"
OTHER = "9999999999999999999999999999999999999999"
TRUSTED_MAIN = "1234567890abcdef1234567890abcdef12345678"
BRANCH = "chore/example"
CODEOWNERS = "# owners\n*   @nguyenquocduyloc   @NguyenLoc231\n"

GIT_FETCH = ("fetch", "--quiet", "origin", "main")
GIT_RESOLVE_MAIN = ("rev-parse", "--verify", "refs/remotes/origin/main^{commit}")
GIT_LIST_DECISIONS = ("ls-tree", "-z", "--full-tree", TRUSTED_MAIN, "--", "docs/decisions/")
GIT_SHOW_TRUSTED_CODEOWNERS = ("show", f"{TRUSTED_MAIN}:.github/CODEOWNERS")
GIT_READ_SEQUENCE = (GIT_FETCH, GIT_RESOLVE_MAIN, GIT_LIST_DECISIONS, GIT_SHOW_TRUSTED_CODEOWNERS)
DECISION_BLOB = "blob 5865815db4d54b1d32cddbab4df4aaa7872ce860"
LEGACY_GUARD_PATH = "docs/decisions/0011-delegate-merges-under-a-guard.md"
RENUMBERED_GUARD_PATH = "docs/decisions/0015-delegate-merges-under-a-guard.md"
LEGACY_GUARD_TREE_ROW = f"100644 {DECISION_BLOB}\t{LEGACY_GUARD_PATH}"
RENUMBERED_GUARD_TREE_ROW = f"100755 {DECISION_BLOB}\t{RENUMBERED_GUARD_PATH}"
PYTHON_TREE_ROW = f"100644 {DECISION_BLOB}\tdocs/decisions/0011-require-python-3-13.md"
STALE_POLICY_FILES = (LEGACY_GUARD_PATH, ".github/CODEOWNERS")

FAKE_GH = r'''
import json
import os
import sys
from pathlib import Path

scenario_dir = Path(os.environ["FAKE_GH_DIR"])
argv = sys.argv[1:]
with (scenario_dir / "calls.jsonl").open("a") as log:
    log.write(json.dumps(argv) + "\n")

url = next((a for a in argv if a.startswith("repos/") or a == "user"), "")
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
if "--jq" in argv and argv[argv.index("--jq") + 1] == ".login" and isinstance(item, dict):
    print(item.get("login", ""))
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


FAKE_DATE = r'''
import json
import os
import sys
from pathlib import Path

scenario_dir = Path(os.environ["FAKE_DATE_DIR"])
with (scenario_dir / "date-calls.log").open("a") as log:
    log.write(" ".join(sys.argv[1:]) + "\n")
scenario = json.loads((scenario_dir / "scenario.json").read_text())
print(scenario.get("date", "2026-11-19"))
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
    return {"sha": sha, "ref": ref, "label": f"The-Urcydo:{ref}", "repo": {"full_name": repo}}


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


def review(login: str = "NguyenLoc231", state: str = "APPROVED", sha: str = HEAD,
           at: str = "2026-11-18T10:00:00Z", review_id: int = 1) -> dict:
    return {"id": review_id, "user": {"login": login}, "state": state,
            "commit_id": sha, "submitted_at": at}


def check_run(name: str = "ci-gate", status: str = "completed", conclusion: str | None = "success",
              run_id: int = 1, app: int = 15368) -> dict:
    return {"name": name, "status": status, "conclusion": conclusion, "id": run_id, "app": {"id": app}}


def check_page(checks) -> dict:
    return {"total_count": len(checks), "check_runs": list(checks)}


def build_scenario(*, prs=None, files=("README.md",), reviews=None, checks=None, merge=None,
                   commit=None, main_checks=None, branch_exists=False,
                   branch_error: str | None = None, codeowners=CODEOWNERS,
                   user_login: str = "nguyenquocduyloc", user_error: str | None = None,
                   trusted_tree_rows: tuple[str, ...] = (LEGACY_GUARD_TREE_ROW,),
                   git_failures: dict[tuple[str, ...], str] | None = None) -> dict:
    """Build fake responses. Give native tree rows without NULs and key Git failures by exact argv."""
    prs = list(prs) if prs is not None else [pull_request()]
    reviews = list(reviews) if reviews is not None else [review()]
    checks = list(checks) if checks is not None else [check_run()]
    main_checks = list(main_checks) if main_checks is not None else [check_run()]
    merge = merge if merge is not None else {"merged": True, "sha": MERGE}
    commit = commit if commit is not None else {"parents": [{"sha": HEAD}, {"sha": "1" * 40}]}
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
        GIT_SHOW_TRUSTED_CODEOWNERS: codeowners,
    }
    git_errors = git_failures or {}
    return {
        "git_routes": [
            {"argv": argv, "stdout": stdout, "error": git_errors.get(argv)}
            for argv, stdout in git_stdout.items()
        ],
        "routes": [
            {"match": "user", "responses": [{"__fail__": user_error}] if user_error
                                          else [{"login": user_login}]},
            {"match": "pulls/7/files",
             "responses": [[[{"filename": name} for name in files]]]},
            {"match": "pulls/7/reviews", "responses": [[reviews]]},
            {"match": "pulls/7/merge", "responses": [merge]},
            {"match": f"commits/{HEAD}/check-runs", "responses": [[check_page(checks)]]},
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
              today: str = "2026-11-19", guard: Path = GUARD) -> Result:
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
    date_bin = bin_dir / "date"
    date_bin.write_text(f"#!{sys.executable}\n{FAKE_DATE}")
    date_bin.chmod(0o755)

    (scenario_dir / "scenario.json").write_text(json.dumps({**scenario, "date": today}))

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
        "FAKE_DATE_DIR": str(scenario_dir),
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

def test_a_clean_approved_pr_merges(tmp_path):
    # A nested lookalike and a filename with an embedded row are each irrelevant tree entries.
    tree_rows = (
        f"100644 {DECISION_BLOB}\tdocs/decisions/nested/{Path(LEGACY_GUARD_PATH).name}",
        LEGACY_GUARD_TREE_ROW,
        f"100644 {DECISION_BLOB}\tdocs/decisions/unrelated\n{LEGACY_GUARD_TREE_ROW}",
    )
    result = run_guard(tmp_path, build_scenario(trusted_tree_rows=tree_rows))

    assert result.code == 0, result.err
    assert "DONE: #7 merged" in result.out
    [call] = result.writes
    assert call[:4] == ["api", "-X", "PUT", f"repos/{REPO}/pulls/7/merge"], call
    assert "merge_method=merge" in call
    assert f"sha={HEAD}" in call
    message = next(a for a in call if a.startswith("commit_message=")).split("=", 1)[1]
    assert message == "chore: example\n\nDelegated-under: ADR-0011", message
    assert not message.startswith("Merge pull request"), "GitHub would duplicate the title line"
    title_line = next(a for a in call if a.startswith("commit_title=")).split("=", 1)[1]
    assert title_line == "Merge pull request #7 from The-Urcydo/chore/example"
    assert f"repos/{REPO}/commits/{MERGE}/check-runs" in result.urls
    assert f"repos/{REPO}/git/ref/heads/{BRANCH}" in result.urls
    assert result.git_calls == GIT_READ_SEQUENCE


def test_the_script_is_executable_and_parses(tmp_path):
    assert os.access(GUARD, os.X_OK)
    parsed = subprocess.run(["bash", "-n", str(GUARD)], capture_output=True, text=True)
    assert parsed.returncode == 0, parsed.stderr


def test_the_base_codeowners_is_read_from_origin_main(tmp_path):
    result = run_guard(tmp_path, build_scenario())
    assert result.code == 0, result.err
    assert result.git_calls == GIT_READ_SEQUENCE


# ---------------------------------------------------------------- trusted policy snapshot

@pytest.fixture
def guard_in_stale_checkout(tmp_path):
    script = tmp_path / GUARD.relative_to(ROOT)
    script.parent.mkdir(parents=True)
    shutil.copy2(GUARD, script)
    local_decision = tmp_path / LEGACY_GUARD_PATH
    local_decision.parent.mkdir(parents=True)
    local_decision.write_text("# Stale guarded merge decision\n")
    (tmp_path / ".github/CODEOWNERS").write_text("* @local-owner\n")
    return script


def test_the_renumbered_guard_is_selected_from_trusted_main(tmp_path, guard_in_stale_checkout):
    scenario = build_scenario(trusted_tree_rows=(PYTHON_TREE_ROW, RENUMBERED_GUARD_TREE_ROW),
                              files=STALE_POLICY_FILES)
    result = run_guard(tmp_path, scenario, files=STALE_POLICY_FILES, guard=guard_in_stale_checkout)

    assert result.code == 0, result.err
    assert "DONE: #7 merged" in result.out
    [call] = result.writes
    assert call[:4] == ["api", "-X", "PUT", f"repos/{REPO}/pulls/7/merge"], call
    assert "merge_method=merge" in call
    assert f"sha={HEAD}" in call
    message = next(a for a in call if a.startswith("commit_message=")).split("=", 1)[1]
    assert message == "chore: example\n\nDelegated-under: ADR-0015", message
    assert result.git_calls == GIT_READ_SEQUENCE


@pytest.mark.parametrize(("tree_rows", "diagnostic"), [
    pytest.param((PYTHON_TREE_ROW,), "found 0", id="python-only"),
    pytest.param((), "found 0", id="empty"),
    pytest.param((LEGACY_GUARD_TREE_ROW, RENUMBERED_GUARD_TREE_ROW), "found 2", id="ambiguous"),
    pytest.param((f"120000 {DECISION_BLOB}\t{RENUMBERED_GUARD_PATH}",),
                 "must be a regular file", id="symlink"),
])
def test_trusted_tree_requires_one_regular_guard_record(tmp_path, guard_in_stale_checkout,
                                                       tree_rows, diagnostic):
    scenario = build_scenario(trusted_tree_rows=tree_rows, files=STALE_POLICY_FILES)
    result = run_guard(tmp_path, scenario, files=STALE_POLICY_FILES, guard=guard_in_stale_checkout)

    assert_refused(result, diagnostic)
    assert "guarded-merge decision in docs/decisions/ from origin/main" in result.err, result.err
    assert result.git_calls == GIT_READ_SEQUENCE[:3]


@pytest.mark.parametrize(("failed_command", "diagnostic"), [
    pytest.param(GIT_FETCH, "cannot fetch origin/main", id="fetch"),
    pytest.param(GIT_RESOLVE_MAIN, "cannot resolve origin/main to a commit", id="resolve"),
    pytest.param(GIT_LIST_DECISIONS, "cannot read docs/decisions/ from origin/main", id="tree"),
    pytest.param(GIT_SHOW_TRUSTED_CODEOWNERS, "cannot read .github/CODEOWNERS from origin/main",
                 id="codeowners"),
])
def test_a_failed_trusted_policy_read_exits_1(tmp_path, failed_command, diagnostic):
    # A failed read can emit valid-looking stdout, including a complete decision tree row.
    scenario = build_scenario(trusted_tree_rows=(RENUMBERED_GUARD_TREE_ROW,),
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


# ---------------------------------------------------------------- approvals

def test_no_approval_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[])),
                   "no CODEOWNERS login has approved the latest commit")


def test_an_approval_of_an_older_commit_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[review(sha=OTHER)])),
                   "no CODEOWNERS login has approved the latest commit")


def test_a_non_owner_approval_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[review(login="visitor")])),
                   "no CODEOWNERS login has approved the latest commit")


def test_a_comment_after_an_approval_does_not_cancel_it(tmp_path):
    later = review(state="COMMENTED", at="2026-11-18T11:00:00Z")
    result = run_guard(tmp_path, build_scenario(reviews=[review(), later]))
    assert result.code == 0, result.err


def test_a_change_request_after_an_approval_cancels_it(tmp_path):
    later = review(state="CHANGES_REQUESTED", at="2026-11-18T11:00:00Z")
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[review(), later])),
                   "a CODEOWNERS login has a current change request")


def test_a_dismissal_after_an_approval_cancels_it(tmp_path):
    later = review(state="DISMISSED", at="2026-11-18T11:00:00Z")
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[review(), later])),
                   "no CODEOWNERS login has approved the latest commit")


def test_one_owner_blocking_another_owners_approval_cancels_it(tmp_path):
    blocking = review(login="nguyenquocduyloc", state="CHANGES_REQUESTED", at="2026-11-18T11:00:00Z")
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[review(), blocking])),
                   "a CODEOWNERS login has a current change request")


def test_a_change_request_before_another_owners_approval_still_cancels_it(tmp_path):
    blocking = review(login="nguyenquocduyloc", state="CHANGES_REQUESTED", at="2026-11-18T10:00:00Z")
    approving = review(login="NguyenLoc231", state="APPROVED", at="2026-11-18T11:00:00Z")
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[blocking, approving])),
                   "a CODEOWNERS login has a current change request")


def test_a_change_request_on_an_older_commit_still_blocks(tmp_path):
    # GitHub's merge box blocks a current change request whatever commit it names; so does the guard.
    older = review(login="nguyenquocduyloc", state="CHANGES_REQUESTED", sha=OTHER,
                   at="2026-11-18T11:00:00Z")
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[review(), older])),
                   "a CODEOWNERS login has a current change request")


def test_equal_review_timestamps_use_the_later_review_id(tmp_path):
    at = "2026-11-18T10:00:00Z"
    approved = review(state="APPROVED", at=at, review_id=1)
    changes = review(state="CHANGES_REQUESTED", at=at, review_id=2)
    # Input order puts the change request first; its higher review id says it is later anyway.
    assert_refused(run_guard(tmp_path, build_scenario(reviews=[changes, approved])),
                   "a CODEOWNERS login has a current change request")


def test_a_non_owner_change_request_does_not_cancel_an_owner_approval(tmp_path):
    # GitHub's own mergeability blocks a change request from anyone; the guard only judges owners and
    # leaves that part to mergeable_state (which a real blocked PR reports as "blocked").
    other = review(login="visitor", state="CHANGES_REQUESTED", at="2026-11-18T11:00:00Z")
    result = run_guard(tmp_path, build_scenario(reviews=[review(), other]))
    assert result.code == 0, result.err


def test_logins_match_without_case(tmp_path):
    result = run_guard(tmp_path, build_scenario(reviews=[review(login="nguyenloc231")]))
    assert result.code == 0, result.err


def test_codeowners_comments_blanks_duplicates_and_case_are_handled(tmp_path):
    text = "# owners\n\n* @NguyenQuocDuyLoc @nguyenquocduyloc @NguyenLoc231\n/AGENTS.md @NguyenLoc231\n"
    result = run_guard(tmp_path, build_scenario(codeowners=text,
                                               reviews=[review(login="nguyenloc231")]))
    assert result.code == 0, result.err


def test_codeowners_without_an_owner_is_refused(tmp_path):
    assert_refused(run_guard(tmp_path, build_scenario(codeowners="# nobody\n*")),
                   "CODEOWNERS names no owners")


# ---------------------------------------------------------------- self-approval

@pytest.mark.parametrize("runner", ["NguyenLoc231", "nguyenloc231", "NGUYENLOC231"])
def test_an_approval_by_the_running_credential_is_refused(tmp_path, runner):
    # The approver is NguyenLoc231; any case spelling of that login as the runner is self-approval.
    result = run_guard(tmp_path, build_scenario(user_login=runner))
    assert_refused(result, "self-approval is not allowed")
    assert f"running credential {runner.lower()} approved" in result.err


def test_the_other_owner_may_run_the_guard(tmp_path):
    result = run_guard(tmp_path, build_scenario(user_login="NguyenLoc231",
                                                reviews=[review(login="nguyenquocduyloc")]))
    assert result.code == 0, result.err
    assert "running login: nguyenloc231 (not an approver)" in result.out


@pytest.mark.parametrize("error", ["gh: Resource not accessible by integration (HTTP 403)",
                                   "gh: resource not accessible by integration"])
def test_an_app_token_is_allowed(tmp_path, error):
    result = run_guard(tmp_path, build_scenario(user_error=error))
    assert result.code == 0, result.err
    assert "running credential: app token" in result.out
    assert len(result.merge_calls) == 1


def test_any_other_user_read_error_refuses(tmp_path):
    result = run_guard(tmp_path, build_scenario(user_error="gh: Server Error (HTTP 500)"))
    assert result.code == 1, (result.code, result.err)
    assert "cannot read the running login" in result.err
    assert "HTTP 500" in result.err
    assert result.writes == []


def test_an_empty_running_login_refuses(tmp_path):
    result = run_guard(tmp_path, build_scenario(user_login=""))
    assert_refused(result, "the running credential has no login")


def test_a_dismissed_self_approval_does_not_count(tmp_path):
    # Only decisive reviews count: a self-approval that was dismissed cannot authorize the merge.
    reviews = [review(login="NguyenLoc231", state="APPROVED", review_id=1),
               review(login="NguyenLoc231", state="DISMISSED", at="2026-11-18T11:00:00Z", review_id=2),
               review(login="nguyenquocduyloc", state="APPROVED", at="2026-11-18T12:00:00Z", review_id=3)]
    result = run_guard(tmp_path, build_scenario(user_login="NguyenLoc231", reviews=reviews))
    assert result.code == 0, result.err


def test_the_running_login_is_read_before_merging(tmp_path):
    result = run_guard(tmp_path, build_scenario())
    assert ["api", "user", "--jq", ".login"] in result.calls, result.calls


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


# ---------------------------------------------------------------- checks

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


def test_paginated_files_are_all_read(tmp_path):
    scenario = build_scenario(files=("README.md", "AGENTS.md"))
    route(scenario, "pulls/7/files")["responses"] = [[
        [{"filename": "README.md"}], [{"filename": "AGENTS.md"}],
    ]]
    result = run_guard(tmp_path, scenario, files=("README.md", "AGENTS.md"))
    assert result.code == 0, result.err
    files_calls = [c for c in result.calls if any("pulls/7/files" in a for a in c)]
    assert files_calls and "--paginate" in files_calls[0]


def test_paginated_reviews_are_all_read(tmp_path):
    # The approval on page 1 is not enough: page 2 carries a later change request on the head.
    scenario = build_scenario()
    route(scenario, "pulls/7/reviews")["responses"] = [[
        [review()], [review(state="CHANGES_REQUESTED", at="2026-11-18T11:00:00Z")],
    ]]
    assert_refused(run_guard(tmp_path, scenario),
                   "a CODEOWNERS login has a current change request")


def test_paginated_checks_are_all_read(tmp_path):
    # The green check on page 1 is not enough: page 2 carries a failing check.
    scenario = build_scenario()
    route(scenario, f"commits/{HEAD}/check-runs")["responses"] = [[
        check_page([check_run()]),
        check_page([check_run(name="optional", conclusion="failure", run_id=2)]),
    ]]
    assert_refused(run_guard(tmp_path, scenario),
                   "the latest run of a check is not completed green")


# ---------------------------------------------------------------- end date

@pytest.mark.parametrize("day", ["2027-02-18", "2027-02-19", "2028-01-01"])
def test_the_guard_refuses_after_the_end_date(tmp_path, day):
    result = run_guard(tmp_path, build_scenario(), today=day)
    assert_refused(result, "the delegation ended 2027-02-17")


@pytest.mark.parametrize("day", ["2026-11-19", "2027-02-16", "2027-02-17"])
def test_the_guard_merges_on_or_before_the_end_date(tmp_path, day):
    result = run_guard(tmp_path, build_scenario(), today=day)
    assert result.code == 0, result.err
    assert len(result.merge_calls) == 1


def test_a_malformed_date_refuses(tmp_path):
    result = run_guard(tmp_path, build_scenario(), today="not-a-date")
    assert result.code == 1, (result.code, result.err)
    assert "cannot read today's date" in result.err
    assert result.writes == []


def test_an_exported_today_does_not_change_the_date(tmp_path):
    # The clock is only what `date` on PATH says; TODAY is no longer read by the guard.
    result = run_guard(tmp_path, build_scenario(), today="2027-02-18",
                       env_overrides={"TODAY": "2020-01-01"})
    assert_refused(result, "the delegation ended 2027-02-17")
    date_calls = (tmp_path / "scenario" / "date-calls.log").read_text()
    assert "-u +%F" in date_calls, date_calls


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


def test_a_failed_review_read_exits_1(tmp_path):
    scenario = build_scenario()
    route(scenario, "pulls/7/reviews")["responses"] = [{"__fail__": "HTTP 502"}]
    result = run_guard(tmp_path, scenario)
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: cannot read the reviews" in result.err
    assert result.writes == []


def test_a_failed_check_read_exits_1(tmp_path):
    scenario = build_scenario()
    route(scenario, f"commits/{HEAD}/check-runs")["responses"] = [{"__fail__": "HTTP 502"}]
    result = run_guard(tmp_path, scenario)
    assert result.code == 1, (result.code, result.err)
    assert "ERROR: cannot read the check runs" in result.err
    assert result.writes == []


def test_the_guard_only_reads_and_merges(tmp_path):
    result = run_guard(tmp_path, build_scenario())
    assert result.code == 0, result.err
    assert len(result.writes) == 1, result.writes
    [merge] = result.writes
    assert merge[:4] == ["api", "-X", "PUT", f"repos/{REPO}/pulls/7/merge"], merge
    assert "merge_method=merge" in merge
    assert result.git_calls == GIT_READ_SEQUENCE
