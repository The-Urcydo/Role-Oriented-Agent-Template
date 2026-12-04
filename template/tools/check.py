#!/usr/bin/env python3
"""Repo health check: the one command every agent runs before handing work off.

Usage:
  python3 tools/check.py            quiet on success; exit 1 on any error
  python3 tools/check.py --strict   warnings also fail (use in CI once the repo is filled in)
  python3 tools/check.py --json     machine-readable findings
  python3 tools/check.py --stubs    list unfilled placeholders (never fails)

Levels: error (must fix), warn (should fix; --strict fails on it), note (worth a look; printed, never fails, also
under --strict: an idle work item is a note), info (placeholders: fill or delete).
Standard library only. Findings look like:  ERROR  <code>  <path>[:line]  <message>
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_agents  # noqa: E402
import sync_indexes  # noqa: E402
from _lib import (  # noqa: E402
    ACCESS_LEVELS, ACTIVE_STATUSES, ADR_STATUSES, AGENT_RE, AUDIENCES, DEFAULT_OWNER, DIATAXIS_DIRS, DOC_STATUSES,
    DOC_TYPES, FACT_NAME_RE, INDEPENDENT_TIER, ITEM_ID_RE, MEMORY_DIR, MEMORY_INDEX, MEMORY_TYPES, NEEDS_EVIDENCE,
    RESTRICTING_LEVELS, REVIEW_TIERS, ROLE_FILE, SKIP_DIRS, STALE_DAYS, STATUSES, TOOL_NAME_RE, TYPE_FOLDERS,
    SKILL_MAP_KEYS, SKILL_METADATA, SKILLS_DIR, FrontMatterError, TargetsError, agent_independence_problem,
    doc_type_dir, folder_owners, git_last_change, iter_docs, iter_items, iter_markdown, legacy_handoff,
    legacy_handoff_fix, load_catalog, load_modules, load_roles, load_targets, md_links, module_of, module_present,
    parse_date, parse_front_matter, parse_queue, read_fm, read_text, repo_root, resolve_link, skill_folders,
    check_task_role, has_control_chars, today,
)

ROOT_AGENTS_MAX_LINES = 100
NESTED_AGENTS_MAX_LINES = 60
DOC_MAX_LINES = 400
SKILL_BODY_MAX_LINES = 40  # Block A: about 40 lines; the Agent Skills spec recommends < 500 lines / 5,000 tokens
SKILL_COMPATIBILITY_MAX_CHARS = 500
SKILL_STUB_RE = re.compile(r"^\s*(?:(?:[-+*]|\d+[.)])\s+)?TODO:")
# Top-level SKILL.md fields: the Agent Skills specification set. A tool-specific field belongs in a generated adapter.
SKILL_FIELDS = ("name", "description", "license", "compatibility", "metadata", "allowed-tools")
SUMMARY_MAX = 240
QUESTION_WARN_DAYS = 7
ROLE_REQUIRED = ("role", "mission", "reads", "never", "done_when", "escalate_when")
# `skills` is required but may be an empty list, so it gets a presence test of its own (ROLE_REQUIRED rejects empty values).
TREE_CHARS = ("├──", "└──", "│  ")


@dataclass
class Finding:
    level: str
    code: str
    where: str
    msg: str


class Report:
    def __init__(self) -> None:
        self.items: list[Finding] = []

    def add(self, level: str, code: str, where: str, msg: str) -> None:
        self.items.append(Finding(level, code, where, msg))

    def error(self, code: str, where: str, msg: str) -> None:
        self.add("error", code, where, msg)

    def warn(self, code: str, where: str, msg: str) -> None:
        self.add("warn", code, where, msg)

    def note(self, code: str, where: str, msg: str) -> None:
        self.add("note", code, where, msg)

    def info(self, code: str, where: str, msg: str) -> None:
        self.add("info", code, where, msg)

    def count(self, level: str) -> int:
        return sum(1 for f in self.items if f.level == level)


def rel(root: Path, p: Path) -> str:
    return p.relative_to(root).as_posix()


# ----------------------------------------------------------------------- docs
def check_docs(root: Path, rep: Report) -> None:
    for p in iter_docs(root):
        r = rel(root, p)
        text = read_text(p)
        try:
            fm, _ = parse_front_matter(text)
        except FrontMatterError as exc:
            rep.error("front-matter", r, str(exc))
            continue
        if fm is None:
            rep.error("front-matter", r, "missing front matter (title, type, status, summary)")
            continue
        missing = [k for k in ("title", "type", "status", "summary") if not str(fm.get(k) or "").strip()]
        if missing:
            rep.error("front-matter", r, f"missing keys: {', '.join(missing)}")
            continue
        typ, status, summary = str(fm["type"]), str(fm["status"]), str(fm["summary"])
        if typ not in DOC_TYPES:
            rep.error("doc-type", r, f"type '{typ}' not in {', '.join(DOC_TYPES)}")
        allowed = set(DOC_STATUSES) | (set(ADR_STATUSES) if typ == "decision" else set())
        if status not in allowed:
            rep.error("doc-status", r, f"status '{status}' not in {', '.join(sorted(allowed))}")
        if len(summary) > SUMMARY_MAX:
            rep.error("summary-length", r, f"summary is {len(summary)} chars; keep it to one sentence (<= {SUMMARY_MAX})")
        parts = p.relative_to(root / "docs").parts
        if len(parts) > 1 and parts[0] in TYPE_FOLDERS:
            rep.error("docs-layout", r, f"type folders live under an audience folder: use docs/dev/{parts[0]}/ "
                      f"(for people building the project) or docs/user/{parts[0]}/ (for its end users)")
        type_dir = doc_type_dir(parts)
        if type_dir and typ not in ("index", "meta") and typ != DIATAXIS_DIRS[type_dir]:
            folder = type_dir if type_dir == "decisions" else f"{parts[0]}/{type_dir}"
            rep.error("diataxis", r, f"type '{typ}' does not belong in docs/{folder}/ (expects '{DIATAXIS_DIRS[type_dir]}')")
        audience = str(fm.get("audience") or "").strip()
        if audience and audience not in AUDIENCES:
            rep.error("doc-audience", r, f"audience '{audience}' not in {', '.join(AUDIENCES)}")
        if status == "placeholder":
            rep.info("placeholder", r, "unfilled placeholder: fill it or delete it")
        elif summary.upper().startswith("TODO"):
            rep.info("placeholder", r, "summary still says TODO: write the one-sentence summary")
        n_lines = len(text.splitlines())
        if status != "generated" and n_lines > DOC_MAX_LINES:
            rep.warn("doc-size", r, f"{n_lines} lines; split by topic so agents can load only what they need")
        if "related_code" in fm:
            _check_related_code(root, p, fm, rep)


def _check_related_code(root: Path, p: Path, fm: dict, rep: Report) -> None:
    r = rel(root, p)
    paths = fm.get("related_code") or []
    paths = paths if isinstance(paths, list) else [paths]
    verified = parse_date(fm.get("last_verified"))
    for code_path in map(str, paths):
        if any(c in code_path for c in "*?["):
            continue
        if not (root / code_path).exists():
            rep.error("related-code", r, f"related_code path does not exist: {code_path}")
            continue
        if verified:
            changed = parse_date(git_last_change(root, code_path))
            if changed and changed > verified:
                rep.warn("doc-stale", r, f"{code_path} changed {changed} after last_verified {verified}; re-verify and bump last_verified")


def check_adrs(root: Path, rep: Report) -> None:
    d = root / "docs" / "decisions"
    if not d.is_dir():
        return
    numbers: dict[str, Path] = {}
    by_num: dict[str, dict] = {}
    for p in sorted(d.glob("*.md")):
        if p.name in ("README.md", "INDEX.md"):
            continue
        r = rel(root, p)
        m = re.match(r"^(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$", p.name)
        if not m:
            rep.error("adr-name", r, "ADR files are named NNNN-kebab-title.md")
            continue
        if m.group(1) in numbers:
            rep.error("adr-number", r, f"number {m.group(1)} also used by {numbers[m.group(1)].name}; renumber with the latest first")
        numbers[m.group(1)] = p
        fm = read_fm(p)
        by_num[m.group(1)] = fm
        status = str(fm.get("status", ""))
        if status not in ADR_STATUSES:
            rep.error("adr-status", r, f"status '{status}' not in {', '.join(ADR_STATUSES)}")
        if status == "accepted" and not str(fm.get("date", "")).strip():
            rep.error("adr-date", r, "accepted ADRs need a date")
        if status == "superseded" and not fm.get("superseded_by"):
            rep.error("adr-supersede", r, "superseded ADRs need superseded_by")
    for num, fm in by_num.items():
        for key in ("supersedes", "superseded_by"):
            vals = fm.get(key) or []
            vals = vals if isinstance(vals, list) else [vals]
            for v in vals:
                if str(v).zfill(4) not in numbers:
                    rep.error("adr-supersede", rel(root, numbers[num]), f"{key} refers to missing ADR {v}")


# ---------------------------------------------------------------------- links
def check_links(root: Path, rep: Report) -> None:
    modules = load_modules(root)
    for p in iter_markdown(root):
        r = rel(root, p)
        generated = read_fm(p).get("status") == "generated"
        owner_mod = module_of(r, modules)
        for line, target in md_links(read_text(p)):
            dest = resolve_link(p, target, root)
            if dest is None:
                continue
            if not dest.exists():
                rep.error("broken-link", f"{r}:{line}", f"link target not found: {target}")
                continue
            try:
                dest_rel = dest.relative_to(root.resolve()).as_posix()
            except ValueError:
                rep.error("link-outside-repo", f"{r}:{line}", f"link leaves the repo: {target}")
                continue
            dest_mod = module_of(dest_rel, modules)
            if dest_mod and dest_mod != owner_mod and not generated:
                where = f"module '{owner_mod}'" if owner_mod else "core"
                rep.error("module-coupling", f"{r}:{line}",
                          f"{where} links into optional module '{dest_mod}' ({target}); cutting the module would break this. "
                          "Mention it in backticks instead of linking, or move the link into the module.")


# --------------------------------------------------------------- agent files
def check_agents_md(root: Path, rep: Report) -> None:
    top = root / "AGENTS.md"
    if not top.exists():
        rep.error("agents-md", "AGENTS.md", "missing root AGENTS.md")
    for p in sorted(root.rglob("AGENTS.md")):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        r = rel(root, p)
        text = read_text(p)
        n = text.count("\n") + (0 if text.endswith("\n") else 1)
        limit = ROOT_AGENTS_MAX_LINES if p == top else NESTED_AGENTS_MAX_LINES
        if n > limit:
            rep.error("agents-md-size", r, f"{n} lines > budget {limit}. Move detail into docs/ and link to it; every line here is paid for in every session.")
        if any(c in text for c in TREE_CHARS):
            rep.warn("agents-md-tree", r, "contains a directory tree; agents discover structure themselves. Keep only facts they cannot discover.")
        if re.search(r"\bTODO\b|<fill", text):
            rep.info("placeholder", r, "contains TODO/<fill> markers: complete before relying on it")


def check_placeholders(root: Path, rep: Report) -> None:
    for name in ("README.md", "SECURITY.md"):
        p = root / name
        if p.exists() and re.search(r"\bTODO\b|<fill", read_text(p)):
            rep.info("placeholder", name, "contains TODO/<fill> markers: complete before publishing")
    p = root / ".github" / "CODEOWNERS"
    if p.exists():
        lines = [line.strip() for line in read_text(p).splitlines() if line.strip()]
        if lines and all(line.startswith("#") for line in lines):
            rep.info("placeholder", ".github/CODEOWNERS", "entirely commented out; replace the placeholders or delete it")


def check_roles(root: Path, rep: Report) -> None:
    roles = load_roles(root)
    base = root / "agents" / "roles"
    if base.is_dir():
        for entry in sorted(base.iterdir()):
            if entry.is_file() and entry.suffix == ".md" and entry.name.lower() != "readme.md":
                rep.error("role", rel(root, entry),
                          f"roles live in agents/roles/<role>/{ROLE_FILE}: move this file to agents/roles/{entry.stem}/{ROLE_FILE}")
            elif entry.is_dir():
                if not (entry / ROLE_FILE).is_file():
                    rep.error("role", rel(root, entry), f"role folder has no {ROLE_FILE}")
                    continue
                if (entry / "skills").exists():
                    rep.error("role", rel(root, entry / "skills"),
                              f"skills live in {SKILLS_DIR}/ (one flat folder); move this folder's skills there and list them in the charter's `skills:`")
    if not roles:
        return
    seen_item: dict[str, str] = {}
    seen_file: dict[str, str] = {}
    for name, r in roles.items():
        p = f"agents/roles/{name}/{ROLE_FILE}"
        if r["error"]:
            rep.error("role", p, r["error"])
            continue
        fm = r["fm"]
        if fm is None:
            rep.error("role", p, "missing front matter")
            continue
        for k in ROLE_REQUIRED:
            if not fm.get(k):
                rep.error("role", p, f"missing '{k}'")
        listed = fm.get("skills")
        if "skills" not in fm or listed is None:
            rep.error("role", p, "missing 'skills' (a list of skill names; use [] for none)")
        elif not isinstance(listed, list) or not all(isinstance(s, str) and s for s in listed):
            rep.error("role", p, "skills must be a list of skill names, for example [review-work]")
        else:
            for s in sorted(set(listed)):
                if listed.count(s) > 1:
                    rep.error("role", p, f"skills lists '{s}' more than once")
                if not (root / SKILLS_DIR / s / "SKILL.md").is_file():
                    rep.error("role", p, f"skills names '{s}', but {SKILLS_DIR}/{s}/SKILL.md does not exist")
        if fm.get("role") != name:
            rep.error("role", p, f"role '{fm.get('role')}' must equal the folder name '{name}'")
        if "access" in fm and fm["access"] not in ACCESS_LEVELS:
            rep.error("role", p, f"access '{fm['access']}' must be one of: {', '.join(ACCESS_LEVELS)} (or leave it out)")
        if "use_when" in fm and not (isinstance(fm["use_when"], str) and fm["use_when"].strip()):
            rep.error("role", p, "use_when must be a short phrase that completes 'Use when ...' (or leave it out)")
        for key, seen in (("item_files", seen_item), ("writes_files", seen_file)):
            for f in fm.get(key) or []:
                if f in seen:
                    rep.error("ownership", p, f"{key} entry '{f}' is also claimed by role '{seen[f]}'; one writer per file")
                seen[str(f)] = name
    for folder, role in sorted(folder_owners(root).items()):
        if role not in roles:
            rep.error("ownership", f"{folder or '.'}/README.md", f"owner_role '{role}' is not a role in agents/roles/")
    for status, owner in DEFAULT_OWNER.items():
        if owner not in roles:
            rep.error("ownership", "tools/_lib.py",
                      f"DEFAULT_OWNER[{status!r}] = '{owner}' is not a role in agents/roles/")


def check_top_level_readmes(root: Path, rep: Report) -> None:
    for d in sorted(root.iterdir()):
        if not d.is_dir() or d.name.startswith(".") or d.name in SKIP_DIRS:
            continue
        readme = d / "README.md"
        r = f"{d.name}/README.md"
        if not readme.exists():
            rep.error("folder-readme", d.name + "/", "top-level folders need a README.md with summary and owner_role")
            continue
        fm = read_fm(readme)
        for k in ("summary", "owner_role"):
            if not str(fm.get(k) or "").strip():
                rep.error("folder-readme", r, f"front matter is missing '{k}'")
        if fm.get("status") == "placeholder":
            rep.info("placeholder", r, "unfilled placeholder: fill it or delete the folder")


CONFLICT_MAX_BYTES = 1_000_000  # bigger files are data or builds, not something a person merges by hand
CONFLICT_OPEN, CONFLICT_CLOSE = "<" * 7, ">" * 7  # built here so this file never holds a marker itself
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _scannable_files(root: Path) -> list[Path]:
    """Files worth reading for markers. In a git repo: tracked plus untracked-but-not-ignored (so .gitignore applies)."""
    if (root / ".git").exists():
        try:
            r = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                capture_output=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            r = None
        if r is not None and r.returncode == 0:
            # a set: git lists a conflicted file once per index stage
            names = sorted({n for n in r.stdout.decode("utf-8", "replace").split("\0") if n})
            return [root / n for n in names if not any(p in SKIP_DIRS for p in Path(n).parts)]
    return [p for p in sorted(root.rglob("*")) if not any(q in SKIP_DIRS for q in p.relative_to(root).parts)]


def _conflict_line(lines: list[str], fenced_md: bool) -> int | None:
    """1-based line of the first unresolved conflict: an opening marker with a closing one after it."""
    start: int | None = None
    fence = ""  # the opening fence run, e.g. "```"; empty outside a fence
    for n, line in enumerate(lines, 1):
        if fenced_md:
            m = FENCE_RE.match(line)
            if m:
                marker, rest = m.group(1), m.group(2)
                if not fence:
                    fence = marker
                elif marker[0] == fence[0] and len(marker) >= len(fence) and not rest.strip():
                    fence = ""
                continue
            if fence:
                continue
        if start is None:
            if line.startswith(CONFLICT_OPEN) and (len(line) == 7 or line[7] in " \t"):
                start = n
        elif line.startswith(CONFLICT_CLOSE) and (len(line) == 7 or line[7] in " \t"):
            return start
    return None


def check_conflict_markers(root: Path, rep: Report) -> None:
    """An update or a merge can leave conflict markers behind: fail loudly instead of waiting for a human search."""
    for p in _scannable_files(root):
        try:
            if not p.is_file() or p.is_symlink() or p.stat().st_size > CONFLICT_MAX_BYTES:
                continue
            raw = p.read_bytes()
            if b"\0" in raw[:8192]:
                continue
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if CONFLICT_OPEN not in text:  # cheap exit for nearly every file
            continue
        line = _conflict_line(text.splitlines(), p.suffix.lower() in (".md", ".markdown"))
        if line:
            rep.error("conflict-marker", f"{p.relative_to(root).as_posix()}:{line}",
                      "unresolved merge conflict: resolve it and remove the conflict markers")


def check_workspace_packages(root: Path, rep: Report) -> None:
    """Enforce README summaries and dependency boundaries in workspace folders (apps/*, packages/*)."""
    apps_dir = root / "apps"
    pkgs_dir = root / "packages"
    apps: dict[str, dict] = {}
    pkgs: dict[str, dict] = {}
    for kind, base, store in (("app", apps_dir, apps), ("package", pkgs_dir, pkgs)):
        if not base.is_dir():
            continue
        for d in sorted(base.iterdir()):
            if not d.is_dir() or d.name.startswith((".", "_")) or d.name in SKIP_DIRS:
                continue
            readme = d / "README.md"
            r = f"{base.name}/{d.name}/README.md"
            if not readme.exists():
                rep.error("workspace-readme", f"{base.name}/{d.name}/",
                          f"workspace {kind} '{d.name}' needs a README.md with a summary")
                continue
            try:
                fm, _ = parse_front_matter(read_text(readme))
            except FrontMatterError as exc:
                rep.error("front-matter", r, str(exc))
                continue
            fm = fm or {}
            if not str(fm.get("summary") or "").strip():
                rep.error("workspace-readme", r, "front matter is missing 'summary'")
            if fm.get("status") == "placeholder":
                rep.info("placeholder", r, "unfilled placeholder: fill it or delete the folder")
            store[d.name] = {"readme": r, "fm": fm}

    pkg_deps: dict[str, list[str]] = {}
    for kind, store in (("app", apps), ("package", pkgs)):
        for name, info in store.items():
            r = info["readme"]
            raw = info["fm"].get("depends_on") or []
            deps = [str(x).strip() for x in (raw if isinstance(raw, list) else [raw]) if str(x).strip()]
            norm_deps: list[str] = []
            for dep in deps:
                if dep.startswith("apps/") or dep in apps:
                    target_app = dep.split("/", 1)[1] if dep.startswith("apps/") else dep
                    msg = (f"package '{name}' depends on app '{target_app}'; packages must not depend on apps"
                           if kind == "package"
                           else f"app '{name}' depends on app '{target_app}'; apps may depend on packages, never on each other")
                    rep.error("workspace-boundary", r, msg)
                    continue
                pkg_name = dep.split("/", 1)[1] if dep.startswith("packages/") else dep
                if pkg_name == name and kind == "package":
                    rep.error("workspace-cycle", r, f"package '{name}' cannot depend on itself")
                    continue
                if pkg_name not in pkgs:
                    rep.error("workspace-boundary", r, f"depends_on package '{dep}' does not exist in packages/")
                    continue
                norm_deps.append(pkg_name)
            if kind == "package":
                pkg_deps[name] = norm_deps

    # Detect cycles across packages/*
    visiting: set[str] = set()
    visited: set[str] = set()

    def dfs(node: str, chain: list[str]) -> None:
        visiting.add(node)
        for nxt in pkg_deps.get(node, []):
            if nxt in visiting:
                cycle = " -> ".join(chain[chain.index(nxt):] + [nxt])
                rep.error("workspace-cycle", pkgs[node]["readme"], f"package dependency cycle: {cycle}")
            elif nxt not in visited and nxt in pkg_deps:
                dfs(nxt, chain + [nxt])
        visiting.remove(node)
        visited.add(node)

    for pkg_name in sorted(pkg_deps):
        if pkg_name not in visited:
            dfs(pkg_name, [pkg_name])


def check_skills(root: Path, rep: Report) -> None:
    # One flat lane: agents/skills/<name>/. `.claude/skills/` is generated from it.
    roles = load_roles(root)
    listed: set[str] = set()
    for role in roles.values():
        names = (role["fm"] or {}).get("skills") if not role["error"] else None
        if isinstance(names, list):
            listed.update(name for name in names if isinstance(name, str))
    for d in skill_folders(root):
        sk = d / "SKILL.md"
        r = rel(root, sk)
        if not sk.exists():
            rep.error("skill", rel(root, d), "skill folder has no SKILL.md")
            continue
        if roles and d.name not in listed:
            rep.error("skill-unlisted", r,
                      "no role charter lists this skill; add it to a charter's `skills:`, or delete the skill")
        text = read_text(sk)
        try:
            fm, body = parse_front_matter(text, SKILL_MAP_KEYS)
        except FrontMatterError as exc:
            rep.error("skill", r, str(exc))
            continue
        fm = fm or {}
        name, desc = str(fm.get("name", "")), str(fm.get("description", ""))
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
            rep.error("skill", r, "name must be 1-64 chars: lowercase letters, digits, single hyphens, no leading/trailing hyphen")
        if name != d.name:
            rep.error("skill", r, f"name '{name}' must match the folder '{d.name}'")
        if not desc.strip() or len(desc) > 1024:
            rep.error("skill", r, "description must be 1-1024 chars and say what the skill does and when to use it")
        if "compatibility" in fm and (
                not isinstance(fm["compatibility"], str) or not 1 <= len(fm["compatibility"]) <= SKILL_COMPATIBILITY_MAX_CHARS):
            rep.error("skill", r, f"compatibility must be a string of 1-{SKILL_COMPATIBILITY_MAX_CHARS} chars (or be left out)")
        allowed_tools = fm.get("allowed-tools")
        if "allowed-tools" in fm and not (
                isinstance(allowed_tools, str) and allowed_tools.strip() and not any(c.isspace() and c != " " for c in allowed_tools)):
            rep.error("skill", r, "allowed-tools must be a single-line string of space-separated tool names such as `Read Grep`, not a list or map")
        for field in sorted(set(fm) - set(SKILL_FIELDS)):
            rep.error("skill", r, f"field '{field}' is not in the Agent Skills specification; the source holds only "
                      f"{', '.join(SKILL_FIELDS)}. A tool-specific setting goes in metadata.invocation (value `user`) and is generated into the adapter copy")
        meta = fm.get("metadata")
        if "metadata" in fm and not isinstance(meta, dict):
            rep.error("skill", r, "metadata must hold indented `key: value` lines (invocation, requires), or be left out")
        for key, value in (meta or {}).items() if isinstance(meta, dict) else []:
            if key not in SKILL_METADATA:
                rep.error("skill", r, f"metadata key '{key}' is not allowed; use one of: {', '.join(SKILL_METADATA)}")
            elif value not in SKILL_METADATA[key]:
                rep.error("skill", r, f"metadata.{key} '{value}' is not allowed; use one of: {', '.join(SKILL_METADATA[key])}")
        sources = [sk, *sorted((d / "references").glob("*.md"))]
        for p in sources:
            source_text = read_text(p)
            for number, line in enumerate(source_text.splitlines(), start=1):
                if "<fill" in line or SKILL_STUB_RE.match(line):
                    rep.warn("skill-stub", f"{rel(root, p)}:{number}",
                             "unfinished skill text; fill it in or delete the skill")
        if not isinstance(meta, dict) or "requires" not in meta:
            for p in sources:
                for line, target in md_links(read_text(p)):
                    path = target.split("#", 1)[0]
                    if not path or re.match(r"^(?:https?:|mailto:)", path, re.I):
                        continue
                    if not (p.parent / path).resolve().is_relative_to(d.resolve()):
                        rep.error("skill-portable", f"{rel(root, p)}:{line}",
                                  f"links outside its own folder: {target}; a skill that does not declare "
                                  "requires: work-tracker must work when installed alone")
        n = len(body.strip().splitlines())
        if n > SKILL_BODY_MAX_LINES:
            rep.warn("skill-size", r, f"{n} body lines; keep it to about {SKILL_BODY_MAX_LINES} and move detail into references/")


# ------------------------------------------------------------------ work state
def check_items(root: Path, rep: Report) -> None:
    roles = set(load_roles(root))
    for item in iter_items(root):
        r = rel(root, item.record if item.record.exists() else item.path)
        if not ITEM_ID_RE.match(item.id):
            rep.error("item-id", r, "item ids look like YYYY-MM-DD-kebab-slug")
        if legacy_handoff(item):
            rep.error("item-record", rel(root, item.path / "handoff.md"), legacy_handoff_fix(item))
        if not item.record.exists():
            rep.error("item", rel(root, item.path), "work item folder has no brief.md: it carries the item's record")
            continue
        try:
            fm, _ = parse_front_matter(read_text(item.record))
        except FrontMatterError as exc:
            rep.error("item-record", r, str(exc))
            continue
        if not fm:
            if not legacy_handoff(item):  # a legacy folder already has its one clear line above
                rep.error("item-record", r, "missing front matter: the record of a work item")
            continue
        for k in ("id", "title", "status", "owner_role", "created", "updated"):
            if not str(fm.get(k) or "").strip():
                rep.error("item-record", r, f"missing '{k}'")
        if fm.get("id") != item.id:
            rep.error("item-record", r, f"id '{fm.get('id')}' must equal the item name '{item.id}'")
        status = str(fm.get("status", ""))
        if status not in STATUSES:
            rep.error("item-record", r, f"status '{status}' not in {', '.join(STATUSES)}")
            continue
        if roles and str(fm.get("owner_role")) not in roles:
            rep.error("item-record", r, f"owner_role '{fm.get('owner_role')}' is not a role")
        _check_record(item, fm, status, roles, r, rep)
        if status != "done" and not str(fm.get("next_action") or "").strip():
            rep.error("item-record", r, "next_action is empty: say what the next role should do")
        evidence = fm.get("evidence") or []
        evidence = [e for e in (evidence if isinstance(evidence, list) else [evidence]) if str(e).strip()]
        if status in NEEDS_EVIDENCE and not evidence:
            rep.error("item-record", r, f"status {status} needs evidence (commands run, links)")
        updated = parse_date(fm.get("updated"))
        if updated is None:
            rep.error("item-record", r, "updated must be an ISO date")
        else:
            age = (today() - updated).days
            if status in ACTIVE_STATUSES and age > STALE_DAYS:
                # Stale is computed, never a status, and only a note: an idle item must not fail CI (--strict).
                rep.note("item-stale", r, f"{status} and not updated for {age} days: continue it, re-plan it or cancel it")
            elif status in ("done", "canceled") and age > 7:
                rep.warn("item-archive", r, f"{status} for over a week; run tools/archive_item.py --sweep")


def _check_record(item, fm: dict, status: str, roles: set[str], r: str, rep: Report) -> None:
    """The machine record transition.py writes: who built it, who reviewed it, at which tier."""
    built_by = str(fm.get("built_by") or "").strip()
    reviewed_by = str(fm.get("reviewed_by") or "").strip()
    built_agent = str(fm.get("built_agent") or "").strip()
    reviewed_agent = str(fm.get("reviewed_agent") or "").strip()
    raw_tier = fm.get("review_tier")
    tier = raw_tier if isinstance(raw_tier, int) and not isinstance(raw_tier, bool) and raw_tier in REVIEW_TIERS else None
    if raw_tier not in (None, "") and tier is None:
        rep.error("item-record", r, f"review_tier '{raw_tier}' must be one of: {', '.join(map(str, REVIEW_TIERS))}")
    for key, value in (("built_by", built_by), ("reviewed_by", reviewed_by)):
        if roles and value and value not in roles:
            rep.error("item-record", r, f"{key} '{value}' is not a role")
    for key, value in (("built_agent", built_agent), ("reviewed_agent", reviewed_agent)):
        if value and not AGENT_RE.fullmatch(value):
            rep.error("item-record", r, f"{key} '{value}' must look like <vendor>/<model>")
    if status in ("review", "done") and not built_by:
        rep.error("item-record", r, f"status {status} needs built_by; move the item through doing with transition.py --by <builder>")
    if status == "done":
        if not reviewed_by:
            rep.error("item-record", r, "status done needs reviewed_by; move the item from review with transition.py --by <reviewer> --tier <0|1|2>")
        if tier is None:
            rep.error("item-record", r, f"status done needs review_tier, one of: {', '.join(map(str, REVIEW_TIERS))}")
    if tier is not None and tier >= INDEPENDENT_TIER:
        if reviewed_by and built_by and reviewed_by == built_by:
            rep.error("self-review", r, f"reviewed_by '{reviewed_by}' cannot be the role that built the item at tier {tier}")
        problem = agent_independence_problem(built_agent, reviewed_agent, tier)
        if problem:
            rep.error("self-review", r, f"reviewed_agent '{reviewed_agent}': {problem}")
        if status == "done" and not item.light and not (item.path / "review.md").exists():
            rep.error("item-record", r, f"status done at tier {tier} needs review.md in {item.id}/")


# ---------------------------------------------------------------------- memory
def check_memory(root: Path, rep: Report) -> None:
    """memory/<name>.md: one fact per file, with name (the file stem), description, type and updated."""
    base = root / MEMORY_DIR
    if not base.is_dir():
        return
    for p in sorted(base.glob("*.md")):
        if p.name in ("README.md", MEMORY_INDEX):
            continue
        r = rel(root, p)
        try:
            fm, _ = parse_front_matter(read_text(p))
        except FrontMatterError as exc:
            rep.error("memory", r, str(exc))
            continue
        if not fm:
            rep.error("memory", r, "missing front matter (name, description, type, updated)")
            continue
        missing = [k for k in ("name", "description", "type", "updated") if not str(fm.get(k) or "").strip()]
        if missing:
            rep.error("memory", r, f"missing keys: {', '.join(missing)}")
        if not FACT_NAME_RE.match(p.stem):
            rep.error("memory", r, "fact files are named in lowercase kebab-case")
        if fm.get("name") and str(fm["name"]) != p.stem:
            rep.error("memory", r, f"name '{fm['name']}' must equal the file name '{p.stem}'")
        if fm.get("type") and str(fm["type"]) not in MEMORY_TYPES:
            rep.error("memory", r, f"type '{fm['type']}' not in {', '.join(MEMORY_TYPES)}")
        if fm.get("updated") and parse_date(fm.get("updated")) is None:
            rep.error("memory", r, "updated must be an ISO date")
        if len(str(fm.get("description") or "")) > SUMMARY_MAX:
            rep.error("memory", r, f"description is over {SUMMARY_MAX} characters: one line, the index shows it")


def check_queue(root: Path, rep: Report) -> None:
    p = root / "work" / "HUMAN.md"
    if not p.exists():
        return
    r = rel(root, p)
    text = read_text(p)
    if not re.search(r"^## Open\s*$", text, re.M) or not re.search(r"^## Answered\s*$", text, re.M):
        rep.error("human-queue", r, "needs '## Open' and '## Answered' headings")
        return
    seen: set[str] = set()
    for q in parse_queue(text):
        where = f"{r}:{q['line']}"
        if q["id"] is None:
            rep.error("human-queue", where, f"entry '{q['title']}' must be headed '### Q-0001: title'")
            continue
        if q["id"] in seen:
            rep.error("human-queue", where, f"duplicate id {q['id']}")
        seen.add(q["id"])
        if q["section"] == "open":
            for k in ("asked_by", "date", "recommended", "if_no_answer", "cost_of_wrong"):
                if not q["fields"].get(k):
                    rep.error("human-queue", where, f"{q['id']} is missing '{k}': give a recommendation, a default, and the cost of guessing wrong")
            d = parse_date(q["fields"].get("date"))
            if d and (today() - d).days > QUESTION_WARN_DAYS:
                rep.warn("human-queue", where, f"{q['id']} has waited {(today() - d).days} days: apply its if_no_answer default only if the question may default; an irreversible decision or an ambiguous directive stays open until the human answers")
        elif not q["fields"].get("answer"):
            rep.error("human-queue", where, f"{q['id']} is in Answered but has no answer")


# ------------------------------------------------------------ generated state
def check_generated(root: Path, rep: Report, adapters_ok: bool = True) -> None:
    stale, orphans = sync_indexes.stale_outputs(root)
    for p in stale:
        rep.error("generated-drift", rel(root, p), "generated file is out of date: run `python3 tools/sync_indexes.py`")
    for p in orphans:
        rep.error("generated-drift", rel(root, p), "orphan generated index: run `python3 tools/sync_indexes.py`")
    if adapters_ok:
        try:
            problems = sync_agents.drift(root)
        except TargetsError as exc:
            rep.error("adapters", "agents/adapters/targets.json", str(exc))
            return
        except (ValueError, OSError, RecursionError) as exc:
            rep.error("adapters", "agents/adapters/", f"cannot check generated files: {exc}")
            return
        for problem in problems:
            rep.error("adapter-drift", "agents/adapters/", f"{problem}: run `python3 tools/sync_agents.py`")


def check_modules(root: Path, rep: Report) -> None:
    for name, m in load_catalog(root).items():
        if not module_present(root, m):
            continue
        absent = [p for p in m.get("paths", []) if not (root / p).exists()]
        if absent:
            rep.warn("module-partial", "tools/modules.json",
                     f"module '{name}' is partly present (missing: {', '.join(absent)}); finish the cut with remove_module.py --apply or restore it")
        for dep in m.get("requires") or []:
            if dep not in load_modules(root):
                rep.error("module-requires", "tools/modules.json", f"module '{name}' requires '{dep}', which is not installed")


def check_eval_tasks(root: Path, rep: Report) -> None:
    tasks_dir = root / "agents" / "evals" / "tasks"
    if not tasks_dir.is_dir():
        return
    for p in sorted(tasks_dir.glob("*.md")):
        if p.name.lower() == "readme.md":
            continue  # the harness skips the folder README too
        where = rel(root, p)
        try:
            fm, _ = parse_front_matter(read_text(p))
        except FrontMatterError as exc:
            rep.error("eval-task-front-matter", where, f"malformed front matter: {exc}")
            continue
        try:
            check_task_role(root, (fm or {}).get("needs_role"), where)
        except ValueError as exc:
            rep.error("eval-task-role", where, str(exc))


def check_adapters_config(root: Path, rep: Report) -> bool:
    p = root / "agents" / "adapters" / "targets.json"
    if not p.exists():
        return True
    try:
        targets = load_targets(root)
    except TargetsError as exc:
        rep.error("adapters", "agents/adapters/targets.json", str(exc))
        return False
    return _check_claude_extras(root, targets.get("claude", {}), rep)


def _check_claude_extras(root: Path, claude: dict, rep: Report) -> bool:
    """`models` (role -> model) and `disallowed_tools` (access level -> tool names) in the claude target."""
    where = "agents/adapters/targets.json"
    ok = True
    models = claude.get("models", {})
    if not isinstance(models, dict) or any(
            not isinstance(v, str) or not v.strip() or has_control_chars(v) for v in models.values()):
        rep.error("adapters", where, "claude.models must map a role name to a model alias or id (a non-empty one-line string)")
        ok = False
    else:
        roles = load_roles(root)
        for role in models:
            if roles and role not in roles:
                rep.error("adapters", where, f"claude.models names '{role}', which is not a role in agents/roles/")
                ok = False
    table = claude.get("disallowed_tools", {})
    if not isinstance(table, dict):
        rep.error("adapters", where, "claude.disallowed_tools must map an access level to a list of tool names")
        return False
    for level, tools in table.items():
        if level not in RESTRICTING_LEVELS:
            rep.error("adapters", where,
                      f"claude.disallowed_tools key '{level}' must be one of: {', '.join(RESTRICTING_LEVELS)} "
                      "('full' is the default and cannot restrict)")
            ok = False
        elif not isinstance(tools, list) or not all(isinstance(t, str) and TOOL_NAME_RE.fullmatch(t) for t in tools):
            rep.error("adapters", where, f"claude.disallowed_tools['{level}'] must be a list of plain tool names such as Edit")
            ok = False
    return ok


# ------------------------------------------------------------------------ main
def run_all(root: Path) -> Report:
    rep = Report()
    check_docs(root, rep)
    check_adrs(root, rep)
    check_links(root, rep)
    check_agents_md(root, rep)
    check_placeholders(root, rep)
    check_roles(root, rep)
    check_top_level_readmes(root, rep)
    check_workspace_packages(root, rep)
    check_skills(root, rep)
    check_items(root, rep)
    check_memory(root, rep)
    check_queue(root, rep)
    check_modules(root, rep)
    check_eval_tasks(root, rep)
    adapters_ok = check_adapters_config(root, rep)
    check_generated(root, rep, adapters_ok)
    check_conflict_markers(root, rep)
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strict", action="store_true", help="warnings fail too")
    ap.add_argument("--json", action="store_true", help="print findings as JSON")
    ap.add_argument("--stubs", action="store_true", help="list placeholders and exit 0")
    args = ap.parse_args(argv)
    root = repo_root()
    rep = run_all(root)
    if args.stubs:
        stubs = [f for f in rep.items if f.level == "info"]
        for f in stubs:
            print(f"{f.where}  {f.msg}")
        print(f"{len(stubs)} placeholder(s)")
        return 0
    if args.json:
        print(json.dumps([asdict(f) for f in rep.items], indent=2))
    else:
        order = {"error": 0, "warn": 1, "note": 2, "info": 3}
        for f in sorted(rep.items, key=lambda f: (order[f.level], f.code, f.where)):
            if f.level == "info":
                continue
            print(f"{f.level.upper():<5}  {f.code:<16} {f.where}  {f.msg}")
        e, w, n, i = rep.count("error"), rep.count("warn"), rep.count("note"), rep.count("info")
        if e or w:
            print(f"-- {e} error(s), {w} warning(s), {n} note(s), {i} placeholder(s)")
        else:
            print(f"ok ({i} placeholder(s); list them with: python3 tools/check.py --stubs)")
    failed = rep.count("error") > 0 or (args.strict and rep.count("warn") > 0)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
