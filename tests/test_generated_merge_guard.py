"""Template-level tests for the merge guard that generated projects get: `template/tools/merge_guarded.py`.

The guard ships with the `github` module as a tool, and under policy `agent` rule 8 and `merge-work` route a merge
through it (ADR 0022). Its unit tests live in root-level `tool-tests/test_merge_guarded.py` and run inside a
generated project, like the other tool tests. This file checks what only the template can: the guard ships under both
merge policies and disappears with the `github` module; rule 8, `merge-work`, its GitHub reference (the bootstrap,
the merge-policy check and the merge-guard recipe, run against fake `gh` and real git) and the reviewer's manifest
and reconcile blocks route a merge through it only when the default branch has it; its required-check name matches
the shipped workflow and ruleset; and it computes the same tier floor as `review_tier.py` and this repository's own
bash guard (`.github/scripts/merge_guarded.sh`) on the same changed files.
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


def _anchor(text: str, pattern: str) -> None:
    """Assert a stable rule anchor while ignoring prose wrapping and rewording."""
    assert re.search(pattern, " ".join(text.split()), re.I), pattern


def _section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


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


def test_the_commands_row_says_what_the_guard_checks_and_what_it_does_not_grant(agent_project):
    commands = (agent_project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    row = next(line for line in commands.splitlines() if "`merge_guarded.py" in line)
    _anchor(row, r"not below the floor the guard computes from GitHub's file records")
    _anchor(row, r"head branches are kept after a merge \(when the token can read that setting\)")
    _anchor(row, r"from (?:a fresh checkout of the default branch's head|a fresh clone at the default-branch head)")
    _anchor(row, r"Running it grants no authority")
    _anchor(row, r"which the guard cannot check")
    _anchor(row, r"never made from the pull request's live file list")
    _anchor(row, r"(?:Run it only through|The only route is) (?:the )?merge-guard recipe in `agents/skills/merge-work/references/github\.md`")
    _anchor(row, r"taken from the default branch by its bootstrap")
    _anchor(row, r"whether a merge may happen is still decided by the merge procedure")
    _anchor(row, r"a binary file counts as 0 lines there")
    _anchor(row, r"this floor can be lower than the local `review_tier\.py` floor")
    _anchor(row, r"which the review procedure still requires separately")
    _anchor(row, r"the latest run of every check is success, neutral or skipped")
    _anchor(row, r"the GitHub Actions job `check` is success")
    assert "every check is green" not in row
    _anchor(row, r"a missing final line feed is also read")
    _anchor(row, r"2 refused, nothing merged \(also when GitHub answers `merged: false`\)")
    _anchor(row, r"1 a read or call failed, including the merge call itself")
    _anchor(row, r"After 1 from the merge call and after 3, read the PR before doing anything else")
    _anchor(row, r"never retry after 3")
    _anchor(row, r"3 the merge call went through but the outcome is uncertain")
    _anchor(row, r"based on the branch identified as the default at startup")
    assert "based on the default branch" not in row and "when the default branch is not" not in row
    _anchor(row, r"It reads `merge_policy` and the sensitive-path list from that branch's head, never from the PR")
    _anchor(row, r"a change of default during the run is not detected")
    _anchor(row, r"when that branch is not `main`")


def test_the_commands_page_introduction_claims_only_what_every_command_does(agent_project, owner_project):
    for project in (agent_project, owner_project):
        text = (project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
        intro = next(line for line in text.splitlines() if line.startswith("Run `python3 tools/<name>.py`"))
        _anchor(intro, r"unless the command's own row gives another invocation")
        _anchor(intro, r"(?:Exit 0 means success; any other exit means the command failed or refused, and its message says why|Exit 0 means success; all other exit codes are failures or refusals with an explanation)")
        _anchor(intro, r"Where a row documents its exit codes, that row gives their meaning")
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
    _anchor(row, r"the tier floor the guard computes from GitHub's file records")
    _anchor(row, r"can be lower than the local `review_tier\.py` floor \(a binary file\), which the review procedure still requires separately")
    _anchor(row, r"reviewed-files manifest")
    _anchor(row, r"from (?:a fresh checkout of the default branch's head|a fresh clone at the default-branch head)")
    _anchor(row, r"python3 -I -B")
    _anchor(row, r"its one write is a merge commit pinned to the reviewed head")
    _anchor(row, r"Running it grants no authority")
    _anchor(row, r"(?:`--owner-granted` only records a grant the caller already has|the `--owner-granted` flag records only a grant already held by its caller)")
    assert "the policy's tier floor" not in row
    assert "agents/skills/merge-work/references/github.md" in row
    _anchor(row, r"Under `agent`, `merge-work` runs it through the merge-guard recipe")
    _anchor(row, r"when the default branch has it")
    _anchor(row, r"optional under `owner`, after the grant")
    _anchor(row, r"the merge procedure still decides whether a merge may happen")


def test_adr_0021_states_what_the_guard_does_and_does_not_do():
    raw = next((TEMPLATE / "docs/decisions").glob("0021-*.md")).read_text(encoding="utf-8")
    adr = " ".join(raw.split())
    consequences = _section(raw, "### Consequences")
    app_id = _constant("GITHUB_ACTIONS_APP_ID")
    _anchor(consequences, r"supported configuration is github\.com")
    _anchor(consequences, rf"accepts the required check only from the GitHub Actions app id {app_id}")
    _anchor(consequences, r"with the job name `check`")
    _anchor(consequences, r"has no host check of its own")
    assert "`remove_module.py github --apply` removes it" in adr
    _anchor(adr, r"does not detect a change of the default branch during its own run")
    _anchor(adr, r"parity is claimed only for the tier floor")
    _anchor(adr, r"2 refused, nothing merged \(also when GitHub answers `merged: false`\)")
    _anchor(adr, r"1 a read or call failed, including the merge call itself")
    _anchor(adr, r"read the pull request before retrying: it may have merged")
    _anchor(adr, r"After 3 the caller reads the pull request before anything else")
    _anchor(adr, r"does not retry")
    _anchor(adr, r"the bash guard exits 1 on the malformed response")
    _anchor(adr, r"the two guards' exit codes are not identical in that case")
    assert "Exit codes match the bash guard" not in adr
    assert "on another GitHub host it refuses" not in adr
    decision = _section(raw, "## Decision outcome")
    _anchor(decision, r"3\. \*\*Deferred, not decided here: required under `agent`, optional under `owner`\.\*\*")
    _anchor(decision, r"This repository keeps its bash guard\*\* unchanged")
    supersedes = _section(raw, "### What this record supersedes")
    _anchor(supersedes, r"the description of the ruleset as the only machine check available to a project")
    _anchor(supersedes, r"The ruleset remains the enforced gate; the guard is a further check a project may run")


def test_adr_0022_takes_the_routing_decision_that_adr_0021_deferred():
    raw = next((TEMPLATE / "docs/decisions").glob("0022-*.md")).read_text(encoding="utf-8")
    adr = " ".join(raw.split())
    assert "supersedes: []" in adr
    decision = _section(raw, "## Decision outcome")
    _anchor(decision, r"It extends ADR 0021")
    _anchor(decision, r"supersedes nothing")
    _anchor(decision, r"required under `agent`, optional under `owner`")
    _anchor(decision, r"the owner confirmed it on 2026-12-02")
    _anchor(decision, r"Rule 8 under `agent`")
    _anchor(decision, r"when the default branch has `tools/merge_guarded\.py`")
    _anchor(decision, r"and through `merge-work` otherwise")
    _anchor(decision, r"Rule 8 under `owner` is unchanged")
    _anchor(decision, r"recipe with `OWNER_GRANTED=1` is optional after it")
    _anchor(decision, r"The guard's code does not change")
    _anchor(decision, r"bootstrap, kept short enough to read before it runs")
    assert len(re.findall(r"running the guard grants no authority", adr, re.I)) == 1
    old = " ".join(next((TEMPLATE / "docs/decisions").glob("0021-*.md")).read_text(encoding="utf-8").split())
    _anchor(_section(old, "## Decision outcome"), r"Deferred, not decided here: required under `agent`, optional under `owner`")
    index = (TEMPLATE / "docs/decisions/README.md").read_text(encoding="utf-8")
    assert "0022-route-agent-merges-through-the-shipped-guard.md" in index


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
    _anchor(workflow, r"tools/merge_guarded\.py waits for push CI here: keep this branch equal to its CI_PUSH_BRANCH")
    _anchor(workflow, r"rename all three together")


# ---------------------------------------------------------------- routing: rule 8, merge-work and its recipe

def test_rule_8_names_the_guard_under_agent_and_keeps_the_owner_rule(agent_project, owner_project):
    agent, owner = _rule8(agent_project), _rule8(owner_project)
    _anchor(agent, r"the orchestrator merges through the merge-guard recipe in `agents/skills/merge-work/references/github\.md`, taken from the default branch")
    _anchor(agent, r"when it has `tools/merge_guarded\.py`, else `agents/skills/merge-work/SKILL\.md`")
    _anchor(owner, r"Merge, and other shared-state actions, only with the owner's own grant")
    for rule in (agent, owner):
        _anchor(rule, r"a role's own commits on its item's same-repository PR branch need no grant")
        _anchor(rule, r"reviewer: only the charter's record landing")
    assert "merge_guarded" not in owner, "the owner rule keeps its meaning; merge-work says the guard is optional"
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    _anchor(skill, r"when the default branch has `tools/merge_guarded\.py`, merge only through the merge-guard recipe")
    _anchor(skill, r"through its bootstrap \(`merge`\)")
    _anchor(skill, r"recipe from the verified default-branch commit, never the item branch's copy")
    _anchor(skill, r"Under `owner`, after the grant")
    _anchor(skill, r"`OWNER_GRANTED=1` is optional")


def test_merge_work_reads_the_policy_from_the_default_branch(agent_project):
    # A PR that flips `owner` to `agent` in its own checkout must not pick the grant-free route for itself.
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    policy = skill.split("**Policy.**", 1)[1].split("\n", 1)[0]
    _anchor(policy, r"Read it from the trusted default branch with git, never from the item branch's checkout")
    assert "`<default>`" in policy and "git symbolic-ref --short refs/remotes/origin/HEAD" in policy
    fetch = "git fetch origin \"refs/heads/<default>\""
    captured = "FETCH_HEAD^{commit}"
    read_answers = 'git show "$sha:.copier-answers.yml"'
    for token in (fetch, captured, read_answers):
        assert token in policy, token
    assert policy.index(fetch) < policy.index(captured) < policy.index(read_answers)
    policy_without_ref_name = policy.replace("`git symbolic-ref --short refs/remotes/origin/HEAD`", "")
    assert "refs/remotes/origin" not in policy_without_ref_name, "the tracking ref can be stale after a narrow fetch"
    assert policy.count("git fetch") == 1 and "origin/<default>:" not in policy, "fetch once, read by the captured sha"
    _anchor(policy, r"A pull request that changes the policy does not change how it is merged")
    # Forge-neutral: git alone; the GitHub check lives in the GitHub reference and applies only on GitHub.
    assert "gh " not in policy.replace("through", "") and "gh api" not in policy, policy
    _anchor(policy, r"On GitHub \(the `github` module or a GitHub remote\)")
    _anchor(policy, r"run the merge-policy check in `references/github\.md` instead, only through its bootstrap \(`check`\)")
    _anchor(policy, r"which takes the check from the verified default-branch commit, never your checkout's copy")
    _anchor(policy, r"under `agent` only its `guard: absent` allows a merge without the guard")
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    check = github.split("## Check origin before reading the policy", 1)[1].split("\n## ", 1)[0]
    block = _block(github, POLICY_MARK)
    assert block.splitlines()[1] == "set -euo pipefail"
    steps = ['[ -n "${BOOT_SHA:-}" ] || die', "gh repo view --json nameWithOwner,defaultBranchRef",
             'git fetch --quiet origin "refs/heads/$default"', "sha=$(git rev-parse --verify 'FETCH_HEAD^{commit}')",
             'github=$(gh api "repos/$repo/git/ref/heads/$ref"', '[ "$sha" = "$github" ] || die',
             '[ "$sha" = "$BOOT_SHA" ] || die', 'python3 -I -B - "$sha"', '"ls-tree", "--full-tree", "-z", sha',
             '"ls-tree", "--full-tree", "--name-only", sha']
    assert "$REPO" not in block and "$DEFAULT" not in block, "the target comes from gh repo view, never the caller"
    at = [check.index(step) for step in steps]
    assert at == sorted(at), "fetch, capture, compare, then read by that sha"
    assert check.count("git fetch") == 1 and "origin/<default>:" not in check and "refs/remotes" not in check
    _anchor(check, r"(?:A synchronized fork passes this check, because it compares commits|a synchronized fork passes when the commits match)")
    for rel in ("agents/skills/merge-work/SKILL.md", "agents/skills/merge-work/references/github.md"):
        assert "git show origin/<default>:" not in (agent_project / rel).read_text(encoding="utf-8"), rel


def test_every_instruction_points_to_the_one_recipe(agent_project):
    # The recipe is the only place that says how to run the guard; the other texts point to it.
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    how_to = (agent_project / "docs/dev/how-to/protect-the-repo.md").read_text(encoding="utf-8")
    commands = (agent_project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    for text in (how_to, commands):
        _anchor(text, r"(?:only through the|The only route is the) merge-guard recipe in `agents/skills/merge-work/references/github\.md`, taken from the default branch")
    _anchor(_section(github, "## The merge guard"), r"(?:The default branch decides whether the project has the guard, never the item branch|The default branch determines if the guard exists, not the item branch)")
    for rel, text in (("merge-work", skill), ("protect-the-repo.md", how_to), ("commands.md", commands)):
        assert "tools/merge_guarded.py <" not in text and "worktree add" not in text, f"{rel} repeats the recipe"
    assert _recipe(agent_project).count("python3 -I -B tools/merge_guarded.py") == 1


def test_the_raw_merge_command_is_only_for_a_project_without_the_guard_or_under_owner(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    raw = [line for line in github.splitlines() if "-X PUT" in line]
    assert raw and all(re.search(r"under `agent` only when the default branch has no `tools/merge_guarded\.py`, under `owner` after the grant",
                                " ".join(line.split()), re.I) for line in raw), raw
    gate = github.split("## The gate under policy `agent`", 1)[1].split("## Policy `owner`", 1)[0]
    _anchor(gate, r"Under `agent`, when the default branch has `tools/merge_guarded\.py`, the merge-guard recipe below is the only merge route, never the merge command above")
    _anchor(gate, r"Only without the guard, merge with the pinned merge commit above")
    owner = github.split("## Policy `owner`", 1)[1].split("## The merge guard", 1)[0]
    _anchor(owner, r"After the owner's grant and steps 2 to 6, merge with the pinned merge commit above")
    _anchor(owner, r"Running the merge-guard recipe with `OWNER_GRANTED=1` is an optional extra machine check")


def test_the_docs_say_which_prerequisites_the_guard_sees_before_the_write(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    _anchor(github, r"when \*\*Automatically delete head branches\*\* is off and the token can read that setting")
    _anchor(github, r"It cannot see a hidden deletion setting or a disabled or edited push workflow")
    _anchor(github, r"those show up only after the merge, as exit 3")
    how_to = (agent_project / "docs/dev/how-to/protect-the-repo.md").read_text(encoding="utf-8")
    _anchor(how_to, r"The guard cannot see a push workflow that is disabled or edited to skip `check`")
    _anchor(how_to, r"that shows up only after the merge, as exit 3")


def test_the_merge_policy_page_does_not_overstate_binary_files(agent_project):
    page = (agent_project / "docs/dev/explanation/merge-policy.md").read_text(encoding="utf-8")
    _anchor(page, r"enforces the floor it can compute from GitHub's file records")
    _anchor(page, r"for one the guard's floor can be lower than the local tool's: Tier 1, or Tier 0 for a file named `\.md`")


def test_the_source_check_is_named_with_its_limit(agent_project):
    guard = (agent_project / "tools/merge_guarded.py").read_text(encoding="utf-8")
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    adr = next((TEMPLATE / "docs/decisions").glob("0021-*.md")).read_text(encoding="utf-8")
    for name, text in (("guard", guard), ("github.md", github), ("ADR 0021", adr)):
        assert re.search(r"source consistency check", text, re.I), name
        assert "guard code: equal" not in text and "compares its own code" not in text, name
    _anchor(guard, r"the isolation comes from the fresh trusted checkout and `-I`")
    _anchor(github, r"the fresh checkout of the trusted commit and `-I` are what keep a pull request's code out")


# ---------------------------------------------------------------- the merge-guard recipe

RECIPE_MARK = "# merge-guard recipe:"
POLICY_MARK = "# merge-policy check:"
RECONCILE_MARK = "# reviewed-files reconcile:"
FAKE_GIT = r"""#!/bin/bash
echo "git $*" >> "$FAKE_LOG"
case "$1" in
  fetch) exit 0 ;;
  show) [ -n "${FAKE_SHOW_FAIL:-}" ] && { echo "fatal: path does not exist" >&2; exit 128; }; cat "$FAKE_DOC" ;;
  rev-parse)
    # FETCH_HEAD is the commit just fetched; the tracking ref is stale, as after a narrow refspec.
    case "$*" in
      *FETCH_HEAD*) echo "${FAKE_ORIGIN_SHA:-1234567890abcdef1234567890abcdef12345678}" ;;
      *) echo "8888888888888888888888888888888888888888" ;;
    esac ;;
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
[ -n "${FAKE_GH_EXIT:-}" ] && case "$*" in *"$FAKE_GH_FAIL_ON"*) echo "gh: To get started, run: gh auth login" >&2; exit "$FAKE_GH_EXIT" ;; esac
# Like gh, refuse a URL holding a % that does not start a valid escape.
if [[ "$*" =~ %([^0-9A-Fa-f]|[0-9A-Fa-f]([^0-9A-Fa-f]|$)|$) ]]; then echo "invalid URL escape in $*" >&2; exit 1; fi
default="${FAKE_DEFAULT:-main}"
case "$*" in
  "repo view --json nameWithOwner,defaultBranchRef --jq "*) echo "acme/widget $default" ;;
  "api repos/acme/widget/git/ref/heads/${FAKE_REF:-$default} --jq .object.sha")
    echo "${FAKE_REMOTE_SHA:-1234567890abcdef1234567890abcdef12345678}" ;;
  *) echo "fake gh: unexpected $*" >&2; exit 1 ;;
esac
"""
FAKE_PYTHON = r"""#!/bin/bash
# The bootstrap's and the recipe's branch-name encoding runs the real interpreter; the guard run is recorded.
[ "$1" = -I ] && [ "$2" = -c ] && exec "$REAL_PYTHON3" "$@"
echo "python3 $* (cwd $PWD)" >> "$FAKE_LOG"
cp "${@: -1}" "$FAKE_MANIFEST"
exit "${FAKE_GUARD_RC:-0}"
"""
MANIFEST = "a.md\nb.md\n"


def _recipe(project: Path) -> str:
    text = (project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    return _block(text, RECIPE_MARK)


def _block(text: str, mark: str) -> str:
    blocks = re.findall(r"^```bash\n(.*?)^```$", text, re.S | re.M)
    found = [b for b in blocks if b.startswith(mark)]
    assert len(found) == 1, f"references/github.md must hold exactly one {mark!r} block"
    return found[0]


def _run_recipe(project: Path, tmp_path: Path, *, unset: tuple[str, ...] = (), **env: str):
    tmp_path.mkdir(parents=True, exist_ok=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("git", FAKE_GIT), ("gh", FAKE_GH), ("python3", FAKE_PYTHON)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    script = tmp_path / "recipe.sh"
    script.write_text(_recipe(project))
    log, manifest, reviewed = tmp_path / "log", tmp_path / "manifest", tmp_path / "reviewed-at-review-time.txt"
    reviewed.write_text(MANIFEST)
    run_env = {**{k: v for k, v in os.environ.items() if k not in ("OWNER_GRANTED", "REVIEWED_FILES")},
               "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_LOG": str(log),
               "FAKE_MANIFEST": str(manifest), "PR": "7", "HEAD_SHA": "0123456789abcdef0123456789abcdef01234567",
               "REVIEWED_FILES": str(reviewed), "FAKE_GUARD": "present", "TMPDIR": str(tmp_path / "tmp"),
               "BOOT_SHA": "1234567890abcdef1234567890abcdef12345678", "REAL_PYTHON3": sys.executable, **env}
    for key in unset:
        run_env.pop(key, None)
    (tmp_path / "tmp").mkdir()
    r = subprocess.run(["bash", str(script)], cwd=tmp_path, env=run_env, capture_output=True, text=True, timeout=60)
    calls = log.read_text().splitlines() if log.exists() else []
    return r, calls, manifest


def _guard_runs(calls: list[str]) -> list[str]:
    return [c for c in calls if c.startswith("python3 ")]


BOOTSTRAP_MARK = "# merge-guard bootstrap:"


def _run_bootstrap(project: Path, tmp_path: Path, doc: str | None = None, step: str = "merge", **env: str):
    """Run the documented bootstrap with fake git and gh; `git show` prints `doc` (default: the real reference)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    github = (project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    (tmp_path / "doc.md").write_text(github if doc is None else doc)
    script = tmp_path / "bootstrap.sh"
    script.write_text(_block(github, BOOTSTRAP_MARK))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("git", FAKE_GIT), ("gh", FAKE_GH), ("python3", FAKE_PYTHON)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    (tmp_path / "reviewed.txt").write_text(MANIFEST)
    (tmp_path / "tmp").mkdir()
    run_env = {**{k: v for k, v in os.environ.items() if k not in ("OWNER_GRANTED",)},
               "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_LOG": str(tmp_path / "log"),
               "FAKE_MANIFEST": str(tmp_path / "manifest"), "FAKE_DOC": str(tmp_path / "doc.md"), "PR": "7",
               "HEAD_SHA": "0123456789abcdef0123456789abcdef01234567", "REVIEWED_FILES": str(tmp_path / "reviewed.txt"),
               "FAKE_GUARD": "present", "TMPDIR": str(tmp_path / "tmp"), "REAL_PYTHON3": sys.executable, **env}
    run_env.pop("BOOT_SHA", None)  # the bootstrap must set it itself
    r = subprocess.run(["bash", str(script), *([step] if step else [])], cwd=tmp_path, env=run_env,
                       capture_output=True, text=True, timeout=60)
    calls = (tmp_path / "log").read_text().splitlines() if (tmp_path / "log").exists() else []
    return r, calls


def _doc(*recipes: str) -> str:
    return "# Some page\n\n" + "".join(f"```bash\n{body}```\n\n" for body in recipes)


@pytest.mark.parametrize("rc", [0, 2, 3])
def test_the_bootstrap_runs_the_real_recipe_and_keeps_its_exit_code(agent_project, tmp_path, rc):
    r, calls = _run_bootstrap(agent_project, tmp_path, FAKE_GUARD_RC=str(rc))
    assert r.returncode == rc, r.stderr
    assert any(c.startswith("git show 1234567890abcdef1234567890abcdef12345678:agents/skills/merge-work/references/github.md")
               for c in calls), calls
    assert len(_guard_runs(calls)) == 1
    assert list((tmp_path / "tmp").iterdir()) == [], "the bootstrap and the recipe must remove their private folders"


@pytest.mark.parametrize("case,env,doc,needle", [
    ("missing ref", {"FAKE_SHOW_FAIL": "1"}, None, "cannot read the reference"),
    ("no block", {}, "# Some page\nno recipe here\n", "holds 0 '# merge-guard recipe:' blocks"),
    ("two blocks", {}, None, "holds 2 '# merge-guard recipe:' blocks"),
    ("no closing fence", {}, "# page\n```bash\n# merge-guard recipe: x\nexit 0\n", "not a closed bash block"),
    ("marker-only block", {}, "# page\n```bash\n# merge-guard recipe: x\n```\n", "not a closed bash block with commands"),
    ("no opening fence", {}, "# page\n# merge-guard recipe: x\nexit 0\n```\n", "not a closed bash block"),
    ("comments-only body", {}, "# page\n```bash\n# merge-guard recipe: x\n# a comment\n\n   # another\n```\n",
     "not a closed bash block with commands"),
    ("mismatched sha", {"FAKE_ORIGIN_SHA": "9" * 40}, None, "but main on acme/widget is"),
    ("gh needs a login", {"FAKE_GH_EXIT": "4", "FAKE_GH_FAIL_ON": "nameWithOwner"}, None, "cannot read the repository"),
    ("no step", {}, None, "name the step: check"),
    ("unknown step", {}, None, "name the step: check"),
])
def test_the_bootstrap_fails_closed(agent_project, tmp_path, case, env, doc, needle):
    if case == "two blocks":
        doc = _doc("# merge-guard recipe: a\nexit 0\n", "# merge-guard recipe: b\nexit 0\n")
    step = {"no step": "", "unknown step": "recipe"}.get(case, "merge")
    r, calls = _run_bootstrap(agent_project, tmp_path, doc, step=step, **env)
    assert r.returncode == 1 and needle in r.stderr, (r.returncode, r.stderr)
    assert _guard_runs(calls) == []
    assert list((tmp_path / "tmp").iterdir()) == []
    if case in ("mismatched sha", "gh needs a login"):
        assert not any(c.startswith("git show") for c in calls), "nothing may be read from an unverified commit"


def test_the_bootstrap_passes_a_one_block_recipe_through(agent_project, tmp_path):
    r, calls = _run_bootstrap(agent_project, tmp_path, _doc("# merge-guard recipe: x\nexit 3\n"))
    assert r.returncode == 3, r.stderr
    r, calls = _run_bootstrap(agent_project, tmp_path / "b", _doc("# merge-guard recipe: x\nexit 0\n"))
    assert r.returncode == 0, r.stderr


def test_the_bootstrap_is_short_and_says_so(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    bootstrap = _block(github, BOOTSTRAP_MARK)
    assert len(bootstrap.splitlines()) <= 30
    _anchor(github, r"one executable part you do not take from the trusted commit")
    _anchor(github, r"kept short enough to read before you run it")
    assert "/tmp/merge-guard.sh" not in github, "the old fixed-path launcher must be gone"
    adr = " ".join(next((TEMPLATE / "docs/decisions").glob("0022-*.md")).read_text(encoding="utf-8").split())
    _anchor(adr, r"A synchronized fork passes the commit comparison")
    assert not re.search(r"a fork `origin` stops it", adr, re.I)


@pytest.mark.parametrize("rc", [0, 1, 2, 3])
def test_the_recipe_keeps_the_guard_exit_code_and_cleans_up(agent_project, tmp_path, rc):
    r, calls, manifest = _run_recipe(agent_project, tmp_path, FAKE_GUARD_RC=str(rc))
    assert r.returncode == rc, r.stderr
    [run] = _guard_runs(calls)
    assert run.startswith("python3 -I -B tools/merge_guarded.py 7 0123456789abcdef0123456789abcdef01234567 ")
    private = run.split(" (cwd ")[1].rstrip(")")
    assert private.startswith(str(tmp_path / "tmp")) and private.endswith("/tree"), run
    assert manifest.read_text() == MANIFEST, "the guard must get the reviewer's manifest"
    assert not any(c.startswith("gh api --paginate") for c in calls), "the manifest must not be made at merge time"
    assert any(c.startswith("git worktree remove --force ") for c in calls), calls
    assert list((tmp_path / "tmp").iterdir()) == [], "the private folder must be removed"


@pytest.mark.parametrize("rc", [4, 127, 137])
def test_an_exit_code_the_guard_never_uses_becomes_3(agent_project, tmp_path, rc):
    r, calls, _ = _run_recipe(agent_project, tmp_path, FAKE_GUARD_RC=str(rc))
    assert r.returncode == 3 and "treat it as exit 3" in r.stderr, (r.returncode, r.stderr)


@pytest.mark.parametrize("value,flag,code", [("1", True, 0), ("0", False, 0), ("", False, 0), ("false", None, 1),
                                             ("yes", None, 1), ("true", None, 1), ("2", None, 1)])
def test_only_owner_granted_1_passes_the_flag(agent_project, tmp_path, value, flag, code):
    r, calls, _ = _run_recipe(agent_project, tmp_path, OWNER_GRANTED=value)
    assert r.returncode == code, r.stderr
    runs = _guard_runs(calls)
    if flag is None:
        assert runs == [] and "OWNER_GRANTED must be 1" in r.stderr
    else:
        assert len(runs) == 1 and ("--owner-granted" in runs[0]) == flag, runs


def test_an_unset_owner_granted_passes_no_flag(agent_project, tmp_path):
    r, calls, _ = _run_recipe(agent_project, tmp_path, unset=("OWNER_GRANTED",))
    assert r.returncode == 0 and "--owner-granted" not in _guard_runs(calls)[0]


@pytest.mark.parametrize("case", ["unset", "empty", "missing"])
def test_the_reviewers_manifest_is_required(agent_project, tmp_path, case):
    env = {"empty": {"REVIEWED_FILES": ""}, "missing": {"REVIEWED_FILES": str(tmp_path / "nope.txt")}}.get(case, {})
    r, calls, _ = _run_recipe(agent_project, tmp_path, unset=("REVIEWED_FILES",) if case == "unset" else (), **env)
    assert r.returncode == 1 and "manifest" in r.stderr, r.stderr
    assert _guard_runs(calls) == [] and not any("worktree add" in c for c in calls)


@pytest.mark.parametrize("failure", [{"FAKE_WORKTREE_FAIL": "1"}], ids=["worktree"])
def test_a_setup_failure_stops_before_the_guard(agent_project, tmp_path, failure):
    r, calls, _ = _run_recipe(agent_project, tmp_path, **failure)
    assert r.returncode == 1, r.stderr
    assert _guard_runs(calls) == [], "the guard must not run after a failed setup"
    assert list((tmp_path / "tmp").iterdir()) == []


@pytest.mark.parametrize("step", ["nameWithOwner", "defaultBranchRef", "git/ref/heads"])
def test_gh_exit_4_during_setup_is_exit_1(agent_project, tmp_path, step):
    # `gh` exits 4 when it needs a login; the recipe's 4 must only ever mean "the default branch has no guard".
    r, calls, _ = _run_recipe(agent_project, tmp_path, FAKE_GH_EXIT="4", FAKE_GH_FAIL_ON=step)
    assert r.returncode == 1, (r.returncode, r.stderr)
    assert _guard_runs(calls) == []


def test_an_origin_on_another_commit_is_refused(agent_project, tmp_path):
    # An unsynchronized fork, another repository or a stale origin: the commits differ. A synchronized fork passes
    # this check; the repository acted on is the one `gh repo view` names (the docs and ADR 0021 say so).
    r, calls, _ = _run_recipe(agent_project, tmp_path, FAKE_ORIGIN_SHA="9999999999999999999999999999999999999999")
    assert r.returncode == 1 and "origin does not hold that commit" in r.stderr, r.stderr
    assert _guard_runs(calls) == []
    assert not any(c.startswith(("git cat-file", "git ls-tree", "git worktree")) for c in calls), calls


def test_the_recipe_tells_an_absent_guard_from_a_failed_lookup(agent_project, tmp_path):
    absent, calls, _ = _run_recipe(agent_project, tmp_path / "a", FAKE_GUARD="absent")
    assert absent.returncode == 4 and "NO-GUARD" in absent.stderr, absent.stderr
    assert _guard_runs(calls) == []
    failed, calls, _ = _run_recipe(agent_project, tmp_path / "b", FAKE_GUARD="broken")
    assert failed.returncode == 1 and "cannot look up" in failed.stderr, failed.stderr
    assert _guard_runs(calls) == []


def test_the_recipe_exits_0_only_through_the_guard(agent_project):
    # Every exit of the recipe is 1 (setup), 4 (no guard) or the guard's own code; rc starts at 0 right before the
    # guard runs and changes only from the guard's status or the mapping to 3.
    recipe = _recipe(agent_project)
    code = [re.sub(r'(?<!exit )"[^"]*"', '""', line) for line in recipe.splitlines() if not line.lstrip().startswith("#")]
    exits = sorted({token.rstrip(";'}") for line in code for token in re.findall(r"\bexit\s+(\S+)", line)})
    assert exits == ['"$rc"', "1", "4"], exits
    assignments = re.findall(r"\brc=\S+", recipe)
    assert assignments == ["rc=0", "rc=$?", "rc=3"], assignments
    lines = recipe.splitlines()
    start = lines.index("rc=0")
    assert "python3 -I -B tools/merge_guarded.py" in lines[start + 1] and lines[start + 1].endswith("|| rc=$?")
    assert lines[-1] == 'exit "$rc"'


def test_no_shipped_file_makes_the_manifest_from_the_live_list():
    # The only allowed use of `/pulls/<n>/files` is the reviewer's reconcile step; it never writes the manifest.
    bad = []
    for path in sorted((TEMPLATE / "template").rglob("*")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for line in text.splitlines():
            if "/files" in line and "pulls/" in line and re.search(r">\s*\S*reviewed-files", line):
                bad.append(f"{path.relative_to(TEMPLATE)}: {line.strip()[:120]}")
    assert not bad, bad
    guard_help = (TOOLS / "merge_guarded.py").read_text(encoding="utf-8").split('"""', 2)[1]
    assert "pulls/" not in guard_help, "the guard's help must not tell anyone to make the manifest from the live list"
    assert "git diff --name-only -z <base>...<head>" in guard_help


MANIFEST_MARK = "# reviewed-files manifest:"
ODD_NAMES = ['Print "Hello".md', "back\\slash.md", "tab\there.md", "docs/plain.md", "caf\u00e9.md"]


def _git_repo(root: Path, names: list[str]) -> tuple[str, str]:
    def git(*args):
        r = subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()
    root.mkdir(parents=True)
    git("init", "-q")
    (root / "README.md").write_text("base\n")
    git("add", "-A")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    for name in names:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x\n")
    git("add", "-A")
    git("commit", "-qm", "head")
    return base, git("rev-parse", "HEAD")


def _run_manifest(project: Path, repo: Path, base: str, head: str, out_dir: Path | None = None, **env: str):
    """Run the documented manifest block; return the result and the manifest path it printed (None if none)."""
    tiers = (project / "agents/skills/orchestrate-work/references/review-tiers.md").read_text(encoding="utf-8")
    script = repo.parent / "manifest.sh"
    script.write_text(_block(tiers, MANIFEST_MARK))
    out_dir = out_dir or repo.parent / "reviewer-owned"
    out_dir.mkdir(exist_ok=True)
    r = subprocess.run(["bash", str(script)], cwd=repo, capture_output=True, text=True, timeout=60,
                       env={**os.environ, "BASE": base, "HEAD": head, "N": "7", "MANIFEST_DIR": str(out_dir), **env})
    assert not list(repo.glob("reviewed-files*")), "the manifest must be written outside the checkout"
    printed = [line.split("manifest: ", 1)[1] for line in r.stdout.splitlines() if line.startswith("manifest: ")]
    return r, Path(printed[0]) if printed else None


def test_the_documented_manifest_keeps_odd_names_literal_and_the_guard_accepts_it(agent_project, tmp_path):
    project = shutil.copytree(agent_project, tmp_path / "p")
    base, head = _git_repo(tmp_path / "repo", ODD_NAMES)
    # A benign module in the reviewed checkout that shadows `subprocess`: `python3 -I` must not import it.
    (tmp_path / "repo" / "subprocess.py").write_text("RAN = True  # defines no run()\n")
    r, manifest = _run_manifest(project, tmp_path / "repo", base, head)
    assert r.returncode == 0, r.stderr
    assert manifest.name == f"reviewed-files-7-{base}-{head}.txt"
    assert manifest.read_bytes().decode("utf-8").splitlines() == sorted(ODD_NAMES, key=lambda n: n.encode())
    # Feed the manifest to the shipped guard with a fake GitHub that lists the same literal names.
    (project / "tools/tests").mkdir()
    shutil.copyfile(SHIPPED_TESTS, project / "tools/tests" / SHIPPED_TESTS.name)
    probe = (
        "import io, json, sys\n"
        "sys.path.insert(0, 'tools/tests')\n"
        "import test_merge_guarded as t\n"
        "names = json.loads(sys.argv[1])\n"
        "routes = t.scenario(files=[t.changed(n) for n in names])\n"
        "err = io.StringIO()\n"
        "knobs = {k: '1' for k in ('MERGEABLE_POLLS', 'MAIN_CI_POLLS', 'BRANCH_DELETE_POLLS')}\n"
        "knobs.update({k: '0' for k in ('MERGEABLE_SLEEP', 'MAIN_CI_SLEEP', 'BRANCH_DELETE_SLEEP')})\n"
        "code = t.Guard(gh=t.FakeGh(routes), sleep=lambda s: None, environ=knobs, out=io.StringIO(), err=err)"
        ".run(['7', t.HEAD, sys.argv[2]])\n"
        "print(code)\n"
        "print(err.getvalue(), file=sys.stderr)\n"
    )
    r = py(project, "-c", probe, json.dumps(ODD_NAMES), str(manifest))
    assert r.returncode == 0 and r.stdout.strip() == "0", r.stdout + r.stderr


@pytest.mark.parametrize("case", ["line break", "bad commit"])
def test_the_documented_manifest_writes_nothing_on_failure(agent_project, tmp_path, case):
    names = ["a\nb.md", "c.md"] if case == "line break" else ["c.md"]
    base, head = _git_repo(tmp_path / "repo", names)
    if case == "bad commit":
        base = "f" * 40
    r, manifest = _run_manifest(agent_project, tmp_path / "repo", base, head)
    assert r.returncode != 0 and manifest is None
    assert list((tmp_path / "reviewer-owned").iterdir()) == [], "a failed run must leave no folder and no manifest"


def test_each_review_writes_its_manifest_into_its_own_private_folder(agent_project, tmp_path):
    # Two reviews of the same PR, base and head must not share a file, even with MANIFEST_DIR and TMPDIR unset
    # (the default is then /tmp, shared by every user): each gets a fresh mktemp -d folder only it can write.
    base, head = _git_repo(tmp_path / "repo", ["c.md"])
    shared = tmp_path / "shared"
    shared.mkdir()
    first, one = _run_manifest(agent_project, tmp_path / "repo", base, head, out_dir=shared)
    second, two = _run_manifest(agent_project, tmp_path / "repo", base, head, out_dir=shared)
    assert first.returncode == 0 and second.returncode == 0, first.stderr + second.stderr
    assert one != two and one.name == two.name == f"reviewed-files-7-{base}-{head}.txt"
    assert one.parent.parent == two.parent.parent == shared
    for manifest in (one, two):
        assert (manifest.parent.stat().st_mode & 0o777) == 0o700, oct(manifest.parent.stat().st_mode)
        assert manifest.read_text() == "c.md\n"
    # Without MANIFEST_DIR the folder goes under TMPDIR, still private and still fresh.
    env = {k: v for k, v in os.environ.items() if k != "MANIFEST_DIR"}
    tiers = (agent_project / "agents/skills/orchestrate-work/references/review-tiers.md").read_text(encoding="utf-8")
    script = tmp_path / "manifest-default.sh"
    script.write_text(_block(tiers, MANIFEST_MARK))
    r = subprocess.run(["bash", str(script)], cwd=tmp_path / "repo", capture_output=True, text=True, timeout=60,
                       env={**env, "BASE": base, "HEAD": head, "N": "7", "TMPDIR": str(shared)})
    assert r.returncode == 0, r.stderr
    printed = Path(r.stdout.strip().split("manifest: ", 1)[1])
    assert printed.parent.parent == shared and printed not in (one, two)


def test_the_manifest_block_isolates_python():
    tiers = (TEMPLATE / "template/agents/skills/orchestrate-work/references/review-tiers.md").read_text(encoding="utf-8")
    block = _block(tiers, MANIFEST_MARK)
    assert "python3 -I -B - " in block
    assert 'dir=$(mktemp -d "${MANIFEST_DIR:-${TMPDIR:-/tmp}}/reviewed-files.XXXXXX")' in block
    assert 'out="$dir/reviewed-files-$N-$BASE-$HEAD.txt"' in block and ".tmp" not in block


FAKE_RECONCILE_GH = r"""#!/bin/bash
echo "gh $*" >> "$FAKE_LOG"
case "$*" in
  "api repos/acme/widget/pulls/7")
    if [ -e "$FAKE_DIR/pr-read" ]; then cat "$FAKE_DIR/pr-after.json"; else touch "$FAKE_DIR/pr-read"; cat "$FAKE_DIR/pr-before.json"; fi ;;
  "api --paginate repos/acme/widget/pulls/7/files?per_page=100")
    cat "$FAKE_DIR/page1.json"
    [ -e "$FAKE_DIR/page2-fails" ] && { echo "gh: Server Error (HTTP 502)" >&2; exit 1; }
    cat "$FAKE_DIR/page2.json" ;;
  *) echo "fake gh: unexpected $*" >&2; exit 1 ;;
esac
"""
REVIEWED_HEAD = "0123456789abcdef0123456789abcdef01234567"
A_MD = {"filename": "a.md", "status": "added"}
B_MD = {"filename": "b.md", "status": "renamed", "previous_filename": "old.md"}
CAP = [{"filename": f"f{i:04}.md", "status": "added"} for i in range(3000)]
RECONCILE_CASES = {
    # case: (first page, second page or None for a failed read, manifest, changed_files before/after, heads
    #        before/after, exit 0?, needle in stderr)
    "match": ([A_MD], [B_MD], "a.md\nb.md\n", (2, 2), None, True, ""),
    "page 2 fails": ([A_MD], None, "a.md\nb.md\n", (2, 2), None, False, "cannot read every page"),
    "differs": ([A_MD], [B_MD], "a.md\nc.md\n", (2, 2), None, False, ""),
    # One live file whose name holds a line feed must not pass as the two reviewed paths a.md and b.md.
    "LF filename": ([{"filename": "a.md\nb.md", "status": "added"}], [], "a.md\nb.md\n", (1, 1), None, False,
                    "cannot compare"),
    "CR filename": ([{"filename": "a.md\r", "status": "added"}], [B_MD], "a.md\r\nb.md\n", (2, 2), None, False,
                    "cannot compare"),
    "LF old path": ([A_MD], [{**B_MD, "previous_filename": "x\nold.md"}], "a.md\nb.md\n", (2, 2), None, False,
                    "cannot compare"),
    "not a list": ([A_MD], {"message": "Not Found"}, "a.md\n", (1, 1), None, False, "not a list"),
    "no filename": ([A_MD], [{"status": "added"}], "a.md\n", (2, 2), None, False, "cannot compare"),
    "no page": ("", "", "", (0, 0), None, False, "no page of the live list came back"),
    "rename without old path": ([A_MD], [{"filename": "b.md", "status": "renamed"}], "a.md\nb.md\n", (2, 2), None,
                                False, "has no old path"),
    "copy with an empty old path": ([A_MD], [{"filename": "b.md", "status": "copied", "previous_filename": ""}],
                                    "a.md\nb.md\n", (2, 2), None, False, "has no old path"),
    # GitHub lists at most 3000 files: a 3001-file PR whose manifest holds the 3000 listed ones must not MATCH.
    "at the cap": (CAP[:1500], CAP[1500:], "".join(f"{r['filename']}\n" for r in CAP), (3001, 3001), None, False,
                   "3000 or more files"),
    "count mismatch": ([A_MD], [B_MD], "a.md\nb.md\n", (3, 3), None, False, "but the pull request changes 3"),
    "a duplicate record": ([A_MD], [A_MD], "a.md\na.md\n", (2, 2), None, False, "GitHub listed 1 distinct files"),
    "count changed between reads": ([A_MD], [B_MD], "a.md\nb.md\n", (2, 3), None, False, "changed while it was read"),
    "true first, then 1": ([A_MD], [], "a.md\n", (True, 1), None, False, "not a count"),
    "head is not the reviewed head": ([A_MD], [B_MD], "a.md\nb.md\n", (2, 2), ("f" * 40, "f" * 40), False,
                                      "is not the reviewed head"),
    # Each read's changed_files must be a count: true or 1.0 must not pass as 1, nor a negative number.
    "true as a count": ([A_MD], [], "a.md\n", (1, True), None, False, "not a count"),
    "a float count": ([A_MD], [], "a.md\n", (1, 1.0), None, False, "not a count"),
    "a negative count": ([], [], "", (-1, -1), None, False, "not a count"),
    "head moved during the read": ([A_MD], [B_MD], "a.md\nb.md\n", (2, 2), (REVIEWED_HEAD, "f" * 40), False,
                                   "is not the reviewed head"),
}


@pytest.mark.parametrize("case", RECONCILE_CASES)
def test_the_reconcile_step_matches_only_a_complete_live_list(agent_project, tmp_path, case):
    page1, page2, manifest_text, counts, heads, ok, needle = RECONCILE_CASES[case]
    heads = heads or (REVIEWED_HEAD, REVIEWED_HEAD)
    tiers = (agent_project / "agents/skills/orchestrate-work/references/review-tiers.md").read_text(encoding="utf-8")
    script = tmp_path / "reconcile.sh"
    script.write_text(_block(tiers, RECONCILE_MARK))
    bin_dir, fake = tmp_path / "bin", tmp_path / "fake"
    bin_dir.mkdir()
    fake.mkdir()
    (bin_dir / "gh").write_text(FAKE_RECONCILE_GH)
    (bin_dir / "gh").chmod(0o755)
    for name, count, head in (("pr-before.json", counts[0], heads[0]), ("pr-after.json", counts[1], heads[1])):
        (fake / name).write_text(json.dumps({"number": 7, "head": {"sha": head}, "changed_files": count}))
    (fake / "page1.json").write_text(page1 if isinstance(page1, str) else json.dumps(page1))
    (fake / "page2.json").write_text(page2 if isinstance(page2, str) else json.dumps(page2 if page2 is not None else []))
    if page2 is None:
        (fake / "page2-fails").touch()
    manifest = tmp_path / "manifest.txt"
    manifest.write_bytes(manifest_text.encode())
    (tmp_path / "tmp").mkdir()
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_LOG": str(tmp_path / "log"),
           "FAKE_DIR": str(fake), "REPO": "acme/widget", "N": "7", "HEAD": REVIEWED_HEAD, "MANIFEST": str(manifest),
           "TMPDIR": str(tmp_path / "tmp")}
    r = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True, timeout=60)
    assert (r.returncode == 0) == ok, (r.returncode, r.stdout[-500:], r.stderr[-500:])
    assert ("MATCH" in r.stdout) == ok, r.stdout[-500:]
    assert needle in r.stderr, r.stderr[-500:]
    log = (tmp_path / "log").read_text()
    assert "--paginate" in log and "--jq" not in log
    assert list((tmp_path / "tmp").iterdir()) == []


def test_the_gate_reads_in_the_github_reference_read_every_page(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    commands = github.split("## Commands", 1)[1].split("\n## ", 1)[0]
    for endpoint in ("/files", "/check-runs", "/statuses"):
        uses = re.findall(r"`gh api[^`]*" + re.escape(endpoint) + r"[^`]*`", commands)
        assert uses and all("--paginate" in use for use in uses), (endpoint, uses)
    assert "/status " not in commands and "/status`" not in commands, "use the paginated statuses list"


AGENT_ANSWERS = b"_commit: v1\nmerge_policy: agent\nprofile: full\n"
GUARD_FILE = {"tools/merge_guarded.py": b"# the guard\n"}


REFERENCE = "agents/skills/merge-work/references/github.md"


def _policy_origin(root: Path, branches: dict[str, dict[str, bytes | str]]) -> dict[str, str]:
    """A real origin repository with one commit per branch; a `str` value is a symlink target. Returns the shas."""
    def git(*args):
        r = subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()
    root.mkdir(parents=True)
    git("init", "-q", "-b", next(iter(branches)))
    shas = {}
    for index, (branch, files) in enumerate(branches.items()):
        if index:
            git("checkout", "-q", "--orphan", branch)
            git("rm", "-rqf", "--ignore-unmatch", ".")
        for rel, content in {"docs/deep/note.md": b"x\n", **files}.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, str):
                os.symlink(content, target)
            else:
                target.write_bytes(content)
        git("add", "-A")
        git("commit", "-qm", branch)
        shas[branch] = git("rev-parse", "HEAD")
    git("checkout", "-q", next(iter(branches)))
    return shas


def _run_policy_check(project: Path, tmp_path: Path, branches: dict | None = None, default: str = "main",
                      where: str = "docs/deep", checkout: str | None = None, block: str | None = None,
                      prepare=None, **env: str):
    """Run the documented bootstrap's `check` step (or the policy-check block itself, block="check") with real git,
    from `where` inside a clone, and a fake gh. Each branch gets the project's reference unless it names its own."""
    reference = (project / REFERENCE).read_bytes()
    branches = branches or {"main": {".copier-answers.yml": AGENT_ANSWERS, **GUARD_FILE}}
    shas = _policy_origin(tmp_path / "origin", {b: {REFERENCE: reference, **files} for b, files in branches.items()})
    clone = tmp_path / "clone"
    r = subprocess.run(["git", "clone", "-q", str(tmp_path / "origin"), str(clone)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    if checkout:
        r = subprocess.run(["git", "-C", str(clone), "checkout", "-q", checkout], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    # The bootstrap comes from the checkout, as an orchestrator would copy it; everything else from the trusted commit.
    github = (clone / REFERENCE).read_text(encoding="utf-8")
    script = tmp_path / "step.sh"
    script.write_text(_block(github, POLICY_MARK if block == "check" else BOOTSTRAP_MARK))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH)
    (bin_dir / "gh").chmod(0o755)
    if prepare:
        env = {**prepare(clone), **env}
    run_env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_LOG": str(tmp_path / "log"),
               "FAKE_DEFAULT": default, "FAKE_REMOTE_SHA": shas[default], "TMPDIR": str(tmp_path), **env}
    r = subprocess.run(["bash", str(script), *([] if block == "check" else ["check"])], cwd=clone / where,
                       env=run_env, capture_output=True, text=True, timeout=60)
    return r, shas


def _rerun_check(tmp_path: Path, default: str = "main", where: str = "docs/deep", **env: str):
    """Run the bootstrap's `check` step again in the clone `_run_policy_check` made."""
    run_env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "FAKE_LOG": str(tmp_path / "log"),
               "FAKE_DEFAULT": default, "TMPDIR": str(tmp_path), **env}
    return subprocess.run(["bash", str(tmp_path / "step.sh"), "check"], cwd=tmp_path / "clone" / where, env=run_env,
                          capture_output=True, text=True, timeout=60)


def _git_in(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def _commit(repo: Path, files: dict[str, bytes], message: str = "change") -> str:
    for rel, content in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(content)
    _git_in(repo, "add", "-A")
    _git_in(repo, "commit", "-qm", message)
    return _git_in(repo, "rev-parse", "HEAD")


def _tier_tool(project: Path) -> dict[str, bytes]:
    """The project's tier tool, its library and its sensitive list, as files for a test repository."""
    return {rel: (project / rel).read_bytes()
            for rel in ("tools/review_tier.py", "tools/_lib.py", "agents/sensitive-paths.txt")}


@pytest.mark.parametrize("guard", ["present", "absent"])
def test_the_policy_check_finds_the_guard_from_a_nested_directory(agent_project, tmp_path, guard):
    # Run from docs/deep of an ordinary clone: a cwd-relative `git ls-tree` would list nothing there and report
    # an installed guard as absent, which allows the direct merge.
    files = {".copier-answers.yml": AGENT_ANSWERS, **(GUARD_FILE if guard == "present" else {})}
    r, shas = _run_policy_check(agent_project, tmp_path, {"main": files})
    assert r.returncode == 0, r.stderr
    assert "merge_policy: agent" in r.stdout and f"guard: {guard} at {shas['main']}" in r.stdout, r.stdout


def test_every_guard_lookup_in_the_github_reference_reads_the_whole_tree(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    lookups = re.findall(r"""git ls-tree[^\n]*|"ls-tree",[^\n]*""", github)
    assert len(lookups) == 3, lookups
    assert all("--full-tree" in lookup for lookup in lookups), lookups


POLICY_CASES = {
    "canonical agent": (b"merge_policy: agent\n", "agent"),
    "canonical owner": (b"_commit: v1\nmerge_policy: owner\n", "owner"),
    "double-quoted key": (b'"merge_policy": agent\n', "agent"),
    "single-quoted key": (b"'merge_policy': owner\n", "owner"),
    "quoted value": (b'merge_policy: "owner"\n', "owner"),
    "canonical plus a quoted duplicate": (b'merge_policy: agent\n"merge_policy": owner\n', None),
    "two canonical lines": (b"merge_policy: agent\nmerge_policy: owner\n", None),
    "no declaration": (b"profile: full\n", None),
    "another value": (b"merge_policy: anyone\n", None),
    "indented continuation": (b"merge_policy: agent\n  owner\n", None),
    "NEL hides a key": ("profile: full\x85merge_policy: owner\nmerge_policy: agent\n".encode(), None),
    "byte-order mark": ("\ufeffmerge_policy: agent\n".encode(), None),
    "not UTF-8": (b"merge_policy: agent\n# \xff\n", None),
}


@pytest.mark.parametrize("case", POLICY_CASES)
def test_the_policy_check_reads_the_policy_as_the_guard_does(agent_project, tmp_path, case):
    answers, policy = POLICY_CASES[case]
    r, _ = _run_policy_check(agent_project, tmp_path, {"main": {".copier-answers.yml": answers, **GUARD_FILE}})
    # Ask the generated project's guard in a separate `python -I -B`: importing it here would write bytecode
    # and leave `merge_guarded` and `_lib` in this worker's sys.modules.
    (tmp_path / "answers.bin").write_bytes(answers)
    probe = ("import json, sys\n"
             "sys.path.insert(0, sys.argv[1])\n"
             "import merge_guarded\n"
             "try:\n"
             "    print(json.dumps(merge_guarded.parse_merge_policy(open(sys.argv[2], 'rb').read().decode('utf-8'))))\n"
             "except (UnicodeDecodeError, ValueError):\n"
             "    print('null')\n")
    asked = subprocess.run([sys.executable, "-I", "-B", "-c", probe, str(agent_project / "tools"),
                            str(tmp_path / "answers.bin")], capture_output=True, text=True, timeout=60)
    assert asked.returncode == 0, asked.stderr
    guard_reads = json.loads(asked.stdout)
    assert guard_reads == policy, "the case table must say what the guard reads"
    if policy is None:
        assert r.returncode == 1 and "merge_policy:" not in r.stdout and "guard:" not in r.stdout, (r.stdout, r.stderr)
    else:
        assert r.returncode == 0, r.stderr
        assert f"merge_policy: {policy}\n" in r.stdout, r.stdout


def test_the_policy_check_copies_the_guards_grammar_verbatim(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    script = _block(github, POLICY_MARK)
    copy = ast.parse(script.split("<<'PY'", 1)[1].split("\n", 1)[1].split("\nPY\n", 1)[0])
    names = ("ANSWERS_FILE", "POLICY_LINE", "KEY_LINE", "YAML_ONLY_BREAKS", "UNSUPPORTED_TOP_LEVEL",
             "parse_merge_policy")

    def grammar(tree):
        found = {}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                found[node.name] = ast.dump(node)
            elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in names:
                found[node.targets[0].id] = ast.dump(node)
        return found
    shipped = grammar(ast.parse(GUARD.read_text(encoding="utf-8")))
    assert sorted(shipped) == sorted(names)
    assert grammar(copy) == shipped, "copy the grammar from tools/merge_guarded.py again, verbatim"


@pytest.mark.parametrize("case,files,needle", [
    ("no answers file", {}, "missing or not a regular file"),
    ("symlinked answers file", {".copier-answers.yml": "docs/deep/note.md"}, "missing or not a regular file"),
])
def test_the_policy_check_reads_only_a_regular_answers_file(agent_project, tmp_path, case, files, needle):
    r, _ = _run_policy_check(agent_project, tmp_path, {"main": {**files, **GUARD_FILE}})
    assert r.returncode == 1 and needle in r.stderr, (r.returncode, r.stderr)
    assert "guard:" not in r.stdout


def test_the_policy_check_takes_the_default_branch_from_github(agent_project, tmp_path):
    # The project moved its default branch from main to trunk and kept main. Caller values that still name main
    # are ignored: the check reads the branch GitHub calls the default, where the guard now is.
    branches = {"main": {".copier-answers.yml": b"merge_policy: owner\n"},
                "trunk": {".copier-answers.yml": AGENT_ANSWERS, **GUARD_FILE}}
    r, shas = _run_policy_check(agent_project, tmp_path, branches, default="trunk", REPO="acme/widget",
                                DEFAULT="main")
    assert r.returncode == 0, r.stderr
    assert f"default branch: trunk at {shas['trunk']}" in r.stdout
    assert "merge_policy: agent" in r.stdout and f"guard: present at {shas['trunk']}" in r.stdout, r.stdout
    calls = (tmp_path / "log").read_text().splitlines()
    assert calls[0].startswith("gh repo view --json nameWithOwner,defaultBranchRef"), calls


@pytest.mark.parametrize("env,needle", [
    ({"FAKE_REMOTE_SHA": "9" * 40}, "but main on acme/widget is"),
    ({"FAKE_GH_EXIT": "4", "FAKE_GH_FAIL_ON": "git/ref"}, "cannot read main"),
    ({"FAKE_GH_EXIT": "4", "FAKE_GH_FAIL_ON": "repo view"}, "cannot read the repository and its default branch"),
    ({"FAKE_DEFAULT": "gone"}, "cannot fetch gone from origin"),
])
def test_the_policy_check_fails_closed(agent_project, tmp_path, env, needle):
    if env.get("FAKE_DEFAULT") == "gone":
        env = {**env, "FAKE_REMOTE_SHA": "9" * 40}
    r, _ = _run_policy_check(agent_project, tmp_path, **env)
    assert r.returncode == 1 and needle in r.stderr, (r.returncode, r.stderr)
    assert "merge_policy:" not in r.stdout and "guard:" not in r.stdout, "nothing is read before the comparison passes"


def test_the_checkouts_copy_of_the_reference_never_decides_the_route(agent_project, tmp_path):
    # The item branch carries a reference whose policy check always reports an absent guard (like an older, buggy
    # copy). The default branch has the guard. The bootstrap, copied from that checkout, still runs the default
    # branch's check, so the result is the trusted one.
    reference = (agent_project / REFERENCE).read_text(encoding="utf-8")
    block = _block(reference, POLICY_MARK)
    forged = POLICY_MARK + ' forged\necho "merge_policy: agent"\necho "guard: absent at forged"\n'
    item = reference.replace(block, forged)
    assert item != reference
    branches = {"main": {".copier-answers.yml": AGENT_ANSWERS, **GUARD_FILE},
                "item": {".copier-answers.yml": AGENT_ANSWERS, REFERENCE: item.encode()}}
    r, shas = _run_policy_check(agent_project, tmp_path, branches, checkout="item")
    assert r.returncode == 0, r.stderr
    assert f"guard: present at {shas['main']}" in r.stdout and "forged" not in r.stdout, r.stdout


def test_the_policy_check_refuses_to_run_outside_the_bootstrap(agent_project, tmp_path):
    r, shas = _run_policy_check(agent_project, tmp_path / "unset", block="check")
    assert r.returncode == 1 and "run the check through the bootstrap" in r.stderr, r.stderr
    assert "guard:" not in r.stdout
    r, shas = _run_policy_check(agent_project, tmp_path / "moved", block="check", BOOT_SHA="7" * 40)
    assert r.returncode == 1 and "after the bootstrap read this check; rerun" in r.stderr, r.stderr
    assert "guard:" not in r.stdout


def test_a_default_branch_name_is_encoded_in_every_rest_path(agent_project, tmp_path):
    # `release%next` is a legal branch name; unencoded, `%ne` is an invalid URL escape and gh refuses the request.
    files = {".copier-answers.yml": AGENT_ANSWERS, **GUARD_FILE}
    r, shas = _run_policy_check(agent_project, tmp_path / "check", {"release%next": files}, default="release%next",
                                FAKE_REF="release%25next")
    assert r.returncode == 0, r.stderr
    assert f"guard: present at {shas['release%next']}" in r.stdout, r.stdout
    env = {"FAKE_DEFAULT": "release%next", "FAKE_REF": "release%25next"}
    r, calls = _run_bootstrap(agent_project, tmp_path / "bootstrap", **env)
    assert r.returncode == 0, r.stderr
    assert len(_guard_runs(calls)) == 1 and "gh api repos/acme/widget/git/ref/heads/release%25next --jq .object.sha" in calls
    r, calls, _ = _run_recipe(agent_project, tmp_path / "recipe", **env)
    assert r.returncode == 0 and len(_guard_runs(calls)) == 1, r.stderr
    assert "git fetch --quiet origin refs/heads/release%next" in calls
    github = (agent_project / REFERENCE).read_text(encoding="utf-8")
    assert github.count('git/ref/heads/$ref"') == 3 and 'git/ref/heads/$default"' not in github


def test_the_check_prints_the_floor_for_the_reviewed_head_in_a_trunk_only_clone(agent_project, tmp_path):
    # A clone whose only branch is trunk: `origin/main` does not exist. The floor comes from the sha the check read
    # and the reviewed head.
    files = {".copier-answers.yml": AGENT_ANSWERS, **_tier_tool(agent_project)}

    def item(clone):
        _git_in(clone, "checkout", "-q", "-b", "item")
        return {"HEAD_SHA": _commit(clone, {"docs/new.md": b"a short note\n"}, "item")}
    r, shas = _run_policy_check(agent_project, tmp_path, {"trunk": files}, default="trunk", prepare=item)
    assert r.returncode == 0, r.stderr
    head = _git_in(tmp_path / "clone", "rev-parse", "HEAD")
    assert f"floor: tier=0 for {shas['trunk']}...{head}" in r.stdout, r.stdout
    assert subprocess.run(["git", "-C", str(tmp_path / "clone"), "rev-parse", "--verify", "-q", "origin/main"],
                          capture_output=True).returncode != 0
    assert not [p for p in tmp_path.iterdir() if p.name.startswith("merge-floor.")], "the private checkout is removed"
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    assert "origin/main" not in skill, "merge-work must use the check's shas, not a named branch"
    for step in ("`git diff --name-status <base sha>...<head sha>`",
                 "`git diff --diff-filter=D --name-only <base sha>...<head sha>`"):
        assert step in skill, step


def test_the_floor_comes_from_the_default_branchs_tool_and_list_never_the_checkouts(agent_project, tmp_path):
    # The default branch made `secret/` sensitive. The item checkout carries an older list without it and a tier
    # tool that always says 0; its change is one short Markdown file under secret/. The floor must be Tier 2.
    tool = _tier_tool(agent_project)
    files = {".copier-answers.yml": AGENT_ANSWERS, **tool,
             "agents/sensitive-paths.txt": tool["agents/sensitive-paths.txt"] + b"secret/\n"}

    def item(clone):
        _git_in(clone, "checkout", "-q", "-b", "item")
        head = _commit(clone, {"agents/sensitive-paths.txt": tool["agents/sensitive-paths.txt"],
                               "tools/review_tier.py": b"import json\nprint(json.dumps({'tier': 0}))\n",
                               "secret/note.md": b"a short note\n"}, "item")
        return {"HEAD_SHA": head}
    r, shas = _run_policy_check(agent_project, tmp_path, {"main": files}, prepare=item)
    assert r.returncode == 0, r.stderr
    assert "floor: tier=2 for " in r.stdout, r.stdout
    github = (agent_project / REFERENCE).read_text(encoding="utf-8")
    gate = github.split("## The gate under policy `agent`", 1)[1].split("\n## ", 1)[0]
    assert "`python3 tools/review_tier.py" not in gate, "the gate must not send you to your checkout's tool"
    _anchor(gate, r"the floor the merge-policy check prints with `HEAD_SHA` set to the reviewed head")
    _anchor(gate, r"the default branch's own `tools/review_tier\.py` and sensitive list")
    _anchor(gate, r"Never use your checkout's copies")
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    assert "`python3 tools/review_tier.py" not in skill
    _anchor(skill, r"the `tools/review_tier\.py` and the sensitive list of `<base sha>`, never your checkout's copies")


def test_the_floor_ignores_a_repo_root_that_points_at_the_item_checkout(agent_project, tmp_path):
    # `-I` does not clear REPO_ROOT, and review_tier.py reads it before the working directory. The item was cut
    # before the default branch made `secret/` sensitive, and its only change is a short Markdown note there, so
    # nothing but the lists tells the two floors apart: the checkout's list gives Tier 0, the base's gives Tier 2.
    tool = _tier_tool(agent_project)
    old_list = tool["agents/sensitive-paths.txt"]
    files = {".copier-answers.yml": AGENT_ANSWERS, **tool}
    state = {}

    def item(clone):
        _git_in(clone, "checkout", "-q", "-b", "item")
        head = _commit(clone, {"secret/note.md": b"a short note\n"}, "item")
        # The default branch moves on after the item was cut: it now lists `secret/`.
        new = _commit(tmp_path / "origin", {"agents/sensitive-paths.txt": old_list + b"secret/\n"}, "secret/ is sensitive")
        state["new"] = new
        return {"HEAD_SHA": head, "REPO_ROOT": str(clone), "FAKE_REMOTE_SHA": new}
    r, shas = _run_policy_check(agent_project, tmp_path, {"main": files}, prepare=item)
    assert r.returncode == 0, r.stderr
    assert f"at {state['new']}" in r.stdout and "floor: tier=2 for " in r.stdout, r.stdout
    stale = subprocess.run([sys.executable, "-I", "-B", "tools/review_tier.py", "--base", shas["main"], "--head", "item",
                            "--json"], cwd=tmp_path / "clone", env={**os.environ, "REPO_ROOT": str(tmp_path / "clone")},
                           capture_output=True, text=True)
    # Without the fix the published command would have read this checkout's list: its floor is lower.
    assert stale.returncode == 0 and json.loads(stale.stdout)["tier"] < 2, stale.stdout + stale.stderr


def test_a_moved_default_branch_voids_the_route_and_the_gate_checks_again(agent_project, tmp_path):
    # The first check says agent and no guard. Then the default branch gains the guard. Running the check again
    # right before the direct merge, as the gate says, shows another sha and the guard: the old route is void.
    files = {".copier-answers.yml": AGENT_ANSWERS, **_tier_tool(agent_project)}

    def item(clone):
        _git_in(clone, "checkout", "-q", "-b", "item")
        return {"HEAD_SHA": _commit(clone, {"docs/new.md": b"note\n"}, "item")}
    first, shas = _run_policy_check(agent_project, tmp_path, {"main": files}, prepare=item)
    assert first.returncode == 0 and f"guard: absent at {shas['main']}" in first.stdout, first.stderr
    moved = _commit(tmp_path / "origin", GUARD_FILE, "add the guard")
    head = _git_in(tmp_path / "clone", "rev-parse", "HEAD")
    again = _rerun_check(tmp_path, FAKE_REMOTE_SHA=moved, HEAD_SHA=head)
    assert again.returncode == 0, again.stderr
    assert f"guard: present at {moved}" in again.stdout and shas["main"] not in again.stdout, again.stdout
    github = (agent_project / REFERENCE).read_text(encoding="utf-8")
    gate = github.split("## The gate under policy `agent`", 1)[1].split("\n## ", 1)[0]
    _anchor(gate, r"Immediately before a merge without the guard, run the check again through the bootstrap with `HEAD_SHA` set")
    _anchor(gate, r"merge only if it prints the same `<base sha>`, `merge_policy: agent`, `guard: absent` and a floor not above the reviewed tier")
    _anchor(gate, r"if the sha, the policy or the guard's presence changed, the route you chose is void")
    _anchor(gate, r"restart at `merge-work`'s Policy step and step 1")
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    step5 = skill.split("5. **Main.**", 1)[1].split("\n", 1)[0]
    _anchor(step5, r"If `FETCH_HEAD` is no longer `<base sha>`, the default branch moved: the route and authority you chose are void")
    _anchor(step5, r"run the Policy step again")
    _anchor(step5, r"restart at step 1 with the new `<base sha>`")


def test_step_5_merges_a_default_branch_the_item_lacks_even_if_it_did_not_move(agent_project, tmp_path):
    # The default branch moved before the first check and then stayed: FETCH_HEAD equals <base sha>, yet the item
    # branch lacks it. Step 5's ancestry test must catch that, whether or not the default moved during the run.
    files = {".copier-answers.yml": AGENT_ANSWERS}
    origin_sha = {}

    def behind(clone):
        _git_in(clone, "checkout", "-q", "-b", "item")
        _commit(clone, {"docs/item.md": b"item\n"}, "item")
        origin_sha["moved"] = _commit(tmp_path / "origin", {"docs/later.md": b"later\n"}, "default moves on")
        return {"FAKE_REMOTE_SHA": origin_sha["moved"]}
    r, _ = _run_policy_check(agent_project, tmp_path, {"trunk": files}, default="trunk", prepare=behind)
    assert r.returncode == 0, r.stderr
    base = origin_sha["moved"]
    assert f"default branch: trunk at {base}" in r.stdout, r.stdout
    clone = tmp_path / "clone"
    head = _git_in(clone, "rev-parse", "HEAD")
    skill = (agent_project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    step5 = skill.split("5. **Main.**", 1)[1].split("\n", 1)[0]
    commands = re.findall(r"`(git [^`]*)`", step5)
    fetch = next(c for c in commands if c.startswith("git fetch"))
    ancestry = next(c for c in commands if c.startswith("git merge-base --is-ancestor"))
    assert "Whether or not it moved" in step5
    script = f"{fetch.replace('<default>', 'trunk')} && test \"$(git rev-parse FETCH_HEAD)\" = {base} && " \
             f"{ancestry.replace('<head sha>', head)}"
    run = subprocess.run(["bash", "-c", script], cwd=clone, capture_output=True, text=True, timeout=60)
    assert run.returncode == 1, (run.returncode, run.stderr)  # FETCH_HEAD did not move, and the item lacks it
    _git_in(clone, "merge", "-q", "--no-edit", "FETCH_HEAD")
    run = subprocess.run(["bash", "-c", script.replace(head, _git_in(clone, "rev-parse", "HEAD"))], cwd=clone,
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr


def test_the_policy_paragraph_limits_the_absence_rule_to_agent(agent_project, owner_project):
    for project in (agent_project, owner_project):
        skill = (project / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
        policy = skill.split("**Policy.**", 1)[1].split("\n", 1)[0]
        _anchor(policy, r"under `agent` only its `guard: absent` allows a merge without the guard")
        assert "and only its `guard: absent`" not in policy
        _anchor(skill, r"Under `owner`, after the grant")
        _anchor(skill, r"`OWNER_GRANTED=1` is optional")


def test_the_manual_status_read_says_the_newest_agent_review_counts(agent_project):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    commands = github.split("## Commands", 1)[1].split("\n## ", 1)[0]
    _anchor(commands, r"(?:only the newest line whose context is `agent-review`|the newest status with context `agent-review`)")
    _anchor(commands, r"compared without regard to case")
    _anchor(commands, r"counts, even when it is a failure and an older `success` is still listed below it")
    _anchor(commands, r"The `<sha>` must be the PR's current head")
    gate = github.split("## The gate under policy `agent`", 1)[1].split("\n## ", 1)[0]
    _anchor(gate, r"the newest `agent-review` status on that head is `success`")


def test_the_recipe_refuses_a_default_branch_that_moved_since_the_bootstrap(agent_project, tmp_path):
    r, calls, _ = _run_recipe(agent_project, tmp_path / "moved", BOOT_SHA="7" * 40)
    assert r.returncode == 1 and "after the bootstrap read this recipe; rerun" in r.stderr, r.stderr
    assert _guard_runs(calls) == []
    r, calls, _ = _run_recipe(agent_project, tmp_path / "unset", unset=("BOOT_SHA",))
    assert r.returncode == 1 and "run the recipe through the bootstrap" in r.stderr, r.stderr
    assert _guard_runs(calls) == []


def test_the_bootstrap_and_the_recipe_use_the_fetched_commit(agent_project, tmp_path):
    github = (agent_project / "agents/skills/merge-work/references/github.md").read_text(encoding="utf-8")
    for mark in (BOOTSTRAP_MARK, RECIPE_MARK):
        block = _block(github, mark)
        assert 'git fetch --quiet origin "refs/heads/$default"' in block and "FETCH_HEAD^{commit}" in block
        assert "refs/remotes/origin" not in block, mark
    assert 'BOOT_SHA="$base" bash "$boot/block.sh"' in _block(github, BOOTSTRAP_MARK)


def test_the_reviewer_records_the_manifest_on_the_landed_head(agent_project):
    tiers = (agent_project / "agents/skills/orchestrate-work/references/review-tiers.md").read_text(encoding="utf-8")
    _anchor(tiers, r"After landing, the reviewer also records the reviewed-files manifest with the command below")
    _anchor(tiers, r"It reads `git diff --name-only -z`, so quotes, backslashes and tabs in a name stay literal")
    _anchor(tiers, r"This reconcile step is the only use of the live list: never make the manifest from it")
    assert 'python3 -I -B - "$work" "$HEAD" <<\'PY\' | diff - "$MANIFEST"' in tiers
    _anchor(tiers, r"if you set it, it must be outside the checkout")
    _anchor(tiers, r"hand off that exact path")
    _anchor(tiers, r"if they differ or the read fails, it reviews the difference first or does not post")
    _anchor(tiers, r"The two shas go in the file name, never in the file")
    _anchor(tiers, r"nobody makes it at merge time")
    review = (agent_project / "agents/skills/review-work/SKILL.md").read_text(encoding="utf-8")
    _anchor(review, r'The landing procedure \("Land the record, then post the status"\) in `orchestrate-work`\'s `references/review-tiers\.md`')
    _anchor(review, r"records the reviewed-files manifest on the landed head")
    _anchor(review, r"reconciles it with the live list and posts `agent-review` where the policy allows")
    _anchor(review, r"do neither here")


def test_the_docs_separate_the_local_floor_from_the_enforced_one(agent_project):
    policy = (agent_project / "docs/dev/explanation/merge-policy.md").read_text(encoding="utf-8")
    row = next(line for line in policy.splitlines() if line.startswith("| `agent` |"))
    _anchor(row, r"floor the reviewer computes locally with `python3 tools/review_tier\.py`")
    _anchor(row, r"enforces the floor it can compute from GitHub's file records")
    commands = (agent_project / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    row = next(line for line in commands.splitlines() if "`merge_guarded.py" in line)
    _anchor(row, r"not below the floor the guard computes from GitHub's file records")
    _anchor(row, r"head branches are kept after a merge \(when the token can read that setting\)")


def test_the_shipped_guard_tests_pass_in_a_generated_project(agent_project, tmp_path):
    project = shutil.copytree(agent_project, tmp_path / "p")
    target = project / "tools" / "tests"
    target.mkdir(parents=True)
    shutil.copyfile(SHIPPED_TESTS, target / SHIPPED_TESTS.name)
    r = py(project, "-m", "unittest", "discover", "-s", "tools/tests", "-p", SHIPPED_TESTS.name)
    assert r.returncode == 0, r.stderr[-3000:]
    ran = re.search(r"^Ran (\d+) tests?", r.stderr, re.M)
    assert ran and int(ran.group(1)) >= 80 and "skipped" not in r.stderr, r.stderr[-1000:]


@pytest.mark.parametrize("answers", [{"profile": "lean", "merge_policy": "agent"},
                                     {"profile": "lean", "merge_policy": "owner"}],
                         ids=["lean-agent", "lean-owner"])
def test_a_project_without_the_github_module_has_no_guard(tmp_path, answers):
    project = generate(tmp_path / "p", **answers)
    assert not (project / "tools/merge_guarded.py").exists()
    for rel in GUARD_ROWS:
        assert "merge_guarded.py" not in (project / rel).read_text(encoding="utf-8"), rel
    assert py(project, "tools/check.py", "--strict").returncode == 0


def test_cutting_the_github_module_removes_the_guard_and_its_rows(agent_project, tmp_path):
    project = shutil.copytree(agent_project, tmp_path / "p")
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
