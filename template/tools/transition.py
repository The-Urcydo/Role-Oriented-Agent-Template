#!/usr/bin/env python3
"""Move a work item to a new status, enforcing the lifecycle and writing the machine record.

Usage:
  python3 tools/transition.py <item-id-or-unique-fragment> <status> --by ROLE --next "what the next role should do"
        [--owner ROLE] [--evidence "command or link"]... [--agent VENDOR/MODEL] [--tier 0|1|2]
  python3 tools/transition.py <item-id-or-unique-fragment> --next "..." [--owner ROLE] [--evidence "..."]
        (no status: change only the next step, owner or evidence; the status stays as it is)

Rules (see agents/protocols/lifecycle.md):
  * only transitions listed in the state machine are allowed: todo, doing, review, done, blocked, canceled
  * every status change needs --by ROLE, so the actor is recorded
  * every status except `done` needs --next (blocked: say what unblocks it)
  * review and done need evidence (new --evidence or already in the item's front matter)
  * built_by is set once, from --by, when the item first enters doing (or review, if it was created past doing),
    and is never overwritten; --agent records built_agent beside it (and is ignored, with a note, once built_by is set)
  * done (only from review) needs --tier 0, 1 or 2 and records reviewed_by (from --by), reviewed_agent
    (from --agent, optional) and review_tier
  * tier 1 and 2: --by must differ from built_by and a full item needs review.md. When both agents are recorded, tier 1
    refuses the same agent and tier 2 the same vendor (the part of <vendor>/<model> before the first "/", compared
    case-insensitively). Tier 0 is the builder's self-check: none of these rules applies
  * done is refused when the brief's Security review section says required and security-review.md is missing
  * the next owner defaults to the role in DEFAULT_OWNER; override with --owner
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_indexes  # noqa: E402
from _lib import (  # noqa: E402
    AGENT_RE, DEFAULT_OWNER, INDEPENDENT_TIER, NEEDS_EVIDENCE, REVIEW_TIERS, STATUSES, TRANSITIONS, FrontMatterError,
    agent_independence_problem, file_lock, find_item, legacy_handoff, legacy_handoff_fix, load_roles,
    parse_front_matter, read_text, repo_root, set_fm_value, today, write_text, yaml_list, yaml_scalar,
)


# The moves that can record an agent: the builder's first pick-up (doing, or review for an item created past doing) and done.
AGENT_STATUSES = ("doing", "review", "done")
_SECURITY_HEADING_RE = re.compile(r"^##\s+security review\s*$", re.IGNORECASE)


def _security_section(brief: str) -> str | None:
    """The text under a brief's Security review heading, or None when the brief has no such section."""
    lines = brief.splitlines()
    for index, line in enumerate(lines):
        if _SECURITY_HEADING_RE.match(line.strip()):
            body: list[str] = []
            for after in lines[index + 1:]:
                if re.match(r"^#{1,3}\s+", after):
                    break
                body.append(after)
            return "\n".join(body).strip()
    return None


def _security_required(brief: str) -> bool:
    """True when the section states `required`. The template placeholder is not a decision."""
    section = _security_section(brief)
    if not section:
        return False
    first = section.lstrip("*-_ \t").strip()
    if first.lower().startswith("required or not needed"):
        return False
    return bool(re.match(r"required\b", first, re.IGNORECASE))


def _apply_record(text: str, fm: dict, target: str, by_role: str, agent: str | None, tier: int | None) -> str:
    """Write the machine record for a move into `target`: who built it, then who reviewed it at which tier."""
    built_by = str(fm.get("built_by") or "").strip()
    records_builder = target in ("doing", "review") and not built_by
    if records_builder:
        text = set_fm_value(text, "built_by", yaml_scalar(by_role))
        if agent:
            text = set_fm_value(text, "built_agent", yaml_scalar(agent))
        return text
    if target != "done":
        return text
    if not built_by:
        raise ValueError("no builder is recorded: move the item through doing with --by <builder> before reviewing it")
    if tier is not None and tier >= INDEPENDENT_TIER:
        if by_role == built_by:
            raise ValueError(
                f"independent review required: role '{by_role}' built this item and cannot mark it done at tier {tier} "
                "(tier 0 is the builder's self-check)"
            )
        problem = agent_independence_problem(str(fm.get("built_agent") or "").strip(), (agent or "").strip(), tier)
        if problem:
            raise ValueError(f"independent review required: {problem}")
    text = set_fm_value(text, "reviewed_by", yaml_scalar(by_role))
    if agent:
        text = set_fm_value(text, "reviewed_agent", yaml_scalar(agent))
    return set_fm_value(text, "review_tier", str(tier))


def _check_flags(target: str | None, agent: str | None, tier: int | None) -> None:
    if tier is not None:
        if isinstance(tier, bool) or tier not in REVIEW_TIERS:
            raise ValueError(f"--tier must be one of: {', '.join(map(str, REVIEW_TIERS))}")
        if target != "done":
            raise ValueError("--tier applies only to done: it records the review tier")
    if agent is not None:
        if not AGENT_RE.fullmatch(agent):
            raise ValueError(
                f"--agent '{agent}' must look like <vendor>/<model>, with no spaces, for example anthropic/claude-opus-4.5"
            )
        if target not in AGENT_STATUSES:
            raise ValueError(
                f"--agent applies only to a move to {', '.join(AGENT_STATUSES)}: the first builder and the reviewer are recorded"
            )


def transition(root: Path, query: str, target: str | None, next_action: str | None,
               owner: str | None, evidence: list[str], by_role: str | None = None,
               agent: str | None = None, tier: int | None = None) -> str:
    if target is not None and target not in STATUSES:
        raise ValueError(f"unknown status '{target}'; use one of: {', '.join(STATUSES)}")
    _check_flags(target, agent, tier)
    roles = load_roles(root)
    if by_role and roles and by_role not in roles:
        raise ValueError(f"unknown role '{by_role}'; roles: {', '.join(sorted(roles))}")
    item = find_item(root, query)
    if not item.record.exists():
        raise FileNotFoundError(
            legacy_handoff_fix(item) if legacy_handoff(item) else f"{item.id} has no brief.md (it carries the item's record)"
        )
    with file_lock(root, f"item-{item.id}"):
        text = read_text(item.record)
        try:
            fm, _ = parse_front_matter(text)
        except FrontMatterError as exc:
            raise ValueError(f"the item's front matter is invalid: {exc}") from exc
        if not fm:
            raise ValueError(
                legacy_handoff_fix(item) if legacy_handoff(item) else f"{item.record.name} has no front matter"
            )
        current = str(fm.get("status", ""))
        if current not in TRANSITIONS:
            raise ValueError(f"current status '{current}' is not a valid status")
        if target is None or target == current:
            if agent is not None or tier is not None:
                raise ValueError("--agent and --tier apply only to a status change")
            return _update_in_place(root, item, text, fm, current, next_action, owner, evidence, by_role)
        if target not in TRANSITIONS[current]:
            allowed = ", ".join(sorted(TRANSITIONS[current])) or "(none: this status is final)"
            raise ValueError(f"cannot move {current} -> {target}; allowed from {current}: {allowed}")
        if target != "done" and not (next_action or "").strip():
            raise ValueError(f"--next is required for {target}" + (" (say what unblocks it)" if target == "blocked" else ""))
        old_ev = fm.get("evidence") or []
        old_ev = old_ev if isinstance(old_ev, list) else [old_ev]
        all_ev = [str(e) for e in old_ev if str(e).strip()] + [e for e in evidence if e.strip()]
        if target in NEEDS_EVIDENCE and not all_ev:
            raise ValueError(f"{target} needs evidence: pass --evidence '<command run or link>'")
        if target == "done" and tier is None:
            raise ValueError(
                "done needs --tier 0, 1 or 2: the review tier the change got "
                "(python3 tools/review_tier.py computes the minimum from the diff)"
            )
        if target == "done" and tier >= INDEPENDENT_TIER and not item.light and not (item.path / "review.md").exists():
            raise ValueError(f"done at tier {tier} needs {item.id}/review.md written by the reviewer")
        if target == "done" and not item.light:
            brief = item.path / "brief.md"
            if (
                brief.is_file()
                and _security_required(read_text(brief))
                and not (item.path / "security-review.md").is_file()
            ):
                raise ValueError(
                    f"{item.id} cannot be done: its brief requires a security review and "
                    f"{item.id}/security-review.md is missing. The reviewer applies the security lens itself: "
                    "follow the review-security skill and create it with "
                    "python3 tools/item_file.py <id> security-review."
                )
        if not by_role:
            raise ValueError(f"--by <role> is required for status changes ({current} -> {target})")
        redundant = bool(agent) and target in ("doing", "review") and bool(str(fm.get("built_by") or "").strip())
        text = _apply_record(text, fm, target, by_role, None if redundant else agent, tier)
        new_owner = owner or DEFAULT_OWNER[target]
        if roles and new_owner not in roles:
            raise ValueError(f"unknown role '{new_owner}'; roles: {', '.join(sorted(roles))}")
        text = set_fm_value(text, "status", target)
        text = set_fm_value(text, "owner_role", new_owner)
        if next_action:
            text = set_fm_value(text, "next_action", yaml_scalar(next_action.strip()))
        elif target == "done":
            text = set_fm_value(text, "next_action", yaml_scalar("archive"))
        text = set_fm_value(text, "evidence", yaml_list(all_ev))
        text = set_fm_value(text, "updated", today().isoformat())
        write_text(item.record, text)
        sync_indexes.write_outputs(root)
    note = "; --agent ignored: built_by is already recorded" if redundant else ""
    return f"{item.id}: {current} -> {target} (owner: {new_owner}){note}"


def _update_in_place(root: Path, item, text: str, fm: dict, current: str, next_action: str | None,
                     owner: str | None, evidence: list[str], by_role: str | None = None) -> str:
    """Change next step, owner or evidence without moving the status. Caller holds the item lock."""
    evidence = [e for e in evidence if e.strip()]
    if by_role:
        raise ValueError("--by applies only to a status change; pass the target status")
    if not ((next_action or "").strip() or owner or evidence):
        raise ValueError("nothing to change: pass a status, or at least one of --next, --owner, --evidence")
    if current in ("done", "canceled"):
        raise ValueError(f"{current} is final; there is nothing left to hand over")
    if owner:
        roles = load_roles(root)
        if roles and owner not in roles:
            raise ValueError(f"unknown role '{owner}'; roles: {', '.join(sorted(roles))}")
        text = set_fm_value(text, "owner_role", owner)
    if (next_action or "").strip():
        text = set_fm_value(text, "next_action", yaml_scalar(next_action.strip()))
    if evidence:
        old = fm.get("evidence") or []
        old = old if isinstance(old, list) else [old]
        text = set_fm_value(text, "evidence", yaml_list([str(e) for e in old if str(e).strip()] + evidence))
    text = set_fm_value(text, "updated", today().isoformat())
    write_text(item.record, text)
    sync_indexes.write_outputs(root)
    return f"{item.id}: updated, status stays {current}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("item")
    ap.add_argument("status", nargs="?", help="omit to change only --next/--owner/--evidence")
    ap.add_argument("--next", dest="next_action")
    ap.add_argument("--owner")
    ap.add_argument("--by", dest="by_role", help="role performing a status change (required; recorded as built_by or reviewed_by)")
    ap.add_argument("--evidence", action="append", default=[])
    ap.add_argument("--agent", help="the agent making this move, as <vendor>/<model>: recorded as built_agent or reviewed_agent")
    ap.add_argument("--tier", type=int, help="review tier of the change (0, 1 or 2); required for done")
    args = ap.parse_args(argv)
    try:
        print(transition(repo_root(), args.item, args.status, args.next_action, args.owner, args.evidence, args.by_role,
                         args.agent, args.tier))
    except (ValueError, LookupError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
