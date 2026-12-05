"""Shared helpers for the repo tooling. Standard library only (Python 3.13+).

Design rules for everything in tools/:
- No third-party dependencies, so an agent can always just run `python3 tools/<x>.py`.
- Deterministic output, quiet on success, non-zero exit code on failure.
- Functions take `root` explicitly so tests can run against temporary trees.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

# The one place the minimum Python is declared. Every tool imports this module before it does anything else, so a
# too-old interpreter stops here with one clear line. tests/test_supported_versions.py checks the CI matrix and the
# docs against this value; tool-tests/test_tools.py checks that every tool stops here.
MIN_PYTHON = (3, 13)
if sys.version_info < MIN_PYTHON:
    sys.stderr.write(
        f"error: these tools need Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer; this is Python "
        f"{sys.version.split()[0]} ({sys.executable}). Run them with a newer Python, for example: "
        f"uv run --python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} python {sys.argv[0] or 'tools/check.py'}. "
        f"If this appeared during `copier copy`, start Copier with that Python: "
        f"uvx --python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} copier copy <template> <folder>\n")
    raise SystemExit(2)

TOOLS_DIR = Path(__file__).resolve().parent

# --- work-item state machine (single source of truth; agents/protocols/lifecycle.md mirrors it) ---
STATUSES = ("todo", "doing", "review", "done", "blocked", "canceled")
TRANSITIONS: dict[str, set[str]] = {
    "todo": {"doing", "blocked", "canceled"},
    "doing": {"review", "todo", "blocked", "canceled"},
    "review": {"done", "doing", "todo", "blocked", "canceled"},
    "blocked": {"todo", "doing", "canceled"},
    "done": set(),
    "canceled": set(),
}
# An item in one of these is still in flight. `done` and `canceled` are final and wait to be archived.
ACTIVE_STATUSES = ("todo", "doing", "review", "blocked")
NEEDS_EVIDENCE = {"review", "done"}
# Who acts next by default after a transition (mirrored in agents/README.md and agents/protocols/lifecycle.md).
DEFAULT_OWNER = {
    "todo": "orchestrator", "doing": "builder", "review": "reviewer", "done": "orchestrator",
    "blocked": "orchestrator", "canceled": "orchestrator",
}
# The review tier recorded on `done` (tools/review_tier.py computes the minimum from the diff).
REVIEW_TIERS = (0, 1, 2)
# A tier at or above this needs a reviewer who is not the builder.
INDEPENDENT_TIER = 1
# A tier at or above this also needs a reviewer from a different vendor than the builder (when both agents are recorded).
CROSS_VENDOR_TIER = 2
# Stale is computed, never stored: an active item whose `updated` is older than this gets a note from check.py.
STALE_DAYS = 14
DONE_ARCHIVE_DAYS = 7
# memory/: one fact per file. `type` is one of these (memory/README.md says what each is for).
MEMORY_TYPES = ("project", "decision", "reference", "feedback")
MEMORY_DIR = "memory"
MEMORY_INDEX = "MEMORY.md"
FACT_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# What `--agent` records: "<vendor>/<model>", no spaces.
AGENT_RE = re.compile(r"[^\s/]+/\S+")  # use fullmatch: `$` would let a trailing newline through

DOC_TYPES = ("tutorial", "how-to", "reference", "explanation", "decision", "index", "meta")
DOC_STATUSES = ("placeholder", "draft", "active", "deprecated", "generated")
ADR_STATUSES = ("proposed", "accepted", "rejected", "deprecated", "superseded")
DIATAXIS_DIRS = {
    "tutorials": "tutorial",
    "how-to": "how-to",
    "reference": "reference",
    "explanation": "explanation",
    "decisions": "decision",
}
# Docs are grouped by audience first, then by Diataxis type:
#   docs/dev/<type>/ and docs/user/<type>/  hold the four type folders (TYPE_FOLDERS),
#   docs/decisions/                         is shared by every audience,
#   docs/product, operations, release, security are optional modules, one audience each.
TYPE_FOLDERS = ("tutorials", "how-to", "reference", "explanation")
TYPED_AUDIENCE_DIRS = ("dev", "user")
AUDIENCES = ("dev", "user", "product", "ops", "security")
# Top-level docs folder -> the audience it implies when a doc has no `audience:` key.
DOCS_FOLDER_AUDIENCE = {
    "dev": "dev", "user": "user", "product": "product",
    "operations": "ops", "release": "ops", "security": "security",
}

SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", ".claude", ".cursor", ".gemini", ".idea", ".vscode"}


def repo_root() -> Path:
    env = os.environ.get("REPO_ROOT")
    return Path(env).resolve() if env else TOOLS_DIR.parent


def today() -> dt.date:
    return dt.date.today()


def parse_date(value: Any) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- io
def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    """Atomic write with LF newlines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inside_root(root: Path, rel: str, resolve: bool = True) -> bool:
    """A plain relative path that resolves inside the repository (no `..`, no symlink out)."""
    if not rel or "\\" in rel or Path(rel).is_absolute() or ".." in rel.split("/"):
        return False
    if not resolve:  # a disabled target writes nothing, so only its lexical shape matters
        return True
    try:
        try:
            resolved = (root / rel).resolve(strict=True)
        except (FileNotFoundError, NotADirectoryError):  # a missing tail resolves lexically; a loop fails
            resolved = (root / rel).resolve()
        resolved.relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):
        return False
    return True


@contextlib.contextmanager
def file_lock(root: Path, name: str, timeout: float = 15.0) -> Iterator[None]:
    """Cross-process lock via O_EXCL file; stale locks (>60s) are reclaimed."""
    lock_dir = root / "work" / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    path = lock_dir / f"{name}.lock"
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > 60:
                    path.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise TimeoutError(f"lock '{name}' is busy")
            time.sleep(0.05)
    try:
        yield
    finally:
        os.close(fd)
        with contextlib.suppress(FileNotFoundError):
            path.unlink()


def slugify(text: str, max_len: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:max_len].strip("-")


# ------------------------------------------------------------- front matter
FM_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)$")


class FrontMatterError(ValueError):
    pass


def has_control_chars(text: str) -> bool:
    """True when text holds a line break or another control character (a tab is allowed). Such a character in a value
    would start a new line in a file that is read line by line, and let one tool argument write a key of its own."""
    return any(unicodedata.category(c) in ("Zl", "Zp") or (unicodedata.category(c) == "Cc" and c != "\t") for c in text)


def require_one_line(text: str, what: str) -> None:
    """Refuse a value that is not one line of plain characters (see has_control_chars)."""
    if has_control_chars(text):
        raise ValueError(f"{what} must be one line without control characters or line breaks, got {text[:40]!r}")


def _strip_comment(s: str) -> str:
    """Drop a trailing ' # comment'. A quote only opens a quoted scalar at the start of a
    value or right after '[' or ',' (YAML rules), so an apostrophe inside a word is literal."""
    out: list[str] = []
    quote = None
    token_start = True
    for i, ch in enumerate(s):
        if quote:
            if ch == quote:
                quote = None
            token_start = False
        elif ch in "\"'" and token_start:
            quote = ch
            token_start = False
        elif ch == "#" and (i == 0 or s[i - 1] in " \t"):
            break
        else:
            token_start = ch in "[," or (ch in " \t" and token_start)
        out.append(ch)
    return "".join(out).rstrip()


_PLAIN_BAD_START = "[]{}*&!|>%@`"


def _guard_plain(s: str) -> None:
    """Reject plain scalars that real YAML parsers reject, so a file that passes our check
    also renders on GitHub and opens in other tools. Quote the value to fix."""
    if s[0] in _PLAIN_BAD_START or ": " in s or s.endswith(":"):
        raise FrontMatterError(f"plain value {s[:40]!r} is not valid YAML; wrap it in double quotes")


def _scalar(s: str) -> Any:
    s = s.strip()
    if s == "":
        return ""
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        inner = s[1:-1]
        if s[0] == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner.replace("''", "'")
    _guard_plain(s)
    low = s.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def _split_inline(s: str) -> list[Any]:
    parts: list[str] = []
    buf: list[str] = []
    quote = None
    token_start = True
    for ch in s:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            token_start = False
        elif ch in "\"'" and token_start:
            quote = ch
            buf.append(ch)
            token_start = False
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
            token_start = True
        else:
            buf.append(ch)
            token_start = token_start and ch in " \t"
    parts.append("".join(buf))
    return [_scalar(p) for p in parts if p.strip() != ""]


def parse_front_matter(text: str, map_keys: tuple[str, ...] = ()) -> tuple[dict[str, Any] | None, str]:
    """Parse a small YAML subset: scalars, inline lists, block lists. No nesting, with one exception.

    A key named in `map_keys` (skills pass `SKILL_MAP_KEYS`) may hold a one-level map of string values:
    `metadata:` followed by indented `name: value` lines. Charters pass nothing, so they stay strict.
    Mapping-shaped `allowed-tools` values are retained only as maps so the skill check can report
    that the field requires a space-separated string rather than a generic nesting error.

    Returns (None, text) when the file has no front matter. Raises FrontMatterError
    when the block exists but cannot be parsed.
    """
    m = FM_RE.match(text[1:] if text.startswith("\ufeff") else text)
    if not m:
        return None, text
    prefix = 1 if text.startswith("\ufeff") else 0
    data: dict[str, Any] = {}
    key: str | None = None
    for offset, raw in enumerate(m.group(1).split("\n"), start=2):
        if has_control_chars(raw):  # a lone CR, NEL or U+2028 is a line break to other YAML readers, not to this one
            raise FrontMatterError(f"line {offset}: control character or line break inside a line")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        stripped = raw.strip()
        if raw[0] in " \t" or stripped.startswith("- ") or stripped == "-":
            if stripped.startswith("- ") or stripped == "-":
                if key is None:
                    raise FrontMatterError(f"line {offset}: list item without a key")
                if data.get(key) is None:
                    data[key] = []
                if not isinstance(data[key], list):
                    raise FrontMatterError(f"line {offset}: list item under scalar key '{key}'")
                data[key].append(_scalar(_strip_comment(stripped[1:].strip())))
                continue
            if key == "allowed-tools" and key in map_keys and KEY_RE.match(stripped):
                if data.get(key) is not None and not isinstance(data.get(key), dict):
                    raise FrontMatterError(f"line {offset}: nested structures are not supported")
                # Preserve every mapping entry's shape so check_skills can give field-specific guidance.
                # Parse scalar values strictly so malformed YAML still fails normally.
                data[key] = {}
                _, rest = stripped.split(":", 1)
                _scalar(rest.strip())
                continue
            if key in map_keys and (data.get(key) in (None, {}) or isinstance(data.get(key), dict)):
                sub = KEY_RE.match(stripped)
                if not sub:
                    raise FrontMatterError(f"line {offset}: cannot parse {raw!r}")
                name, value = sub.group(1), _strip_comment(sub.group(2)).strip()
                if data.get(key) is None:
                    data[key] = {}
                if name in data[key]:
                    raise FrontMatterError(f"line {offset}: duplicate key '{key}.{name}'")
                parsed = _scalar(value) if value else None
                if not isinstance(parsed, str):
                    raise FrontMatterError(f"line {offset}: '{key}.{name}' must be a plain string (one level, no lists)")
                data[key][name] = parsed
                continue
            raise FrontMatterError(f"line {offset}: nested structures are not supported")
        km = KEY_RE.match(raw)
        if not km:
            raise FrontMatterError(f"line {offset}: cannot parse {raw!r}")
        key, rest = km.group(1), _strip_comment(km.group(2)).strip()
        if key in data:
            raise FrontMatterError(f"line {offset}: duplicate key '{key}'")
        if rest in ("|", ">", "|-", ">-"):
            raise FrontMatterError(f"line {offset}: block scalars are not supported")
        if rest == "":
            data[key] = None
        elif rest.startswith("{") and rest.endswith("}"):
            if key == "allowed-tools" and key in map_keys:
                data[key] = {}  # a mapping, so the skill check can give the field-specific fix
            else:
                _guard_plain(rest)
        elif rest.startswith("[") and rest.endswith("]"):
            data[key] = _split_inline(rest[1:-1])
        else:
            data[key] = _scalar(rest)
    return data, text[m.end() + prefix:]


_RESERVED = {"true", "false", "null", "~", "yes", "no", "on", "off"}


def yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, int):
        return str(value)
    s = str(value)
    require_one_line(s, "a front matter value")
    needs_quote = (
        s == ""
        or s != s.strip()
        or s.lower() in _RESERVED
        or re.fullmatch(r"-?\d+", s) is not None
        or re.search(r"[:#\[\]{},&*!|>'\"%@`]", s) is not None
        or s.startswith(("-", "?"))
    )
    if not needs_quote:
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def yaml_list(items: list[Any]) -> str:
    return "[" + ", ".join(yaml_scalar(i) for i in items) + "]"


def set_fm_value(text: str, key: str, value: str) -> str:
    """Set a top-level key to an already-formatted YAML value. Inserts it if missing."""
    require_one_line(value, f"the front matter value of '{key}'")
    m = FM_RE.match(text)
    if not m:
        raise FrontMatterError("file has no front matter")
    lines = m.group(1).split("\n")
    out: list[str] = []
    replaced = False
    i = 0
    while i < len(lines):
        line = lines[i]
        km = KEY_RE.match(line)
        if km and km.group(1) == key and not line.startswith((" ", "\t")):
            out.append(f"{key}: {value}")
            replaced = True
            i += 1
            while i < len(lines) and lines[i].strip().startswith("-") and (
                lines[i].startswith((" ", "\t")) or lines[i].startswith("- ")
            ):
                i += 1
            continue
        out.append(line)
        i += 1
    if not replaced:
        out.append(f"{key}: {value}")
    return text[: m.start(1)] + "\n".join(out) + text[m.end(1):]


def replace_block(text: str, name: str, content: str) -> str:
    begin = f"<!-- BEGIN GENERATED: {name} -->"
    end = f"<!-- END GENERATED: {name} -->"
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.S)
    if not pattern.search(text):
        raise KeyError(f"generated block '{name}' not found")
    return pattern.sub(lambda _m: f"{begin}\n{content.rstrip()}\n{end}", text, count=1)


GENERATED_BANNER = "<!-- GENERATED by tools/sync_indexes.py. Do not edit by hand; run `python3 tools/sync_indexes.py`. -->"


# --------------------------------------------------------------- file walking
def _skip(path: Path, root: Path) -> bool:
    rel = path.relative_to(root).parts
    if any(p in SKIP_DIRS for p in rel):
        return True
    if rel[:2] == ("work", "archive") or rel[:2] == ("work", ".locks"):
        return True
    if "scratch" in rel and rel[:2] == ("work", "items"):
        return True
    if rel[:2] == ("work", "plans"):
        return True
    return False


def iter_markdown(root: Path, include_templates: bool = False) -> Iterator[Path]:
    for p in sorted(root.rglob("*.md")):
        if _skip(p, root):
            continue
        if not include_templates and any(part == "_templates" for part in p.relative_to(root).parts):
            continue
        yield p


def iter_docs(root: Path) -> Iterator[Path]:
    docs = root / "docs"
    if not docs.is_dir():
        return
    for p in sorted(docs.rglob("*.md")):
        rel = p.relative_to(root).parts
        if any(part.startswith("_") for part in rel):
            continue
        if p.name in ("AGENTS.md", "CLAUDE.md"):  # instruction files, not documentation pages
            continue
        yield p


def doc_type_dir(parts: tuple[str, ...]) -> str | None:
    """The type folder a doc sits in, from its path parts relative to docs/.

    Returns one of TYPE_FOLDERS (for docs/<dev|user>/<type>/...), "decisions", or None.
    """
    if len(parts) > 1 and parts[0] == "decisions":
        return "decisions"
    if len(parts) > 2 and parts[0] in TYPED_AUDIENCE_DIRS and parts[1] in TYPE_FOLDERS:
        return parts[1]
    return None


def doc_audience(parts: tuple[str, ...], fm: dict[str, Any]) -> str | None:
    """Audience of a doc: its `audience:` key if set, else the one its top-level folder implies, else None
    (shared docs such as decisions have none)."""
    explicit = str(fm.get("audience") or "").strip()
    if explicit:
        return explicit
    return DOCS_FOLDER_AUDIENCE.get(parts[0]) if len(parts) > 1 else None


# ------------------------------------------------------------------- links
FENCE_RE = re.compile(r"^(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def md_links(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    in_fence = False
    for n, line in enumerate(text.split("\n"), start=1):
        if FENCE_RE.match(line.lstrip()):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        clean = INLINE_CODE_RE.sub("", line)
        for m in LINK_RE.finditer(clean):
            found.append((n, m.group(1)))
    return found


def resolve_link(src: Path, target: str, root: Path) -> Path | None:
    """Return the filesystem path a link points to, or None if it is external/skippable."""
    t = target.strip()
    if not t or t.startswith("#"):
        return None
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", t):
        return None
    if any(c in t for c in "{}<>$*"):
        return None
    t = t.split("#")[0].split("?")[0]
    if not t:
        return None
    base = root if t.startswith("/") else src.parent
    return (base / t.lstrip("/")).resolve()


def git_last_change(root: Path, rel: str) -> str | None:
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%cs", "--", rel],
            capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.strip()
    return (out or None) if r.returncode == 0 else None


# ------------------------------------------------------- roles / modules / items
ROLE_FILE = "ROLE.md"
# Optional `access` in a charter, a tool-neutral hint. `read-only`: the role changes only the item files it
# declares and the folders it owns. An adapter may turn it into a tool limit, which is coarser than this rule
# and guards against accidents only (a shell can still change files). Leaving it out means `full`.
ACCESS_LEVELS = ("full", "read-only")
# Levels an adapter can map to a restriction. `full` is the default and cannot restrict.
RESTRICTING_LEVELS = tuple(level for level in ACCESS_LEVELS if level != "full")
# A tool name an adapter writes unquoted into a subagent file (`Edit`, `NotebookEdit`, `mcp__github__*`).
TOOL_NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_*]*")


def load_roles(root: Path) -> dict[str, dict[str, Any]]:
    """Role charters: `agents/roles/<role>/ROLE.md`. The role name is the folder name."""
    roles: dict[str, dict[str, Any]] = {}
    d = root / "agents" / "roles"
    if not d.is_dir():
        return roles
    for folder in sorted(p for p in d.iterdir() if p.is_dir()):
        p = folder / ROLE_FILE
        if not p.is_file():
            continue
        try:
            fm, body = parse_front_matter(read_text(p))
            err = None
        except FrontMatterError as exc:
            fm, body, err = None, "", str(exc)
        roles[folder.name] = {"path": p, "fm": fm, "body": body, "error": err}
    return roles


SKILLS_DIR = "agents/skills"
SKILL_MAP_KEYS = ("metadata", "allowed-tools")
# `metadata` keys a skill may carry, with the values each may take (Agent Skills spec: metadata is a string map).
SKILL_METADATA = {"invocation": ("user",), "requires": ("work-tracker",)}


def skill_folders(root: Path) -> list[Path]:
    """Every skill folder: `agents/skills/<name>/`. One flat lane; a role never owns a skill folder."""
    base = root / SKILLS_DIR
    return sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []


def read_skill_fm(path: Path) -> dict[str, Any]:
    """Front matter of a SKILL.md, `metadata` map included, or {} when absent/unreadable."""
    try:
        fm, _ = parse_front_matter(read_text(path), SKILL_MAP_KEYS)
    except (FrontMatterError, OSError, UnicodeDecodeError):
        return {}
    return fm or {}


def skill_listers(roles: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """Skill name -> the roles whose charter lists it in `skills:` (role order). Unreadable charters and
    malformed `skills:` values are skipped; check.py reports them."""
    out: dict[str, list[str]] = {}
    for role, r in sorted(roles.items()):
        listed = (r["fm"] or {}).get("skills")
        for name in listed if isinstance(listed, list) else []:
            if isinstance(name, str) and role not in out.setdefault(name, []):
                out[name].append(role)
    return out


def claude_skill_text(text: str) -> str:
    """The Claude Code copy of a SKILL.md: a skill with `metadata.invocation: user` gets one extra top-level
    front matter line, `disable-model-invocation: true`, last in the block. Every other byte is unchanged."""
    m = FM_RE.match(text)
    try:
        fm, _ = parse_front_matter(text, SKILL_MAP_KEYS)
    except FrontMatterError:
        return text
    meta = (fm or {}).get("metadata")
    if not m or not isinstance(meta, dict) or meta.get("invocation") != "user":
        return text
    return text[:m.end(1)] + "\ndisable-model-invocation: true" + text[m.end(1):]


def read_fm(path: Path) -> dict[str, Any]:
    """Front matter of a file, or {} when absent/unreadable (use parse_front_matter to see errors)."""
    try:
        fm, _ = parse_front_matter(read_text(path))
    except (FrontMatterError, OSError, UnicodeDecodeError):
        return {}
    return fm or {}


def load_catalog(root: Path) -> dict[str, dict[str, Any]]:
    """Every module the template knows about, installed or not (tools/modules.json)."""
    p = root / "tools" / "modules.json"
    if not p.exists():
        return {}
    return json.loads(read_text(p)).get("modules", {})


def module_present(root: Path, module: dict[str, Any]) -> bool:
    return any((root / p).exists() for p in module.get("paths", []))


def load_modules(root: Path) -> dict[str, dict[str, Any]]:
    """Installed modules only: a module is installed while any of its paths exists."""
    return {n: m for n, m in load_catalog(root).items() if module_present(root, m)}


def module_of(rel: str, modules: dict[str, dict[str, Any]]) -> str | None:
    rel = rel.strip("/")
    for name, m in modules.items():
        for p in m.get("paths", []):
            p = p.strip("/")
            if rel == p or rel.startswith(p + "/"):
                return name
    return None


def check_task_role(root: Path, role: Any, task: str) -> None:
    """Raise ValueError when a task's declared `needs_role` is not an installed role.

    The message names the task and is shared by the checker and the harness. Omitted, null or empty is
    compatible: the task needs no particular role.
    """
    if role is None or (isinstance(role, str) and not role.strip()):
        return
    if not isinstance(role, str):
        raise ValueError(
            f"eval task '{task}': needs_role {role!r} is not a role name ({type(role).__name__}); "
            "omit it or use a role name"
        )
    name = role.strip()
    if name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError(f"eval task '{task}': needs_role '{name}' is not a valid role name")
    if not (root / "agents" / "roles" / name).is_dir():
        raise ValueError(f"eval task '{task}': needs_role '{name}' is not an installed role; fix the task or add the role")


def folder_owners(root: Path) -> dict[str, str]:
    """Folder (posix, no trailing slash) -> role, from `owner_role` in that folder's README.md."""
    owners: dict[str, str] = {}
    for p in iter_markdown(root):
        if p.name != "README.md":
            continue
        role = read_fm(p).get("owner_role")
        if role:
            folder = p.parent.relative_to(root).as_posix()
            owners["" if folder == "." else folder] = str(role)
    return owners


def owner_of(rel: str, owners: dict[str, str]) -> str | None:
    """Nearest-ancestor owner of a path (a deeper README overrides a shallower one)."""
    parts = rel.strip("/").split("/")
    for n in range(len(parts), -1, -1):
        key = "/".join(parts[:n])
        if key in owners:
            return owners[key]
    return None


def apply_tokens(text: str, mapping: dict[str, str]) -> str:
    for k, v in mapping.items():
        text = text.replace(k, v)
    return text


class TargetsError(ValueError):
    """agents/adapters/targets.json is invalid or would generate files outside the repository."""


def targets_shape_problem(targets: Any) -> str | None:
    """One-line problem with a parsed targets.json, or None when its shape is valid.

    The single shape rule shared by check.py and sync_agents.py: the document is an object
    mapping each adapter name to its own config object.
    """
    if not isinstance(targets, dict) or any(not isinstance(cfg, dict) for cfg in targets.values()):
        return "must be an object mapping target names to config objects"
    return None


def load_targets(root: Path) -> dict[str, dict[str, Any]]:
    p = root / "agents" / "adapters" / "targets.json"
    if not p.exists():
        return {}
    try:
        targets = json.loads(read_text(p))
    except (ValueError, RecursionError) as exc:
        raise TargetsError(f"invalid JSON: {exc}") from exc
    except OSError as exc:
        raise TargetsError(f"cannot read configuration: {exc}") from exc
    problem = targets_shape_problem(targets)
    if problem:
        raise TargetsError(problem)
    extra = sorted(n for n in targets if n != "claude")
    if extra:
        raise TargetsError(
            f"unsupported targets {', '.join(map(repr, extra))}: remove them; sync_agents.py supports only 'claude'"
        )
    claude = targets.get("claude", {})
    for key, default in (("agents_dir", ".claude/agents"), ("skills_dir", ".claude/skills")):
        value = claude.get(key, default)
        if not isinstance(value, str) or not inside_root(root, value, resolve=bool(claude.get("enabled"))):
            raise TargetsError(
                f"claude.{key} must be a non-empty relative path inside the repository "
                f"(no backslashes or '..' segments), got {value!r}"
            )
    return targets


def agent_vendor(agent: str) -> str:
    """The vendor of an `<vendor>/<model>` agent: the part before the first `/`, lowercased."""
    return agent.split("/", 1)[0].strip().lower()


def agent_independence_problem(built_agent: str, reviewed_agent: str, tier: int) -> str | None:
    """Why the two recorded agents cannot be builder and reviewer at this tier, or None. Tier 1: not the same agent.
    Tier 2: not the same vendor. Both must be recorded for the rule to apply; tier 0 has no rule."""
    if not built_agent or not reviewed_agent or tier < INDEPENDENT_TIER:
        return None
    if tier >= CROSS_VENDOR_TIER:
        if agent_vendor(built_agent) == agent_vendor(reviewed_agent):
            return f"vendor '{agent_vendor(reviewed_agent)}' built this item, and tier {tier} needs a reviewer from a different vendor"
        return None
    if built_agent.strip().lower() == reviewed_agent.strip().lower():
        return f"agent '{reviewed_agent}' built this item and cannot review it at tier {tier}"
    return None


ITEM_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass
class Item:
    id: str
    path: Path
    record: Path  # the file whose front matter is the item's record: brief.md in a folder, the item file when light
    light: bool


def iter_items(root: Path) -> Iterator[Item]:
    items = root / "work" / "items"
    if not items.is_dir():
        return
    for p in sorted(items.iterdir()):
        if p.name.startswith((".", "_")) or p.name.lower() == "readme.md":
            continue
        if p.is_dir():
            yield Item(p.name, p, p / "brief.md", False)
        elif p.suffix == ".md":
            yield Item(p.stem, p, p, True)


def legacy_handoff(item: Item) -> bool:
    """True for a full item folder that still holds handoff.md, the record file of the earlier lifecycle."""
    return not item.light and (item.path / "handoff.md").is_file()


def legacy_handoff_fix(item: Item) -> str:
    """The one-line manual fix for an item folder left over from the earlier lifecycle (no automatic migration)."""
    return (
        f"{item.id}/handoff.md is the earlier item record: move its front matter (the block between the --- lines) to the "
        f"top of {item.id}/brief.md, use the statuses {', '.join(STATUSES)}, then delete handoff.md"
    )


def find_item(root: Path, query: str) -> Item:
    items = list(iter_items(root))
    exact = [i for i in items if i.id == query]
    if exact:
        return exact[0]
    partial = [i for i in items if query in i.id]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        raise LookupError(f"no work item matches '{query}'")
    raise LookupError(f"'{query}' is ambiguous: " + ", ".join(i.id for i in partial))


# --------------------------------------------------------- human queue parsing
Q_HEAD_RE = re.compile(r"^### (Q-\d{4}): (.+)$")
Q_FIELD_RE = re.compile(r"^- ([a-z_]+): (.*)$")
Q_REQUIRED_OPEN = ("asked_by", "date", "recommended", "if_no_answer", "cost_of_wrong")


def parse_queue(text: str) -> list[dict[str, Any]]:
    section: str | None = None
    cur: dict[str, Any] | None = None
    out: list[dict[str, Any]] = []
    for n, line in enumerate(text.split("\n"), start=1):
        s = line.strip()
        if s == "## Open":
            section, cur = "open", None
            continue
        if s == "## Answered":
            section, cur = "answered", None
            continue
        if line.startswith("## "):
            section, cur = None, None
            continue
        if section is None:
            continue
        m = Q_HEAD_RE.match(line)
        if m:
            cur = {"id": m.group(1), "title": m.group(2).strip(), "section": section, "fields": {}, "line": n}
            out.append(cur)
            continue
        if line.startswith("### "):
            cur = {"id": None, "title": line[4:].strip(), "section": section, "fields": {}, "line": n}
            out.append(cur)
            continue
        fm = Q_FIELD_RE.match(line)
        if fm and cur is not None:
            cur["fields"][fm.group(1)] = fm.group(2).strip()
    return out
