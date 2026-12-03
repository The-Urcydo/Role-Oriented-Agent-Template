#!/usr/bin/env python3
"""Merge a pull request only when every machine condition holds; otherwise say why and merge nothing.

Usage, from a clean checkout of the default branch's head, never from the item branch:
  python3 -I -B tools/merge_guarded.py [--owner-granted] <PR number> <reviewed head sha> <reviewed files file>
Run it from a clean, trusted checkout at the head of the default branch (a fresh clone or a worktree there,
with nothing modified or untracked in tools/): the pull request's code must never be what runs. `-I` ignores
PYTHONPATH, the user site and the current directory; the guard puts its own folder on sys.path itself, so it
imports only its own `review_tier.py` and `_lib.py`. `-B` writes no bytecode into the checkout. The Python
installation and its system site are trusted prerequisites.
Running the guard grants no authority: it checks conditions and makes one merge call. Whether a merge is
allowed, and who authorizes it, is decided by the project's merge procedure (`AGENTS.md`, the merge-work skill);
the guard only refuses a merge that fails a machine condition below. `--owner-granted` is required when the
trusted policy is `owner` and refused under `agent`: under `owner` it only records a grant the caller already
has from the owner, which the guard cannot check.

Source consistency check: the guard compares the bytes of its own file, `review_tier.py` and `_lib.py` with the
default branch's head and refuses if they differ. It runs after Python has imported them, so it catches a run
from the wrong checkout but cannot undo code that already ran: the isolation comes from the fresh trusted
checkout and `-I`.

The files file is the reviewed-files manifest: the paths of the diff the reviewer reviewed. Format: UTF-8 text,
one repository-relative path per line, in any order, no blank lines, no duplicates, no carriage returns and
nothing else (no header, comment, quotes or escapes: a name is written literally, so quotes, backslashes, tabs
and non-ASCII characters stay as they are). A renamed or copied file is listed by its new path only. Record it
when the review is done, from the reviewed commits: read the names from `git diff --name-only -z
<base>...<head>` (NUL-separated, so git quotes nothing), split on NUL and write each name followed by a line
feed (`\\n`). The reader also accepts a last path with no final line feed. If git and GitHub pair a rename
differently the lists differ and the guard refuses; do not edit the file to make them match. Never make it
from the pull request's live file list: the guard compares that list with the manifest, so a list made from it
proves nothing. A name with a newline or carriage return cannot be written in this format, so the guard
refuses such a pull request, and a renamed or copied file whose previous name has one (no reader matches it
the same way); a manifest that is not valid UTF-8 is refused too.

Before it reads the PR, it needs: the repository and its default branch from `gh repo view` (never from the
PR); a default branch named `main`, the branch `.github/workflows/check.yml` runs push CI on
(CI_PUSH_BRANCH; change both together); automatic deletion of head branches, unless the repository
settings hide it; and the source consistency check above. Then, in order (each refusal exits 2):
  1. the PR is open, not a draft, and its head is a branch of this repository, never a fork;
  2. its base is the default branch and its head is the reviewed commit;
  3. its changed-file list equals the reviewed list, has fewer than 3000 entries (GitHub stops listing there)
     and as many distinct paths as the PR's `changed_files` count;
  4. the head commit of the default branch holds `.copier-answers.yml` with exactly one top-level
     `merge_policy` line whose value is `agent` or `owner` (the key and the value may each be quoted with single
     or double quotes, as Copier writes them), and a non-empty sensitive-path list
     (`.github/sensitive-paths.txt` when that commit has one, else `agents/sensitive-paths.txt`, the order
     `review_tier.py` uses). Every trusted file is found in that commit's git tree, must be a regular file
     (mode 100644 or 100755, never a symlink) and is read as a blob, never from the PR or the local checkout.
     The list must use only the pattern forms `review_tier.py` documents: a pattern holding the reserved text
     `__DOUBLESTAR__` is not supported (write `**` to cross directories, or rename the path), and a line holding
     whitespace other than spaces and tabs (a no-break space, a vertical tab, a form feed, a carriage return
     inside a line; a CR that ends a line or the file is fine), or a byte-order mark, is refused: retype the
     line with plain spaces. A pattern that matches the empty path (`*`, `**` and the like) is refused too:
     a file without an old path would be judged differently by different readers. Under `owner`,
     `--owner-granted` must be given; under `agent` it must not;
  5. the latest run of every check on the head is completed success, neutral or skipped, and the required
     check `check` from GitHub Actions is completed success;
  6. the `agent-review` commit status on exactly that head is success, its description names `tier=<0|1|2>`
     and `reviewer=<vendor>/<model>`, and the tier is not below the floor that `review_tier.compute_tier`
     gives for GitHub's changed files. A rename is a deletion plus an addition, and a renamed or copied file
     is judged by its old and its new path. GitHub gives no line count for a binary file, so it counts as
     0 lines here (at least Tier 1 unless its name ends in `.md`); `review_tier.py`, which reads git's diff,
     counts it as Tier 2 and is the stricter of the two;
  7. mergeable_state is clean (polled while GitHub reads it as unknown or null).
Right before the merge it reads the PR and the head commit of the branch it named at startup again. The PR must
still pass every PR condition (open, not a draft, the same head repository, branch and commit, the same base,
as many changed files, and mergeable_state clean, polled again while unknown), and that branch's head must not
have moved; otherwise it refuses: rerun it then. It does not read again which branch is the default, so it does
not detect a change of the default branch during its own run.
Then it merges with a merge commit pinned to the head, the message ending `Merged-under: merge_policy=<policy>`,
and checks that the PR reads merged into the default branch, that the merge commit has two parents (the
second is the head), that the head branch is gone and that `check` is green on the merge commit.

The guard replaces no step of the merge procedure and adds no permission to it. Under `owner` it cannot see the
owner's grant, so run it only after the owner granted that merge.

Exit codes: 0 merged and verified; 2 refused, nothing merged (also when GitHub answers `merged: false`); 1 a
read or call failed, including the merge call itself (read the PR before retrying: it may have merged);
3 the merge call went through but the outcome is uncertain or incomplete: its response could not be parsed or
has no `merged` flag or merge commit sha, or a check after the merge failed. After 3 read the PR before doing
anything else, and do not retry.

Polling, from the environment: MERGEABLE_POLLS (12), MERGEABLE_SLEEP (10), MAIN_CI_POLLS (60),
MAIN_CI_SLEEP (10), BRANCH_DELETE_POLLS (10), BRANCH_DELETE_SLEEP (3); sleeps are in seconds.
Needs an authenticated `gh` and a clone of the repository (for `gh repo view`). The guard never approves,
never creates a review or a status and never reads a secret: its one write is the merge call.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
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

# Under `python3 -I` the script's folder is not on sys.path: put it first, from this file, so the guard imports its
# own review_tier.py and _lib.py and nothing that PYTHONPATH or the current directory offers.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_tier import DEFAULT_SENSITIVE, Change, compute_tier, matches, parse_patterns  # noqa: E402

# The required check. It is the job id in `.github/workflows/check.yml` and the first status context in
# `.github/rulesets/protect-default-branch.json`; rename all three together.
REQUIRED_CHECK = "check"
# The branch `.github/workflows/check.yml` runs push CI on; the guard needs `check` on the merge commit there.
CI_PUSH_BRANCH = "main"
GITHUB_ACTIONS_APP_ID = 15368  # the GitHub Actions app on github.com, which runs `check`
REVIEW_CONTEXT = "agent-review"
POLICIES = ("agent", "owner")
ANSWERS_FILE = ".copier-answers.yml"
# The guard's source: the source consistency check compares these files with the default branch's head.
SELF_FILES = ("tools/merge_guarded.py", "tools/review_tier.py", "tools/_lib.py")
REGULAR_MODES = ("100644", "100755")
FILE_LIST_CAP = 3000  # GitHub lists at most 3000 files of a pull request
GREEN = ("success", "neutral", "skipped")
NOT_FOUND = "gh: Not Found (HTTP 404)"
GH_TIMEOUT = 120
SHA = re.compile(r"[0-9a-f]{40}")
POLICY_LINE = re.compile(r"""(?:merge_policy|"merge_policy"|'merge_policy'): (agent|owner|'agent'|'owner'|"agent"|"owner")[ \t]*""")
POLLS = {
    "MERGEABLE_POLLS": 12, "MERGEABLE_SLEEP": 10, "MAIN_CI_POLLS": 60, "MAIN_CI_SLEEP": 10,
    "BRANCH_DELETE_POLLS": 10, "BRANCH_DELETE_SLEEP": 3,
}
# GitHub's file status -> git's letter, as review_tier.Change expects.
GITHUB_STATUS = {"added": "A", "removed": "D", "modified": "M", "renamed": "R", "copied": "C",
                 "changed": "T", "unchanged": "M"}
USAGE = "usage: merge_guarded.py [--owner-granted] <PR number> <reviewed head sha> <reviewed files file>"
OWNER_GRANTED = "--owner-granted"
AMBIGUOUS_TEXT = "__DOUBLESTAR__"  # reserved text: not supported inside a sensitive-path pattern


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


KEY_LINE = re.compile(r"""(["']?)merge_policy\1[ \t]*:""")
# Characters a YAML loader reads as line breaks besides CR and LF: NEL, LINE SEPARATOR, PARAGRAPH SEPARATOR.
YAML_ONLY_BREAKS = ("\x85", "\u2028", "\u2029")
UNSUPPORTED_TOP_LEVEL = ("---", "...", "%", "{", "[", "!", "&", "*", "<<", "|", ">", "@", "`")


def parse_merge_policy(text: str) -> str:
    """The `merge_policy` answer. A candidate is a top-level line (column 0) whose key, quoted or not, is
    `merge_policy`; exactly one must exist, and it must be `merge_policy: agent` or `merge_policy: owner` (the value
    may be quoted). A top-level `?` complex key is refused. Values and indented lines may mention the word.
    ValueError else."""
    if "\ufeff" in text:
        raise ValueError(f"{ANSWERS_FILE} holds a byte-order mark, which could hide a key: save it as plain UTF-8")
    breaks = sorted({c for c in text if c in YAML_ONLY_BREAKS})
    if breaks:
        raise ValueError(f"{ANSWERS_FILE} holds {', '.join(f'U+{ord(c):04X}' for c in breaks)}, which YAML reads as a "
                         "line break and this parser does not: save it with plain line ends")
    lines = re.split(r"\r\n|\r|\n", text)
    if any(line == "?" or line.startswith(("? ", "?\t")) for line in lines):
        raise ValueError(f"{ANSWERS_FILE} uses a complex key (`? `), which the guard does not read")
    if any(line.startswith(UNSUPPORTED_TOP_LEVEL) for line in lines):
        raise ValueError(f"{ANSWERS_FILE} uses a document marker, a directive, a flow collection, a tag, an anchor, "
                         "an alias or a merge key at the top level, which the guard does not read")
    for line in lines:
        quoted = re.match(r"""(["'])(.*?)\1[ \t]*:""", line)
        if line[:1] and line[0] in "\"'" and (not quoted or "\\" in quoted.group(2) or "''" in line.split(":", 1)[0]):
            raise ValueError(f"{ANSWERS_FILE} has a quoted top-level key with an escape ({line.split(':', 1)[0]!r}), "
                             "which the guard does not read")
    candidates = [index for index, line in enumerate(lines) if KEY_LINE.match(line)]
    if len(candidates) != 1:
        raise ValueError(f"{ANSWERS_FILE} has {len(candidates)} top-level merge_policy keys, not exactly one")
    line = lines[candidates[0]]
    match = POLICY_LINE.fullmatch(line)
    if not match:
        raise ValueError(f"the merge_policy line in {ANSWERS_FILE} is {line!r}, not "
                         "`merge_policy: agent` or `merge_policy: owner`")
    following = next((later for later in lines[candidates[0] + 1:] if later.strip(" \t")), "")
    if following[:1] in (" ", "\t"):
        raise ValueError(f"the merge_policy value in {ANSWERS_FILE} continues on an indented line "
                         f"({following.strip()!r}), so it is not the plain value `agent` or `owner`")
    return match.group(1).strip("'\"")


def ambiguous_patterns(sensitive_text: str) -> list[str]:
    """Patterns holding the reserved text `__DOUBLESTAR__`, which no pattern form supports."""
    return [pattern for pattern in parse_patterns(sensitive_text) if AMBIGUOUS_TEXT in pattern]


def sensitive_list_problem(sensitive_text: str) -> str | None:
    """Why a sensitive-path list could be read in more than one way, or None.

    `parse_patterns` splits lines with `str.splitlines()` and trims with `str.strip()`, which treat Unicode
    whitespace (a no-break space, a vertical tab, a form feed, U+2028 and more) as space or a line break; a
    plain shell reader of the same file does not. A list that holds such a character, a lone carriage return
    or a byte-order mark is refused, so every reader sees the same patterns. Spaces, tabs, a CR before the LF,
    comments and blank lines read the same everywhere."""
    if sensitive_text.startswith("\ufeff"):
        return "it starts with a byte-order mark: save it as plain UTF-8"
    for number, line in enumerate(sensitive_text.split("\n"), start=1):
        body = line[:-1] if line.endswith("\r") else line
        odd = sorted({c for c in body if (c.isspace() and c not in " \t") or c == "\ufeff"})
        if odd:
            names = ", ".join(f"U+{ord(c):04X}" for c in odd)
            return (f"line {number} holds whitespace other than spaces and tabs, or a byte-order mark ({names}): "
                    "retype it with plain spaces")
    ambiguous = ambiguous_patterns(sensitive_text)
    if ambiguous:
        return (f"pattern {', '.join(ambiguous)} holds the reserved text {AMBIGUOUS_TEXT}, which no pattern form "
                "supports: write `**` to cross directories, or rename the path")
    empty = [pattern for pattern in parse_patterns(sensitive_text) if matches(pattern, "")]
    if empty:
        return (f"pattern {', '.join(empty)} matches the empty path, so a file without an old path would be judged "
                "differently by different readers: name the files or folders it should cover")
    return None


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def file_record_problem(item) -> str | None:
    """Why a changed-file record from GitHub is malformed, or None."""
    if not isinstance(item, dict):
        return "a changed-file record is not an object"
    name = item.get("filename")
    if not isinstance(name, str) or not name:
        return "a changed-file record has no filename"
    if not isinstance(item.get("status"), str):
        return f"{name!r} has no file status"
    for key in ("additions", "deletions"):
        if not _is_int(item.get(key)) or item[key] < 0:
            return f"{name!r} has no valid {key} count"
    previous = item.get("previous_filename")
    if item["status"] in ("renamed", "copied"):
        if not isinstance(previous, str) or not previous:
            return f"{name!r} is {item['status']} but has no previous_filename"
    elif previous is not None and not isinstance(previous, str):
        return f"{name!r} has a previous_filename that is not a string"
    return None


def changes_from_github(files: list[dict]) -> list[Change]:
    """GitHub's changed files as review_tier changes. ValueError for a malformed record or an unknown status."""
    changes = []
    for item in files:
        problem = file_record_problem(item)
        if problem:
            raise ValueError(problem)
        status = GITHUB_STATUS.get(item["status"])
        if status is None:
            raise ValueError(f"{item['filename']!r} has the file status {item['status']!r}, which the guard cannot judge")
        changes.append(Change(status, item["filename"], item.get("previous_filename") or None,
                              item["additions"], item["deletions"]))
    return changes


def tier_floor(files: list[dict], sensitive_text: str) -> dict:
    """The minimum tier of GitHub's changed files, from `review_tier.compute_tier`. Pure: no calls."""
    return compute_tier(changes_from_github(files), parse_patterns(sensitive_text))


def review_tier_of(description: str) -> int:
    """The tier an `agent-review` description names. ValueError when it names none, several, or no reviewer.
    Each field is a whole whitespace-separated word: `tier=2pending` names no tier."""
    words = description.lower().split()
    tiers = [word[len("tier="):] for word in words if word.startswith("tier=")]
    if len(tiers) != 1 or tiers[0] not in ("0", "1", "2"):
        raise ValueError("the agent-review description does not name exactly one tier=0, tier=1 or tier=2")
    if not any(re.fullmatch(r"reviewer=[^\s/]+/\S+", word) for word in words):
        raise ValueError("the agent-review description does not name reviewer=<vendor>/<model>")
    return int(tiers[0])


def check_run_problem(run) -> str | None:
    if not isinstance(run, dict):
        return "a check run is not an object"
    app = run.get("app")
    if not (isinstance(run.get("name"), str) and isinstance(run.get("status"), str) and _is_int(run.get("id"))
            and (run.get("conclusion") is None or isinstance(run.get("conclusion"), str))
            and isinstance(app, dict) and _is_int(app.get("id"))):
        return f"a check run lacks a name, status, conclusion, id or app id: {str(run)[:200]}"
    return None


def check_runs_from_pages(pages: list) -> list[dict]:
    """The check runs of `commits/<sha>/check-runs` pages. ValueError for any malformed page or run."""
    runs = []
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("check_runs"), list):
            raise ValueError("a check-run page is not an object with a check_runs list")
        for run in page["check_runs"]:
            problem = check_run_problem(run)
            if problem:
                raise ValueError(problem)
            runs.append(run)
    return runs


def _latest(runs: list[dict]) -> dict | None:
    return max(runs, key=lambda run: run["id"]) if runs else None


def required_check_state(runs: list[dict]) -> str:
    """`<status> <conclusion>` of the latest `check` run from GitHub Actions, or `none`."""
    run = _latest([r for r in runs if r["name"] == REQUIRED_CHECK and r["app"]["id"] == GITHUB_ACTIONS_APP_ID])
    return "none" if run is None else f"{run['status']} {run['conclusion']}"


def checks_not_green(runs: list[dict]) -> list[str]:
    """Names of checks whose latest run (per name and app) is not completed success, neutral or skipped."""
    groups: dict[tuple, list[dict]] = {}
    for run in runs:
        groups.setdefault((run["name"], run["app"]["id"]), []).append(run)
    bad = []
    for (name, _app), group in sorted(groups.items()):
        run = _latest(group)
        if run["status"] != "completed" or run["conclusion"] not in GREEN:
            bad.append(f"{name} ({run['status']} {run['conclusion']})")
    return bad


def pr_problem(pr) -> str | None:
    """Why a pull request object is malformed, or None."""
    if not isinstance(pr, dict):
        return "the PR is not an object"
    base, head = pr.get("base"), pr.get("head")
    if not (isinstance(pr.get("state"), str) and isinstance(pr.get("draft"), bool) and isinstance(pr.get("title"), str)
            and (pr.get("mergeable_state") is None or isinstance(pr.get("mergeable_state"), str))
            and _is_int(pr.get("changed_files")) and pr["changed_files"] >= 0
            and isinstance(base, dict) and isinstance(base.get("ref"), str)
            and isinstance(head, dict) and isinstance(head.get("sha"), str) and isinstance(head.get("ref"), str)
            and (head.get("label") is None or isinstance(head.get("label"), str))
            and (head.get("repo") is None
                 or (isinstance(head.get("repo"), dict) and isinstance(head["repo"].get("full_name"), str)))):
        return ("the PR lacks a state, boolean draft, title, changed_files count, base ref, head sha, head ref or "
                "head repository")
    return None


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def loaded_self_files() -> dict[str, Path]:
    """The files this process runs the guard from: this module and the two it imports."""
    return {
        "tools/merge_guarded.py": Path(__file__).resolve(),
        "tools/review_tier.py": Path(sys.modules["review_tier"].__file__).resolve(),
        "tools/_lib.py": Path(sys.modules["_lib"].__file__).resolve(),
    }


# -------------------------------------------------------------------- guard
class Guard:
    def __init__(self, gh: Callable[[list[str]], GhResult] = run_gh, sleep: Callable[[float], None] = time.sleep,
                 environ: dict | None = None, out=None, err=None):
        self.gh_runner = gh
        self.sleep = sleep
        self.environ = os.environ if environ is None else environ
        self.out = out or sys.stdout
        self.err = err or sys.stderr
        self.written = False  # the merge call went through: from here on every failure exits 3
        self.trees: dict[str, dict] = {}

    def say(self, line: str) -> None:
        print(line, file=self.out)

    def gh(self, *args: str) -> GhResult:
        return self.gh_runner(list(args))

    def read_json(self, what: str, *args: str):
        res = self.gh(*args)
        if res.returncode != 0:
            raise fail(f"cannot read {what}: {_last_line(res.stderr)}")
        try:
            values = json_values(res.stdout)
        except ValueError as exc:
            raise fail(f"cannot parse {what}: {exc}") from exc
        if "--paginate" in args:
            return values
        if len(values) != 1:
            raise fail(f"cannot parse {what}: expected one JSON value")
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
            code = 3 if self.written and stop.code == 1 else stop.code
            print(stop.message, file=self.err)
            return code
        except Exception as exc:  # an unexpected response shape: never a traceback, never a silent pass
            print(f"ERROR: unexpected {type(exc).__name__}: {exc}", file=self.err)
            return 3 if self.written else 1
        return 0

    def _run(self, argv: list[str]) -> None:
        if argv in (["-h"], ["--help"]):
            self.say(__doc__.strip())
            return
        granted = bool(argv) and argv[0] == OWNER_GRANTED
        argv = argv[1:] if granted else argv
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
        repo = _obj(repo_info).get("nameWithOwner")
        default = _obj(_obj(repo_info).get("defaultBranchRef")).get("name")
        if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise fail(f"cannot read the repository name from gh repo view: {repo!r}")
        if not isinstance(default, str) or not default or any(c in default for c in "\r\n"):
            raise fail(f"cannot read the default branch from gh repo view: {default!r}")
        api = f"repos/{repo}"
        if default != CI_PUSH_BRANCH:
            raise refuse(f"the default branch is {default}, but .github/workflows/check.yml runs push CI only on "
                         f"{CI_PUSH_BRANCH}, so the guard could not see {REQUIRED_CHECK} on the merge commit: change "
                         f"the workflow's push branches and CI_PUSH_BRANCH in tools/merge_guarded.py first")
        settings = self.read_json("the repository settings", "api", api)
        if not isinstance(settings, dict):
            raise fail("cannot parse the repository settings")
        if settings.get("delete_branch_on_merge") is False:
            raise refuse("the repository does not delete head branches after a merge, so the guard could not verify "
                         "the merge: turn on Settings > General > Automatically delete head branches")

        # Source consistency check: the files this process imported must be the default branch's. It runs after the
        # import, so it detects a run from the wrong checkout; the fresh checkout and `-I` give the isolation.
        ref = self.read_json(f"the default branch {default}", "api", f"{api}/git/ref/heads/{quote(default, safe='/')}")
        default_sha = _obj(_obj(ref).get("object")).get("sha")
        if not isinstance(default_sha, str) or not SHA.fullmatch(default_sha):
            raise fail(f"cannot resolve the default branch {default} to a commit")
        for rel, local in loaded_self_files().items():
            trusted = self.read_trusted(api, rel, default_sha)
            if trusted is None:
                raise refuse(f"{rel} is not on the default branch {default_sha[:7]}; run the guard from a clean "
                             "checkout of the default branch's head")
            try:
                mine = local.read_bytes()
            except OSError as exc:
                raise fail(f"cannot read {local}: {exc}") from exc
            if mine != trusted:
                raise refuse(f"{local} differs from {rel} on the default branch {default_sha[:7]}; run the guard "
                             "from a clean checkout of the default branch's head, not the item branch")
        self.say(f"guard source: consistent with the default branch {default_sha[:7]}")

        # 1. The PR. Refuse a closed or draft PR at once; poll only mergeable_state, which GitHub computes lazily.
        pr, mergeable = {}, "null"
        for attempt in range(1, knobs["MERGEABLE_POLLS"] + 1):
            pr = self.read_json(f"PR #{number}", "api", f"{api}/pulls/{number}")
            problem = pr_problem(pr)
            if problem:
                raise fail(f"cannot parse PR #{number}: {problem}")
            if pr["state"] != "open":
                raise refuse("the PR is not open")
            if pr["draft"]:
                raise refuse("the PR is a draft")
            mergeable = pr["mergeable_state"] or "null"
            if mergeable not in ("unknown", "null"):
                break
            if attempt < knobs["MERGEABLE_POLLS"]:
                self.sleep(knobs["MERGEABLE_SLEEP"])
        base, head, head_ref = pr["base"]["ref"], pr["head"]["sha"], pr["head"]["ref"]
        head_repo = (pr["head"]["repo"] or {}).get("full_name") or ""
        self.say(f"#{number} state={pr['state']} draft=false base={base} head={head[:7]} mergeable_state={mergeable}")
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
        if not pages:
            raise fail("cannot read the PR files: no page came back")
        files = []
        for page in pages:
            if not isinstance(page, list):
                raise fail("cannot parse the PR files: a page is not a list")
            for item in page:
                problem = file_record_problem(item)
                if problem:
                    raise fail(f"cannot parse the PR files: {problem}")
                files.append(item)
        names = [item["filename"] for item in files]
        previous = [item.get("previous_filename") or "" for item in files]
        if any("\n" in name or "\r" in name for name in names + previous):
            raise refuse("a changed file name, or a renamed or copied file's old path, contains a newline or carriage "
                         "return, so the file list cannot be compared line by line nor matched the same way everywhere")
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
        if len(set(names)) != pr["changed_files"]:
            raise refuse(f"GitHub listed {len(set(names))} distinct changed files, but the PR says it changes "
                         f"{pr['changed_files']}; the file list is incomplete")
        self.say(f"files: {len(names)} reviewed")

        # 3. Policy and sensitive paths from the default branch's head commit, not from the PR or this checkout.
        answers = self.read_trusted_text(api, ANSWERS_FILE, default_sha)
        if answers is None:
            raise refuse(f"{ANSWERS_FILE} is missing on the default branch, so the merge policy is unknown")
        try:
            policy = parse_merge_policy(answers)
        except ValueError as exc:
            raise refuse(f"{exc} (default branch {default_sha[:7]})") from exc
        self.say(f"policy: merge_policy={policy} (default branch {default_sha[:7]})")
        if policy == "owner" and not granted:
            raise refuse(f"the trusted merge policy is owner: get the owner's grant for this merge first, then pass "
                         f"{OWNER_GRANTED} to say you have it (the guard cannot check the grant)")
        if policy == "agent" and granted:
            raise refuse(f"{OWNER_GRANTED} was given, but the trusted merge policy is agent: no grant is involved, "
                         "so drop the flag and check which policy you meant")
        if policy == "owner":
            self.say(f"policy owner: {OWNER_GRANTED} given. This guard cannot verify the owner's grant; it checks the "
                     "machine conditions, not the grant.")
        sensitive_name, sensitive_text = None, None
        for name in DEFAULT_SENSITIVE:
            sensitive_text = self.read_trusted_text(api, name, default_sha)
            if sensitive_text is not None:
                sensitive_name = name
                break
        if sensitive_text is None:
            raise refuse(f"no sensitive-path list ({' or '.join(DEFAULT_SENSITIVE)}) on the default branch")
        if not parse_patterns(sensitive_text):
            raise refuse(f"the sensitive-path list {sensitive_name} on the default branch is empty")
        problem = sensitive_list_problem(sensitive_text)
        if problem:
            raise refuse(f"the sensitive-path list {sensitive_name} on the default branch is not supported: {problem}")
        try:
            floor = tier_floor(files, sensitive_text)
        except ValueError as exc:
            raise refuse(str(exc)) from exc
        self.say(f"tier floor: {floor['tier']} ({floor['lines']} changed lines, {len(floor['sensitive'])} sensitive "
                 f"path(s), {len(floor['non_markdown'])} non-markdown file(s); list {sensitive_name})")

        # 4. Checks: the latest run of each check is green, and the required check is completed success.
        pages = self.read_json("the check runs", "api", "--paginate", f"{api}/commits/{head}/check-runs?per_page=100")
        try:
            runs = check_runs_from_pages(pages)
        except ValueError as exc:
            raise fail(f"cannot parse the check runs: {exc}") from exc
        bad = checks_not_green(runs)
        self.say(f"checks not green: {len(bad)}")
        if bad:
            raise refuse(f"the latest run of a check is not completed green, neutral or skipped: {', '.join(bad)}")
        required = required_check_state(runs)
        self.say(f"head {REQUIRED_CHECK}: {required}")
        if required != "completed success":
            raise refuse(f"{REQUIRED_CHECK} on the head is {required}, not completed success")

        # 5. The reviewer's commit status on exactly this head: every status, paginated; the newest agent-review wins.
        pages = self.read_json("the commit statuses", "api", "--paginate", f"{api}/commits/{head}/statuses?per_page=100")
        if not pages:
            raise fail("cannot read the commit statuses: no page came back")
        statuses = []
        for page in pages:
            if not isinstance(page, list):
                raise fail("cannot parse the commit statuses: a page is not a list")
            for item in page:
                if not (isinstance(item, dict) and isinstance(item.get("context"), str)
                        and isinstance(item.get("state"), str) and _is_int(item.get("id"))
                        and (item.get("description") is None or isinstance(item.get("description"), str))):
                    raise fail(f"cannot parse the commit statuses: a status lacks a context, state or id: {str(item)[:200]}")
                statuses.append(item)
        # GitHub compares status contexts without regard to case: `Agent-Review` is the same context.
        review = _latest([item for item in statuses if item["context"].lower() == REVIEW_CONTEXT])
        review_state = review["state"] if review else ""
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

        # Right before the write: the PR, polled to its final state, and then the default branch must still be the
        # ones every check above read, so the policy and the sensitive paths cannot change during the last poll.
        self.recheck_pr(api, number, repo, default, default_sha, head, head_ref, len(set(names)), knobs)
        ref = self.read_json(f"the default branch {default}", "api", f"{api}/git/ref/heads/{quote(default, safe='/')}")
        now_sha = _obj(_obj(ref).get("object")).get("sha")
        if now_sha != default_sha:
            raise refuse(f"the default branch moved from {default_sha[:7]} to {str(now_sha)[:7]} during the checks; rerun the guard")

        # 7. Merge, pinned to the head, with the audit trailer.
        label = pr["head"].get("label") or f"{repo.split('/', 1)[0]}:{head_ref}"
        message = f"{pr['title']}\n\nMerged-under: merge_policy={policy}"
        res = self.gh("api", "-X", "PUT", f"{api}/pulls/{number}/merge", "-f", "merge_method=merge",
                      "-f", f"sha={head}", "-f", f"commit_title=Merge pull request #{number} from {label.replace(':', '/', 1)}",
                      "-f", f"commit_message={message}")
        if res.returncode != 0:
            raise fail(f"the merge call failed: {_last_line(res.stderr)}; read the PR before retrying")
        self.written = True
        try:
            values = json_values(res.stdout)
        except ValueError:
            values = []
        merge = values[0] if len(values) == 1 else None
        if not isinstance(merge, dict) or not isinstance(merge.get("merged"), bool):
            raise after_merge("cannot parse the merge response; read the PR before doing anything else")
        if merge["merged"] is not True:
            raise refuse(f"GitHub did not merge: {merge.get('message') or 'no message'}")
        merge_sha = merge.get("sha")
        if not isinstance(merge_sha, str) or not SHA.fullmatch(merge_sha):
            raise after_merge("the merge response has no merge commit sha")
        self.say(f"merged as {merge_sha}")
        self.verify(api, number, default, head, head_ref, merge_sha, knobs)
        self.say(f"DONE: #{number} merged as {merge_sha}, branch deleted, {REQUIRED_CHECK} green on {default}")

    def recheck_pr(self, api: str, number: str, repo: str, default: str, default_sha: str, head: str, head_ref: str,
                   count: int, knobs: dict) -> None:
        """The PR, read right before the merge call, must pass every PR condition again; a change refuses."""
        for attempt in range(1, knobs["MERGEABLE_POLLS"] + 1):
            latest = self.read_json(f"PR #{number}", "api", f"{api}/pulls/{number}")
            problem = pr_problem(latest)
            if problem:
                raise fail(f"cannot parse PR #{number}: {problem}")
            state = latest["mergeable_state"] or "null"
            if state not in ("unknown", "null") or attempt == knobs["MERGEABLE_POLLS"]:
                break
            self.sleep(knobs["MERGEABLE_SLEEP"])
        head_repo = (latest["head"]["repo"] or {}).get("full_name") or ""
        changes = [what for what, ok in (
            (f"state {latest['state']}", latest["state"] == "open"),
            ("a draft", latest["draft"] is False),
            (f"head repository {head_repo or '<deleted>'}", head_repo.lower() == repo.lower()),
            (f"head branch {latest['head']['ref']}", latest["head"]["ref"] == head_ref),
            (f"head {latest['head']['sha'][:7]}", latest["head"]["sha"] == head),
            (f"base {latest['base']['ref']}", latest["base"]["ref"] == default),
            (f"base commit {str(latest['base'].get('sha'))[:7]}, not the {default_sha[:7]} the policy was read at",
             latest["base"].get("sha") == default_sha),
            (f"{latest['changed_files']} changed files, not {count}", latest["changed_files"] == count),
            (f"mergeable_state {state}", state == "clean"),
        ) if not ok]
        if changes:
            raise refuse(f"PR #{number} changed during the checks ({'; '.join(changes)}); rerun the guard")

    def tree(self, api: str, sha: str, where: str) -> dict:
        if sha not in self.trees:
            tree = self.read_json(f"the git tree of {where}", "api", f"{api}/git/trees/{sha}")
            if not isinstance(tree, dict) or not isinstance(tree.get("tree"), list) or tree.get("truncated") is not False:
                raise refuse(f"the git tree of {where} on the default branch is malformed or truncated")
            for entry in tree["tree"]:
                if not (isinstance(entry, dict) and isinstance(entry.get("path"), str) and isinstance(entry.get("mode"), str)
                        and isinstance(entry.get("type"), str) and isinstance(entry.get("sha"), str)
                        and SHA.fullmatch(entry["sha"])):
                    raise refuse(f"the git tree of {where} on the default branch has a malformed entry")
            self.trees[sha] = tree
        return self.trees[sha]

    def read_trusted(self, api: str, path: str, commit_sha: str) -> bytes | None:
        """A regular file at a commit, found in its git tree and read as a blob; None when it has no such path.
        Refuses a symlink, a submodule or a directory where the file should be."""
        parts = path.split("/")
        tree_sha = commit_sha
        for index, name in enumerate(parts):
            where = "/".join(parts[:index]) or "the root"
            entries = [e for e in self.tree(api, tree_sha, where)["tree"] if e["path"] == name]
            if not entries:
                return None
            if len(entries) > 1:
                raise refuse(f"{path} appears twice in the default branch's tree")
            entry = entries[0]
            if index < len(parts) - 1:
                if entry["type"] != "tree" or entry["mode"] != "040000":
                    raise refuse(f"{path} on the default branch is not a regular file "
                                 f"({'/'.join(parts[:index + 1])} is mode {entry['mode']})")
                tree_sha = entry["sha"]
                continue
            if entry["type"] != "blob" or entry["mode"] not in REGULAR_MODES:
                raise refuse(f"{path} on the default branch is not a regular file (mode {entry['mode']})")
            blob = self.read_json(f"{path} from the default branch", "api", f"{api}/git/blobs/{entry['sha']}")
            if not isinstance(blob, dict) or blob.get("encoding") != "base64" or not isinstance(blob.get("content"), str):
                raise refuse(f"{path} on the default branch is not a base64 blob")
            try:
                data = base64.b64decode(blob["content"])
            except (binascii.Error, ValueError) as exc:
                raise refuse(f"{path} on the default branch is not valid base64: {exc}") from exc
            if git_blob_sha(data) != entry["sha"]:
                raise refuse(f"{path} on the default branch does not match its blob sha")
            return data
        return None

    def read_trusted_text(self, api: str, path: str, commit_sha: str) -> str | None:
        data = self.read_trusted(api, path, commit_sha)
        if data is None:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise refuse(f"{path} on the default branch is not UTF-8 text: {exc}") from exc

    def verify(self, api: str, number: str, default: str, head: str, head_ref: str, merge_sha: str,
               knobs: dict) -> None:
        """Post-merge: the PR reads merged into the default branch, two parents, the head branch gone, the
        required check green on the merge commit. Every failure here exits 3."""
        pr = self.read_json(f"PR #{number} after the merge", "api", f"{api}/pulls/{number}")
        if not isinstance(pr, dict) or pr.get("merged") is not True:
            raise after_merge(f"PR #{number} does not read as merged after the merge call")
        if _obj(pr.get("base")).get("ref") != default:
            raise after_merge(f"PR #{number} was merged into {_obj(pr.get('base')).get('ref')!r}, not {default}")
        if pr.get("merge_commit_sha") != merge_sha:
            raise after_merge(f"PR #{number} names the merge commit {pr.get('merge_commit_sha')}, not {merge_sha}")
        commit = self.read_json("the merge commit", "api", f"{api}/commits/{merge_sha}")
        parents = commit.get("parents") if isinstance(commit, dict) else None
        if not isinstance(parents, list) or len(parents) != 2:
            raise after_merge(f"the merge commit has {len(parents) if isinstance(parents, list) else 'no'} parents, not 2")
        if not all(isinstance(parent, dict) and isinstance(parent.get("sha"), str) and SHA.fullmatch(parent["sha"])
                   for parent in parents):
            raise after_merge("a parent of the merge commit has no valid sha")
        if parents[1]["sha"] != head:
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
            raise after_merge(f"the branch {head_ref} still exists; is Automatically delete head branches on?")
        if res.stderr.rstrip("\n") != NOT_FOUND:
            raise after_merge(f"cannot verify the branch was deleted: {_last_line(res.stderr)}")
        self.say(f"branch deleted: {head_ref}")

        state = "none"
        for attempt in range(1, knobs["MAIN_CI_POLLS"] + 1):
            pages = self.read_json("the default branch CI", "api", "--paginate",
                                   f"{api}/commits/{merge_sha}/check-runs?per_page=100")
            try:
                runs = check_runs_from_pages(pages)
            except ValueError as exc:
                raise after_merge(f"cannot parse the default branch CI: {exc}") from exc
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
