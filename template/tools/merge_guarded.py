#!/usr/bin/env python3
"""Merge a pull request only when every machine condition holds; otherwise say why and merge nothing.

Usage:
  python3 tools/merge_guarded.py <PR number> <reviewed head sha> <reviewed files file>

The files file lists the changed paths the reviewer saw, one per line:
  gh api --paginate repos/<owner>/<repo>/pulls/<N>/files --jq '.[].filename' | sort > reviewed-files.txt
A file name with a newline or carriage return cannot be written that way, so the guard refuses it.

Conditions, in order (each refusal exits 2 and merges nothing):
  1. the PR is open, not a draft, and its head is a branch of this repository, never a fork. The repository and
     its default branch come from `gh repo view`, never from the PR;
  2. its base is the default branch and its head is the reviewed commit;
  3. its changed-file list equals the reviewed list and has fewer than 3000 entries (GitHub stops listing there);
  4. the head commit of the default branch holds `.copier-answers.yml` with exactly one top-level
     `merge_policy:` line naming `agent` or `owner`, and a non-empty sensitive-path list
     (`.github/sensitive-paths.txt` when that commit has one, else `agents/sensitive-paths.txt`, the order
     `review_tier.py` uses). Both are read through the GitHub contents API at that commit, never from the PR
     or the local checkout;
  5. the latest run of every check on the head is completed success, neutral or skipped, and the required
     check `check` from GitHub Actions is completed success;
  6. the `agent-review` commit status on exactly that head is success, its description names `tier=<0|1|2>`
     and `reviewer=<vendor>/<model>`, and the tier is not below the floor that `review_tier.compute_tier`
     gives for GitHub's changed files. A rename is a deletion plus an addition, and a renamed or copied file
     is judged by its old and its new path. GitHub gives no line count for a binary file, so it counts as
     0 lines here (at least Tier 1 unless its name ends in `.md`); `review_tier.py`, which reads git's diff,
     counts it as Tier 2 and is the stricter of the two;
  7. mergeable_state is clean (polled while GitHub reads it as unknown or null).
Then it merges with a merge commit pinned to the head, the message ending `Merged-under: merge_policy=<policy>`,
and checks that the merge commit has two parents (the second is the head), that the head branch is gone and
that `check` is green on the merge commit.

Under `agent` the orchestrator merges through this guard. Under `owner` it is optional: the guard cannot see the
owner's grant, so run it only after the owner granted that merge.

Exit codes: 0 merged and verified; 2 refused, nothing merged; 1 a read or call failed (after a failed merge
call, read the PR before retrying: it may have merged); 3 merged, but a post-merge check failed (do not retry).

Polling, from the environment: MERGEABLE_POLLS (12), MERGEABLE_SLEEP (10), MAIN_CI_POLLS (60),
MAIN_CI_SLEEP (10), BRANCH_DELETE_POLLS (10), BRANCH_DELETE_SLEEP (3); sleeps are in seconds.
Needs an authenticated `gh` and a clone of the repository (for `gh repo view`). The guard never approves,
never creates a review or a status and never reads a secret: its one write is the merge call.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_tier import DEFAULT_SENSITIVE, Change, compute_tier, parse_patterns  # noqa: E402

# The required check. It is the job id in `.github/workflows/check.yml` and the first status context in
# `.github/rulesets/protect-default-branch.json`; rename all three together.
REQUIRED_CHECK = "check"
GITHUB_ACTIONS_APP_ID = 15368  # the GitHub Actions app on github.com, which runs `check`
REVIEW_CONTEXT = "agent-review"
POLICIES = ("agent", "owner")
ANSWERS_FILE = ".copier-answers.yml"
FILE_LIST_CAP = 3000  # GitHub lists at most 3000 files of a pull request
GREEN = ("success", "neutral", "skipped")
NOT_FOUND = "gh: Not Found (HTTP 404)"
GH_TIMEOUT = 120
SHA = re.compile(r"[0-9a-f]{40}")
POLLS = {
    "MERGEABLE_POLLS": 12, "MERGEABLE_SLEEP": 10, "MAIN_CI_POLLS": 60, "MAIN_CI_SLEEP": 10,
    "BRANCH_DELETE_POLLS": 10, "BRANCH_DELETE_SLEEP": 3,
}
# GitHub's file status -> git's letter, as review_tier.Change expects.
GITHUB_STATUS = {"added": "A", "removed": "D", "modified": "M", "renamed": "R", "copied": "C",
                 "changed": "T", "unchanged": "M"}
USAGE = "usage: merge_guarded.py <PR number> <reviewed head sha> <reviewed files file>"


@dataclass(frozen=True)
class GhResult:
    returncode: int
    stdout: str
    stderr: str


def run_gh(args: list[str]) -> GhResult:
    """The one place the guard runs `gh`. Tests pass a fake in its place."""
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=GH_TIMEOUT)
    except FileNotFoundError:
        return GhResult(127, "", "gh is not installed")
    except (OSError, subprocess.SubprocessError) as exc:
        return GhResult(1, "", f"cannot run gh: {exc}")
    return GhResult(proc.returncode, proc.stdout, proc.stderr)


class Stop(Exception):
    """Ends the run with an exit code and one line for stderr."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def refuse(message: str) -> Stop:
    return Stop(2, f"REFUSE: {message}")


def fail(message: str) -> Stop:
    return Stop(1, f"ERROR: {message}")


def after_merge(message: str) -> Stop:
    return Stop(3, f"ERROR: {message}")


# ------------------------------------------------------------------- parsing
def json_values(text: str) -> list:
    """Every JSON value in `text`: `gh api --paginate` prints one value per page, back to back."""
    decoder = json.JSONDecoder()
    values, index = [], 0
    while True:
        while index < len(text) and text[index] in " \t\r\n":
            index += 1
        if index == len(text):
            return values
        value, index = decoder.raw_decode(text, index)
        values.append(value)


def parse_merge_policy(text: str) -> str:
    """The `merge_policy` answer: exactly one top-level line, `agent` or `owner`, optionally quoted. ValueError else."""
    lines = [line for line in re.split(r"\r\n|\r|\n", text) if line.startswith("merge_policy:")]
    if len(lines) != 1:
        raise ValueError(f"{ANSWERS_FILE} has {len(lines)} top-level merge_policy lines, not exactly one")
    value = lines[0][len("merge_policy:"):].strip(" \t")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    if value not in POLICIES:
        raise ValueError(f"merge_policy in {ANSWERS_FILE} is {value!r}, not one of {', '.join(POLICIES)}")
    return value


def changes_from_github(files: list[dict]) -> list[Change]:
    """GitHub's changed files as review_tier changes. ValueError for a file status the guard cannot judge."""
    changes = []
    for item in files:
        status = GITHUB_STATUS.get(item.get("status"))
        if status is None:
            raise ValueError(f"{item.get('filename')!r} has the file status {item.get('status')!r}, which the guard cannot judge")
        changes.append(Change(status, item["filename"], item.get("previous_filename") or None,
                              item.get("additions") or 0, item.get("deletions") or 0))
    return changes


def tier_floor(files: list[dict], sensitive_text: str) -> dict:
    """The minimum tier of GitHub's changed files, from `review_tier.compute_tier`. Pure: no calls."""
    return compute_tier(changes_from_github(files), parse_patterns(sensitive_text))


def review_tier_of(description: str) -> int:
    """The tier an `agent-review` description names. ValueError when it names none, several, or no reviewer."""
    text = description.lower()
    tiers = re.findall(r"(?<![a-z0-9_])tier=([0-9]*)", text)
    if len(tiers) != 1 or tiers[0] not in ("0", "1", "2"):
        raise ValueError("the agent-review description does not name exactly one tier=0, tier=1 or tier=2")
    if not re.search(r"(?<![a-z0-9_])reviewer=[^\s/]+/\S+", text):
        raise ValueError("the agent-review description does not name reviewer=<vendor>/<model>")
    return int(tiers[0])


def _latest(runs: list[dict]) -> dict | None:
    return max(runs, key=lambda run: run.get("id") or 0) if runs else None


def _app_id(run: dict) -> int:
    app = run.get("app")
    return (app.get("id") or 0) if isinstance(app, dict) else 0


def required_check_state(runs: list[dict]) -> str:
    """`<status> <conclusion>` of the latest `check` run from GitHub Actions, or `none`."""
    run = _latest([r for r in runs if r.get("name") == REQUIRED_CHECK and _app_id(r) == GITHUB_ACTIONS_APP_ID])
    return "none" if run is None else f"{run.get('status')} {run.get('conclusion')}"


def checks_not_green(runs: list[dict]) -> list[str]:
    """Names of checks whose latest run (per name and app) is not completed success, neutral or skipped."""
    groups: dict[tuple, list[dict]] = {}
    for run in runs:
        groups.setdefault((run.get("name"), _app_id(run)), []).append(run)
    bad = []
    for (name, _app), group in sorted(groups.items(), key=lambda item: (str(item[0][0]), item[0][1])):
        run = _latest(group)
        if run.get("status") != "completed" or run.get("conclusion") not in GREEN:
            bad.append(f"{name} ({run.get('status')} {run.get('conclusion')})")
    return bad


# -------------------------------------------------------------------- guard
class Guard:
    def __init__(self, gh: Callable[[list[str]], GhResult] = run_gh, sleep: Callable[[float], None] = time.sleep,
                 environ: dict | None = None, out=None, err=None):
        self.gh_runner = gh
        self.sleep = sleep
        self.environ = os.environ if environ is None else environ
        self.out = out or sys.stdout
        self.err = err or sys.stderr

    def say(self, line: str) -> None:
        print(line, file=self.out)

    def gh(self, *args: str) -> GhResult:
        return self.gh_runner(list(args))

    def read_json(self, what: str, *args: str, on_error: Callable[[str], Stop] = fail):
        res = self.gh(*args)
        if res.returncode != 0:
            raise on_error(f"cannot read {what}: {_last_line(res.stderr)}")
        try:
            values = json_values(res.stdout)
        except ValueError as exc:
            raise on_error(f"cannot parse {what}: {exc}") from exc
        if "--paginate" in args:
            return values
        if len(values) != 1:
            raise on_error(f"cannot parse {what}: expected one JSON value")
        return values[0]

    def poll_settings(self) -> dict[str, float]:
        settings = {}
        for name, default in POLLS.items():
            raw = self.environ.get(name, str(default))
            if name.endswith("_POLLS"):
                if not re.fullmatch(r"[1-9][0-9]*", raw):
                    raise refuse(f"{name} must be a positive integer")
                settings[name] = int(raw)
            else:
                if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", raw):
                    raise refuse(f"{name} must be a number of seconds")
                settings[name] = float(raw)
        return settings

    # -- the run
    def run(self, argv: list[str]) -> int:
        try:
            self._run(argv)
        except Stop as stop:
            print(stop.message, file=self.err)
            return stop.code
        return 0

    def _run(self, argv: list[str]) -> None:
        if argv in (["-h"], ["--help"]):
            self.say(__doc__.strip())
            return
        if len(argv) != 3 or not re.fullmatch(r"[0-9]+", argv[0]):
            raise refuse(USAGE)
        number, expect, files_file = argv
        if not SHA.fullmatch(expect):
            raise refuse("the reviewed head must be a full 40-character lowercase sha")
        if not files_file or not Path(files_file).is_file():
            raise refuse(f"the reviewed files file is missing: {files_file or '<empty>'}")
        knobs = self.poll_settings()
        try:
            reviewed = Path(files_file).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise refuse(f"cannot read the reviewed files file as UTF-8: {exc}") from exc

        # The repository and its default branch, from the local clone's GitHub remote, never from the PR.
        repo_info = self.read_json("the repository", "repo", "view", "--json", "nameWithOwner,defaultBranchRef")
        repo = repo_info.get("nameWithOwner") if isinstance(repo_info, dict) else None
        default = _obj(_obj(repo_info).get("defaultBranchRef")).get("name")
        if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise fail(f"cannot read the repository name from gh repo view: {repo!r}")
        if not isinstance(default, str) or not default or any(c in default for c in "\r\n"):
            raise fail(f"cannot read the default branch from gh repo view: {default!r}")
        api = f"repos/{repo}"

        # 1. The PR. Refuse a closed or draft PR at once; poll only mergeable_state, which GitHub computes lazily.
        pr, state, draft, mergeable = {}, "", False, "null"
        for attempt in range(1, knobs["MERGEABLE_POLLS"] + 1):
            pr = self.read_json(f"PR #{number}", "api", f"{api}/pulls/{number}")
            if not isinstance(pr, dict):
                raise fail("cannot parse the PR")
            state, draft = pr.get("state") or "", pr.get("draft") or False
            if state != "open":
                raise refuse("the PR is not open")
            if draft is not False:
                raise refuse("the PR is a draft")
            mergeable = pr.get("mergeable_state") or "null"
            if mergeable not in ("unknown", "null"):
                break
            if attempt < knobs["MERGEABLE_POLLS"]:
                self.sleep(knobs["MERGEABLE_SLEEP"])
        base = _obj(pr.get("base")).get("ref") or ""
        head_info = _obj(pr.get("head"))
        head = head_info.get("sha") or ""
        head_ref = head_info.get("ref") or ""
        head_repo = _obj(head_info.get("repo")).get("full_name") or ""
        head_label = head_info.get("label") or ""
        title = pr.get("title") or ""
        self.say(f"#{number} state={state} draft={str(draft).lower()} base={base} head={head[:7]} "
                 f"mergeable_state={mergeable}")
        if head_repo.lower() != repo.lower():
            raise refuse(f"the head is {head_repo or '<deleted>'}, not a branch of {repo}; "
                         "an agent merge only covers this repository's own branches")
        if base != default:
            raise refuse(f"the base is {base}, not the default branch {default}")
        if head != expect:
            raise refuse(f"the head is {head}, not the reviewed {expect}")
        if not head_ref:
            raise refuse("the PR head has no branch name")

        # 2. The changed files must be the reviewed ones. A newline in a name would split it into two lines.
        pages = self.read_json("the PR files", "api", "--paginate", f"{api}/pulls/{number}/files?per_page=100")
        files = [item for page in pages for item in (page if isinstance(page, list) else [page])]
        for item in files:
            if not (isinstance(item, dict) and isinstance(item.get("filename"), str) and item["filename"]
                    and all(isinstance(item.get(k, 0), int) and not isinstance(item.get(k, 0), bool)
                            and item.get(k, 0) >= 0 for k in ("additions", "deletions"))
                    and isinstance(item.get("previous_filename", ""), (str, type(None)))):
                raise fail(f"cannot parse the PR files: {item!r}"[:300])
        names = [item["filename"] for item in files]
        if any("\n" in name or "\r" in name for name in names):
            raise refuse("a changed file name contains a newline or carriage return, "
                         "so the file list cannot be compared line by line")
        expected = reviewed.split("\n")
        if expected and expected[-1] == "":
            expected.pop()
        if sorted(expected) != sorted(names):
            print("--- reviewed files (expected)", *sorted(expected), "--- live files", *sorted(names),
                  sep="\n", file=self.err)
            raise refuse("the changed-file list differs from the reviewed list")
        if len(names) >= FILE_LIST_CAP:
            raise refuse(f"the PR changes {FILE_LIST_CAP} or more files; GitHub truncates the file list there, "
                         "so it cannot be reviewed this way")
        self.say(f"files: {len(names)} reviewed")

        # 3. Policy and sensitive paths from the default branch's head commit, not from the PR or this checkout.
        ref = self.read_json(f"the default branch {default}", "api", f"{api}/git/ref/heads/{quote(default, safe='/')}")
        default_sha = _obj(_obj(ref).get("object")).get("sha")
        if not isinstance(default_sha, str) or not SHA.fullmatch(default_sha):
            raise fail(f"cannot resolve the default branch {default} to a commit")
        answers = self.read_trusted(api, ANSWERS_FILE, default_sha)
        if answers is None:
            raise refuse(f"{ANSWERS_FILE} is missing on the default branch, so the merge policy is unknown")
        try:
            policy = parse_merge_policy(answers)
        except ValueError as exc:
            raise refuse(f"{exc} (default branch {default_sha[:7]})") from exc
        self.say(f"policy: merge_policy={policy} (default branch {default_sha[:7]})")
        if policy == "owner":
            self.say("policy owner: this guard cannot verify the owner's grant. Run it only after the owner "
                     "granted this merge in their own words; it checks the machine conditions, not the grant.")
        sensitive_name, sensitive_text = None, None
        for name in DEFAULT_SENSITIVE:
            sensitive_text = self.read_trusted(api, name, default_sha)
            if sensitive_text is not None:
                sensitive_name = name
                break
        if sensitive_text is None:
            raise refuse(f"no sensitive-path list ({' or '.join(DEFAULT_SENSITIVE)}) on the default branch")
        if not parse_patterns(sensitive_text):
            raise refuse(f"the sensitive-path list {sensitive_name} on the default branch is empty")
        try:
            floor = tier_floor(files, sensitive_text)
        except ValueError as exc:
            raise refuse(str(exc)) from exc
        self.say(f"tier floor: {floor['tier']} ({floor['lines']} changed lines, {len(floor['sensitive'])} sensitive "
                 f"path(s), {len(floor['non_markdown'])} non-markdown file(s); list {sensitive_name})")

        # 4. Checks: the latest run of each check is green, and the required check is completed success.
        pages = self.read_json("the check runs", "api", "--paginate", f"{api}/commits/{head}/check-runs?per_page=100")
        runs = []
        for page in pages:
            if not isinstance(page, dict) or not isinstance(page.get("check_runs", []), list):
                raise fail("cannot parse the check runs")
            runs += [run for run in page.get("check_runs", []) if isinstance(run, dict)]
        bad = checks_not_green(runs)
        self.say(f"checks not green: {len(bad)}")
        if bad:
            raise refuse(f"the latest run of a check is not completed green, neutral or skipped: {', '.join(bad)}")
        required = required_check_state(runs)
        self.say(f"head {REQUIRED_CHECK}: {required}")
        if required != "completed success":
            raise refuse(f"{REQUIRED_CHECK} on the head is {required}, not completed success")

        # 5. The reviewer's commit status on exactly this head.
        status = self.read_json("the commit statuses", "api", f"{api}/commits/{head}/status?per_page=100")
        if not isinstance(status, dict) or not isinstance(status.get("statuses", []), list):
            raise fail("cannot parse the commit statuses")
        review = _latest([s for s in status.get("statuses", [])
                          if isinstance(s, dict) and s.get("context") == REVIEW_CONTEXT])
        review_state = (review or {}).get("state") or ""
        description = (review or {}).get("description") or ""
        if review_state != "success":
            raise refuse(f"the {REVIEW_CONTEXT} status on the head is {review_state or 'missing'}, not success")
        if not description:
            raise refuse(f"the {REVIEW_CONTEXT} status has no description; it must name the tier and the reviewer")
        try:
            tier = review_tier_of(description)
        except ValueError as exc:
            raise refuse(str(exc)) from exc
        if tier < floor["tier"]:
            raise refuse(f"the {REVIEW_CONTEXT} tier {tier} is below the computed floor {floor['tier']}: "
                         + "; ".join(floor["reasons"]))
        self.say(f"{REVIEW_CONTEXT}: {description}")

        # 6. mergeable_state, from the last PR read.
        if mergeable != "clean":
            raise refuse(f"mergeable_state is {mergeable}, not clean")

        # 7. Merge, pinned to the head, with the audit trailer.
        owner_login = repo.split("/", 1)[0]
        label = head_label or f"{owner_login}:{head_ref}"
        message = f"{title}\n\nMerged-under: merge_policy={policy}"
        res = self.gh("api", "-X", "PUT", f"{api}/pulls/{number}/merge", "-f", "merge_method=merge",
                      "-f", f"sha={head}", "-f", f"commit_title=Merge pull request #{number} from {label.replace(':', '/', 1)}",
                      "-f", f"commit_message={message}")
        if res.returncode != 0:
            raise fail(f"the merge call failed: {_last_line(res.stderr)}; read the PR before retrying")
        try:
            values = json_values(res.stdout)
        except ValueError:
            values = []
        merge = values[0] if len(values) == 1 else None
        if not isinstance(merge, dict) or not isinstance(merge.get("merged"), bool):
            raise fail("cannot parse the merge response; read the PR before retrying")
        if merge["merged"] is not True:
            raise refuse(f"GitHub did not merge: {merge.get('message') or 'no message'}")
        merge_sha = merge.get("sha")
        if not isinstance(merge_sha, str) or not SHA.fullmatch(merge_sha):
            raise after_merge("the merge response has no merge commit sha")
        self.say(f"merged as {merge_sha}")
        self.verify(api, head, head_ref, merge_sha, knobs)
        self.say(f"DONE: #{number} merged as {merge_sha}, branch deleted, {REQUIRED_CHECK} green on {default}")

    def read_trusted(self, api: str, path: str, sha: str) -> str | None:
        """A regular file at a commit, through the contents API, or None when the commit has no such file."""
        res = self.gh("api", f"{api}/contents/{quote(path, safe='/')}?ref={sha}")
        if res.returncode != 0:
            if res.stderr.rstrip("\n") == NOT_FOUND:
                return None
            raise fail(f"cannot read {path} from the default branch: {_last_line(res.stderr)}")
        try:
            values = json_values(res.stdout)
        except ValueError as exc:
            raise fail(f"cannot parse {path} from the default branch: {exc}") from exc
        item = values[0] if len(values) == 1 else None
        if not isinstance(item, dict) or item.get("type") != "file" or item.get("path") != path:
            raise refuse(f"{path} on the default branch is not a regular file")
        if item.get("encoding") != "base64" or not isinstance(item.get("content"), str):
            raise refuse(f"{path} on the default branch is too large or not base64-encoded")
        try:
            return base64.b64decode(item["content"]).decode("utf-8")
        except (binascii.Error, ValueError) as exc:
            raise refuse(f"{path} on the default branch is not UTF-8 text: {exc}") from exc

    def verify(self, api: str, head: str, head_ref: str, merge_sha: str, knobs: dict) -> None:
        """Post-merge: two parents, the head branch gone, the required check green on the merge commit."""
        commit = self.read_json("the merge commit", "api", f"{api}/commits/{merge_sha}", on_error=after_merge)
        parents = commit.get("parents") if isinstance(commit, dict) else None
        if not isinstance(parents, list) or len(parents) != 2:
            raise after_merge(f"the merge commit has {len(parents) if isinstance(parents, list) else 'no'} parents, not 2")
        if not isinstance(parents[1], dict) or parents[1].get("sha") != head:
            raise after_merge(f"the merge commit's second parent is not the reviewed head {head}")
        self.say("merge commit parents: 2")

        # GitHub deletes a merged branch asynchronously: poll until the ref reads exactly as not found.
        ref_url = f"{api}/git/ref/heads/{quote(head_ref, safe='/')}"
        res = None
        for attempt in range(1, knobs["BRANCH_DELETE_POLLS"] + 1):
            res = self.gh("api", ref_url)
            if res.returncode != 0 and res.stderr.rstrip("\n") == NOT_FOUND:
                break
            if attempt < knobs["BRANCH_DELETE_POLLS"]:
                self.sleep(knobs["BRANCH_DELETE_SLEEP"])
        if res.returncode == 0:
            raise after_merge(f"the branch {head_ref} still exists")
        if res.stderr.rstrip("\n") != NOT_FOUND:
            raise after_merge(f"cannot verify the branch was deleted: {_last_line(res.stderr)}")
        self.say(f"branch deleted: {head_ref}")

        state = "none"
        for attempt in range(1, knobs["MAIN_CI_POLLS"] + 1):
            pages = self.read_json("the default branch CI", "api", "--paginate",
                                   f"{api}/commits/{merge_sha}/check-runs?per_page=100", on_error=after_merge)
            runs = [run for page in pages if isinstance(page, dict)
                    for run in (page.get("check_runs") or []) if isinstance(run, dict)]
            state = required_check_state(runs)
            self.say(f"default branch {REQUIRED_CHECK}: {state}")
            if state == "completed success":
                return
            if state.startswith("completed "):
                raise after_merge(f"{REQUIRED_CHECK} on the merge commit is {state}")
            if attempt < knobs["MAIN_CI_POLLS"]:
                self.sleep(knobs["MAIN_CI_SLEEP"])
        raise after_merge(f"{REQUIRED_CHECK} on the merge commit did not finish green ({state})")


def _obj(value) -> dict:
    return value if isinstance(value, dict) else {}


def _last_line(text: str) -> str:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else "no message"


def main(argv: list[str] | None = None) -> int:
    return Guard().run(sys.argv[1:] if argv is None else argv)


if __name__ == "__main__":
    sys.exit(main())
