#!/usr/bin/env python3
"""Compute the minimum review tier of a change from its diff.

Usage:
  python3 tools/review_tier.py [--base REF] [--head REF] [--sensitive FILE] [--json]

Reads `git diff --numstat` and `git diff --name-status` of `<base>...<head>` (the changes on the head since it
left the base) and prints the tier and the reasons. Defaults: `--base origin/main`, `--head HEAD`, and the list of
sensitive paths in `.github/sensitive-paths.txt` when the repository has one, else `agents/sensitive-paths.txt`.
Exit code 0 prints a tier (the tier is not an error); 2 means a usage or git error.

The tiers (agents/skills/orchestrate-work/references/review-tiers.md explains what each one needs):
  Tier 2  more than 300 changed lines, a binary file, a sensitive path, a deleted file or a renamed file
  Tier 1  more than 50 changed lines, or any file that is not Markdown (judged by its old path too, for a rename)
  Tier 0  everything else: at most 50 changed lines, Markdown only, nothing sensitive, nothing deleted

A rename counts as a deletion plus an addition, and both its old and its new path are matched against the
sensitive list. The result is a floor: a person raises a tier for a short but risky change and never lowers it.

The sensitive list has one pattern per line; blank lines and `#` comments (from the first `#` to the end of the
line) are ignored. A pattern without `*` that ends in `/` is a prefix; one without `*` is an exact path. With `*`,
`*` matches within one path segment and `**` crosses directories; a pattern with `*` that ends in `/` is a
prefix as well. Every other regex character is literal.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402,F401  (stops an interpreter older than the minimum Python with one clear line)

TIER_ONE_LINES = 50      # more than this many changed lines is at least Tier 1
TIER_TWO_LINES = 300     # more than this many changed lines is Tier 2
DEFAULT_SENSITIVE = (".github/sensitive-paths.txt", "agents/sensitive-paths.txt")
GIT_TIMEOUT = 120


@dataclass(frozen=True)
class Change:
    """One changed file. `status` is git's letter: A, M, D, R (renamed), C (copied), T (type change)."""
    status: str
    path: str
    previous_path: str | None = None
    added: int = 0
    deleted: int = 0
    binary: bool = False

    @property
    def paths(self) -> list[str]:
        """The new path, and the old one for a rename or copy."""
        return [self.path] + ([self.previous_path] if self.previous_path else [])


class ReviewTierError(Exception):
    """A usage or git error: the tier cannot be computed."""


# ----------------------------------------------------------------- patterns
def parse_patterns(text: str) -> list[str]:
    """Patterns of a sensitive-path list: comments and blank lines dropped, whitespace trimmed."""
    patterns = []
    for line in text.splitlines():
        pattern = line.split("#", 1)[0].strip()
        if pattern:
            patterns.append(pattern)
    return patterns


def _glob_regex(pattern: str) -> re.Pattern[str]:
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        if pattern.startswith("**", index):
            parts.append(".*")
            index += 2
        elif pattern[index] == "*":
            parts.append("[^/]*")
            index += 1
        else:
            parts.append(re.escape(pattern[index]))
            index += 1
    if pattern.endswith("/"):
        parts.append(".*")  # a glob that names a directory covers everything under it
    return re.compile("".join(parts), re.DOTALL)


def matches(pattern: str, path: str) -> bool:
    if "*" in pattern:
        return _glob_regex(pattern).fullmatch(path) is not None
    if pattern.endswith("/"):
        return path.startswith(pattern)
    return path == pattern


def _is_markdown(path: str) -> bool:
    return path.endswith(".md")


# --------------------------------------------------------------------- tier
def _names(names: list[str], limit: int = 6) -> str:
    """The first few names, then a count: a reason stays one readable line (the full lists are in the JSON)."""
    shown = ", ".join(names[:limit])
    return shown + (f" and {len(names) - limit} more" if len(names) > limit else "")


def compute_tier(changes: list[Change], patterns: list[str]) -> dict:
    """The minimum tier of a set of changed files, with the facts behind it. Pure: no git, no files."""
    lines = sum(c.added + c.deleted for c in changes if not c.binary)
    binary = [c.path for c in changes if c.binary]
    deleted = [c.path for c in changes if c.status == "D"]
    renamed = [{"from": c.previous_path, "to": c.path} for c in changes if c.status.startswith("R")]
    sensitive = sorted({
        path for c in changes for path in c.paths if any(matches(p, path) for p in patterns)
    })
    non_markdown = sorted({
        c.path for c in changes if any(not _is_markdown(path) for path in c.paths)
    })
    reasons: list[str] = []
    if lines > TIER_TWO_LINES:
        reasons.append(f"{lines} changed lines (Tier 2 above {TIER_TWO_LINES})")
    if binary:
        reasons.append(f"binary file counted as over the {TIER_TWO_LINES}-line limit: {_names(binary)}")
    if sensitive:
        reasons.append(f"sensitive path: {_names(sensitive)}")
    if deleted:
        reasons.append(f"deleted file: {_names(deleted)}")
    if renamed:
        reasons.append("renamed file (a deletion plus an addition): "
                       + _names([f"{r['from']} -> {r['to']}" for r in renamed]))
    tier = 2 if reasons else 0
    if not tier:
        if lines > TIER_ONE_LINES:
            reasons.append(f"{lines} changed lines (Tier 1 above {TIER_ONE_LINES})")
            tier = 1
        if non_markdown:
            reasons.append(f"file that is not Markdown: {_names(non_markdown)}")
            tier = 1
    return {
        "tier": tier, "lines": lines, "files": len(changes), "binary": binary, "sensitive": sensitive,
        "deleted": deleted, "renamed": renamed, "non_markdown": non_markdown, "reasons": reasons,
    }


def render(result: dict) -> str:
    """The human-readable report."""
    out = [f"Tier {result['tier']}: {result['lines']} changed lines in {result['files']} file(s)"]
    out += [f"  - {reason}" for reason in result["reasons"]] or ["  - at most 50 changed lines, Markdown only, nothing sensitive or deleted"]
    out.append("A floor: raise the tier for a risky change, never lower it.")
    return "\n".join(out)


# ---------------------------------------------------------------------- git
def _git(root: Path, *args: str) -> bytes:
    try:
        proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReviewTierError(f"cannot run git: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ReviewTierError(f"git {' '.join(args[:2])} failed: {detail[0] if detail else 'no message'}")
    return proc.stdout


def _fields(raw: bytes) -> list[str]:
    parts = raw.decode("utf-8", "surrogateescape").split("\0")
    return parts[:-1] if parts and parts[-1] == "" else parts


def parse_numstat(raw: bytes) -> dict[str, tuple[int, int, bool]]:
    """New path -> (added, deleted, binary) from `git diff --numstat -z`."""
    out: dict[str, tuple[int, int, bool]] = {}
    fields = _fields(raw)
    index = 0
    while index < len(fields):
        try:
            added, deleted, path = fields[index].split("\t", 2)
        except ValueError as exc:
            raise ReviewTierError(f"cannot parse the numstat record {fields[index]!r}") from exc
        index += 1
        if path == "":  # a rename: the next two fields are the old and the new path
            if index + 1 >= len(fields):
                raise ReviewTierError("cannot parse a rename record in the numstat output")
            path = fields[index + 1]
            index += 2
        binary = added == "-" and deleted == "-"
        out[path] = (0 if binary else int(added), 0 if binary else int(deleted), binary)
    return out


def parse_name_status(raw: bytes) -> list[tuple[str, str, str | None]]:
    """(status letter, path, previous path) from `git diff --name-status -z`."""
    out: list[tuple[str, str, str | None]] = []
    fields = _fields(raw)
    index = 0
    while index < len(fields):
        code = fields[index]
        index += 1
        width = 2 if code[:1] in ("R", "C") else 1
        if index + width > len(fields):
            raise ReviewTierError(f"cannot parse the name-status record {code!r}")
        if width == 2:
            out.append((code[0], fields[index + 1], fields[index]))
        else:
            out.append((code[0], fields[index], None))
        index += width
    return out


def collect_changes(root: Path, base: str, head: str) -> list[Change]:
    for ref in (base, head):
        if ref.startswith("-") or not ref:
            raise ReviewTierError(f"{ref!r} is not a git revision")
    span = f"{base}...{head}"
    numstat = parse_numstat(_git(root, "diff", "--numstat", "-z", "-M", span, "--"))
    changes = []
    for status, path, previous in parse_name_status(_git(root, "diff", "--name-status", "-z", "-M", span, "--")):
        added, deleted, binary = numstat.get(path, (0, 0, False))
        changes.append(Change(status, path, previous, added, deleted, binary))
    return changes


def _toplevel(start: Path) -> Path:
    return Path(_git(start, "rev-parse", "--show-toplevel").decode("utf-8", "surrogateescape").strip())


def _sensitive_file(root: Path, given: str | None) -> Path:
    if given:
        path = Path(given)
        path = path if path.is_absolute() else Path.cwd() / path
        if not path.is_file():
            raise ReviewTierError(f"the sensitive-path list {given} does not exist")
        return path
    for name in DEFAULT_SENSITIVE:
        if (root / name).is_file():
            return root / name
    raise ReviewTierError(f"no sensitive-path list: pass --sensitive FILE, or add {' or '.join(DEFAULT_SENSITIVE)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="origin/main", help="the branch the change is compared with (default origin/main)")
    ap.add_argument("--head", default="HEAD", help="the commit holding the change (default HEAD)")
    ap.add_argument("--sensitive", help="file listing sensitive paths (default .github/sensitive-paths.txt, "
                                        "else agents/sensitive-paths.txt)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    args = ap.parse_args(argv)
    try:
        root = _toplevel(Path(os.environ.get("REPO_ROOT") or Path.cwd()))
        patterns = parse_patterns(_sensitive_file(root, args.sensitive).read_text(encoding="utf-8"))
        if not patterns:
            raise ReviewTierError("the sensitive-path list is empty")
        result = compute_tier(collect_changes(root, args.base, args.head), patterns)
    except (ReviewTierError, OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result.update(base=args.base, head=args.head)
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
