#!/usr/bin/env python3
"""Generate tool-specific adapters from the tool-neutral harness in agents/.

Source of truth:  agents/roles/<role>/ROLE.md (its `skills:` list), agents/skills/*/ (one flat folder), every AGENTS.md
Generated for Claude Code (when enabled in agents/adapters/targets.json):
  .claude/agents/<role>.md        subagent definitions (name + description + charter; plus `model` and
                                  `disallowedTools` when targets.json maps them, and `skills` listing the
                                  skills only that role lists, see adapters/README.md)
  .claude/skills/<name>/...       copies of the open-standard skill folders (flat)
  <dir>/CLAUDE.md                 one-line shim importing the sibling AGENTS.md
                                  (Claude Code reads CLAUDE.md instead of AGENTS.md
                                  when both exist, so each AGENTS.md needs a shim)
Everything generated is recorded in agents/adapters/manifest.json. Never edit
generated files by hand; edit the source and re-run this tool.

Other agent tools read AGENTS.md and the plain files in agents/ directly. This sync
supports Claude Code only; use a dedicated compiler for other tools' native files.

Usage: python3 tools/sync_agents.py [--check]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import (  # noqa: E402
    RESTRICTING_LEVELS, SKIP_DIRS, TOOL_NAME_RE, TargetsError, folder_owners, inside_root, load_roles, load_targets, read_fm, read_text,
    claude_skill_text, read_skill_fm, repo_root, sha256_bytes, skill_folders, skill_listers, write_text, yaml_scalar,
)

MANIFEST = "agents/adapters/manifest.json"
SHIM = "@AGENTS.md\n"


def _is_claude_output(rel: str, cfg: dict) -> bool:
    """Whether a stale manifest path is in a location owned by the Claude adapter."""
    output_dirs = {".claude/agents", ".claude/skills"}
    for key, default in (("agents_dir", ".claude/agents"), ("skills_dir", ".claude/skills")):
        configured = cfg.get(key, default)
        if isinstance(configured, str) and configured.strip("/"):
            output_dirs.add(configured.rstrip("/"))
    return (
        rel == "CLAUDE.md"
        or rel.endswith("/CLAUDE.md")
        or any(rel.startswith(f"{directory}/") for directory in output_dirs)
    )


def _agents_md_dirs(root: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not (
            Path(dirpath).relative_to(root).parts[:1] == ("work",) and d in ("archive", ".locks")))
        if "AGENTS.md" in filenames:
            found.append(Path(dirpath))
    return found


def _role_description(role: str, fm: dict) -> str:
    """The mission plus when to pick this role. A charter's `use_when` says it; without one the role is
    picked when it owns the item (flow roles). A role that is called, not handed an item, sets `use_when`."""
    mission = " ".join(str(fm.get("mission", "")).split())
    when = fm.get("use_when")
    if isinstance(when, str) and when.strip():
        return f"{mission} Use when {' '.join(when.split()).rstrip('. ')}."
    return f"{mission} Use when a work item's owner_role is {role}."


def _preloadable_skills(root: Path) -> dict[str, list[str]]:
    """Role -> the skills that only that role lists, in name order. A Claude subagent preloads only the skills
    it lists (it may find others itself, but only if it decides to). Claude Code does not preload a skill that
    sets `disable-model-invocation`, so a skill with `metadata.invocation: user` is left out. A skill that
    several roles list is not preloaded: its full text would be added to each of them. A SKILL.md whose front
    matter cannot be read is still listed: check.py reports it."""
    out: dict[str, list[str]] = {}
    for skill, roles in sorted(skill_listers(load_roles(root)).items()):
        sk = root / "agents" / "skills" / skill / "SKILL.md"
        if len(roles) != 1 or not sk.is_file():
            continue
        meta = read_skill_fm(sk).get("metadata")
        if isinstance(meta, dict) and meta.get("invocation") == "user":
            continue
        out.setdefault(roles[0], []).append(skill)
    return out


def _invalid_skill_metadata(root: Path) -> list[str]:
    """SKILL.md files whose `metadata` is present but not a one-level map. check.py reports the shape in
    detail; the sync refuses them so a malformed source is never copied into every adapter silently."""
    out: list[str] = []
    for sk in skill_folders(root):
        md = sk / "SKILL.md"
        if not md.is_file():
            continue
        fm = read_skill_fm(md)
        if "metadata" in fm and not isinstance(fm["metadata"], dict):
            out.append(f"agents/skills/{sk.name}/SKILL.md")
    return out


def _claude_extra_head(role: str, fm: dict, cfg: dict, skills: list[str] | None = None) -> list[str]:
    """Optional subagent front matter lines: `model` (from `models` in targets.json), `disallowedTools`
    (the charter's `access` looked up in `disallowed_tools`) and `skills` (the role's own skills, preloaded
    in full at startup). Config that check.py would reject adds nothing, so a bad targets.json never
    crashes the sync."""
    lines: list[str] = []
    models = cfg.get("models")
    model = models.get(role) if isinstance(models, dict) else None
    if isinstance(model, str) and model.strip():
        try:
            lines.append(f"model: {yaml_scalar(model.strip())}")
        except ValueError:  # a line break or control character; check.py reports it too
            raise ValueError(
                f"agents/adapters/targets.json: claude.models['{role}'] must be one line without control characters"
            ) from None
    level = fm.get("access")
    table = cfg.get("disallowed_tools")
    tools = table.get(level) if isinstance(table, dict) and level in RESTRICTING_LEVELS else None
    if isinstance(tools, list) and tools and all(isinstance(t, str) and TOOL_NAME_RE.fullmatch(t) for t in tools):
        lines.append("disallowedTools: " + ", ".join(tools))  # the comma-separated form Claude Code documents
    if skills:
        lines.append("skills:")  # the block-list form from Claude Code's subagent docs
        lines.extend(f"  - {yaml_scalar(name)}" for name in skills)
    return lines


def _role_brief(role: str, fm: dict, body: str, owned: list[str]) -> list[str]:
    """Lines of a role adapter after its front matter; every tool-specific adapter shares them."""

    def lst(key: str) -> str:
        v = fm.get(key) or []
        return ", ".join(str(x) for x in v) if isinstance(v, list) and v else "(none)"

    folders = ", ".join(owned + [str(f) for f in (fm.get("writes_files") or [])]) or "(none)"
    return [
        f"You are the **{role}** role for this repository.",
        "",
        f"Before acting, read `AGENTS.md`, your charter `agents/roles/{role}/ROLE.md`, and `agents/protocols/lifecycle.md`.",
        "",
        f"- Reads: {lst('reads')}",
        f"- Folders and files you exclusively own: {folders}",
        f"- Work-item files you exclusively write: {lst('item_files')}",
        f"- Never: {lst('never')}",
        f"- Done when: {fm.get('done_when', '')}",
        f"- Escalate when: {fm.get('escalate_when', '')}",
        "",
        body.strip(),
        "",
        f"> Generated from `agents/roles/{role}/ROLE.md` by `tools/sync_agents.py`. Do not edit.",
        "",
    ]


def render_subagent(role: str, fm: dict, body: str, owned: list[str], extra_head: list[str] | None = None) -> str:
    head = ["---", f"name: {role}", f"description: {yaml_scalar(_role_description(role, fm))}",
            *(extra_head or []), "---"]
    return "\n".join(head + _role_brief(role, fm, body, owned))


def _role_files(root: Path) -> list[tuple[str, dict, str, list[str]]]:
    owners = folder_owners(root)
    return [
        (role, r["fm"], r["body"], [f"`{f}/`" for f, who in sorted(owners.items()) if who == role and f])
        for role, r in load_roles(root).items() if r["fm"]
    ]


def _claude_outputs(root: Path, cfg: dict) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    agents_dir = cfg.get("agents_dir", ".claude/agents")
    skills_dir = cfg.get("skills_dir", ".claude/skills")
    preload = _preloadable_skills(root)
    for role, fm, body, owned in _role_files(root):
        out[f"{agents_dir}/{role}.md"] = render_subagent(
            role, fm, body, owned, _claude_extra_head(role, fm, cfg, preload.get(role))).encode("utf-8")
    # Every skill folder of agents/skills/ lands flat in `.claude/skills/<name>/`.
    for sk in skill_folders(root):
        if (sk / "SKILL.md").exists():
            for f in sorted(sk.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    source = f.relative_to(root).as_posix()
                    if not inside_root(root, source, resolve=True):
                        problem = "must resolve inside the repository"
                    elif f.resolve().relative_to(root.resolve()).parts[:1] == (".git",):
                        problem = "must not resolve into .git/"  # git metadata can hold credentials
                    else:
                        problem = ""
                    if problem:
                        print(f"warning: skipped skill source {source!r}: {problem}", file=sys.stderr)
                        continue
                    data = f.read_bytes()
                    if f == sk / "SKILL.md":
                        data = claude_skill_text(data.decode("utf-8")).encode("utf-8")
                    out[f"{skills_dir}/{sk.name}/{f.relative_to(sk).as_posix()}"] = data
    if cfg.get("claude_md_shims", True):
        for d in _agents_md_dirs(root):
            rel = (d / "CLAUDE.md").relative_to(root).as_posix()
            out[rel] = SHIM.encode("utf-8")
    return out


def expected_outputs(root: Path) -> dict[str, bytes]:
    """Map of repo-relative POSIX path -> bytes that the adapters should contain."""
    targets = load_targets(root)
    out: dict[str, bytes] = {}
    for name, build in (("claude", _claude_outputs),):
        cfg = targets.get(name, {})
        if cfg.get("enabled"):
            out.update(build(root, cfg))
    return out


def manifest_for(files: dict[str, bytes]) -> str:
    data = {"generated_by": "tools/sync_agents.py", "files": {k: sha256_bytes(v) for k, v in sorted(files.items())}}
    return json.dumps(data, indent=2) + "\n"


def _previous_manifest(root: Path) -> dict[str, str]:
    p = root / MANIFEST
    if not p.exists():
        return {}
    try:
        data = json.loads(read_text(p))
    except (ValueError, OSError, RecursionError):
        return {}
    files = data.get("files") if isinstance(data, dict) else None
    return files if isinstance(files, dict) else {}


def _validate_destinations(root: Path, files: dict[str, bytes]) -> None:
    """Check full destinations too: a safe output directory may contain a symlink out."""
    for rel in (*files, MANIFEST):
        if not inside_root(root, rel):
            raise TargetsError(f"generated destination {rel!r} must be a relative path inside the repository")


def drift(root: Path) -> list[str]:
    """Human-readable list of differences between disk and what sync would write."""
    want = expected_outputs(root)
    _validate_destinations(root, want)
    problems = []
    for rel, data in sorted(want.items()):
        p = root / rel
        if not p.exists():
            problems.append(f"missing generated file: {rel}")
        elif p.read_bytes() != data:
            problems.append(f"generated file differs from its source: {rel}")
    for rel in sorted(set(_previous_manifest(root)) - set(want)):
        if (root / rel).exists():
            problems.append(f"stale generated file (source removed): {rel}")
    mp = root / MANIFEST
    if want or mp.exists():
        if not mp.exists() or read_text(mp) != manifest_for(want):
            problems.append(f"manifest out of date: {MANIFEST}")
    return problems


def sync(root: Path) -> list[str]:
    want = expected_outputs(root)
    _validate_destinations(root, want)  # Refuse every unsafe destination before writing or removing anything.
    prev = _previous_manifest(root)
    claude_cfg = load_targets(root).get("claude", {})
    log: list[str] = []
    for rel, data in sorted(want.items()):
        p = root / rel
        if p.exists() and p.read_bytes() == data:
            continue
        if p.exists() and rel not in prev and p.read_bytes() != data:
            log.append(f"SKIPPED {rel}: exists and is not generated; move or delete it, then re-run")
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        log.append(f"wrote {rel}")
    for rel in sorted(set(prev) - set(want)):
        if not _is_claude_output(rel, claude_cfg) or not inside_root(root, rel):
            continue
        p = root / rel
        if p.is_file() or p.is_symlink():
            p.unlink()
            log.append(f"removed {rel}")
            parent = p.parent
            while parent != root:
                parent_rel = parent.relative_to(root).as_posix()
                if not inside_root(root, parent_rel) or parent.is_symlink():
                    break
                try:
                    if not parent.exists() or not parent.is_dir() or any(parent.iterdir()):
                        break
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
    if want or (root / MANIFEST).exists():
        mp = root / MANIFEST
        content = manifest_for({k: v for k, v in want.items() if (root / k).exists() and (root / k).read_bytes() == v})
        if not mp.exists() or read_text(mp) != content:
            write_text(mp, content)
            log.append(f"wrote {MANIFEST}")
    return log


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if adapters are out of date")
    args = ap.parse_args(argv)
    root = repo_root()
    bad = _invalid_skill_metadata(root)
    if bad:
        for p in bad:
            print(f"{p}: metadata must hold indented `key: value` lines (invocation, requires), or be left out; "
                  f"run `python3 tools/check.py`")
        return 1
    try:
        if args.check:
            problems = drift(root)
            for p in problems:
                print(p)
            return 1 if problems else 0
        log = sync(root)
        print("\n".join(log) if log else "adapters already up to date")
        return 1 if any(line.startswith("SKIPPED") for line in log) else 0
    except TargetsError as exc:
        print(f"agents/adapters/targets.json: {exc}")
        return 1
    except (ValueError, OSError, RecursionError) as exc:
        print(f"error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
