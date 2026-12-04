#!/usr/bin/env python3
"""Archive finished work items: the done and canceled ones.

Usage:
  python3 tools/archive_item.py <item-id>          archive one item (must be `done` or `canceled`)
  python3 tools/archive_item.py --sweep [--dry-run]
        archive every `done` or `canceled` item last updated more than DONE_ARCHIVE_DAYS ago

A sweep never rewrites an item. Idle items are not a status: check.py notes every active item that has not been
updated for STALE_DAYS.

Archived items move to work/archive/<year>/ (moved, never deleted; git keeps history).
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_indexes  # noqa: E402
from _lib import (  # noqa: E402
    DONE_ARCHIVE_DAYS, FrontMatterError, file_lock, find_item, iter_items, legacy_handoff, legacy_handoff_fix,
    parse_date, parse_front_matter, read_text, repo_root, today,
)

ARCHIVABLE = {"done", "canceled"}


def _fm(item):
    try:
        fm, _ = parse_front_matter(read_text(item.record)) if item.record.exists() else (None, "")
    except FrontMatterError:
        return {}
    return fm or {}


def archive(root: Path, item) -> str:
    year = (parse_date(_fm(item).get("created")) or today()).year
    dest_dir = root / "work" / "archive" / str(year)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / item.path.name
    if dest.exists():
        raise FileExistsError(f"{dest.relative_to(root)} already exists")
    shutil.move(str(item.path), str(dest))
    return f"archived {item.id} -> {dest.relative_to(root).as_posix()}"


def _refuse_legacy(items) -> None:
    """An item folder from the earlier lifecycle has its record in handoff.md: say how to move it, never skip it."""
    problems = [legacy_handoff_fix(i) for i in items if legacy_handoff(i) and not _fm(i)]
    if problems:
        raise ValueError("\n".join(problems))


def sweep(root: Path, dry: bool) -> list[str]:
    log: list[str] = []
    items = list(iter_items(root))
    _refuse_legacy(items)
    for item in items:
        fm = _fm(item)
        status, updated = str(fm.get("status", "")), parse_date(fm.get("updated"))
        if updated is None:
            continue
        if status in ARCHIVABLE and (today() - updated).days > DONE_ARCHIVE_DAYS:
            log.append(f"would archive {item.id}" if dry else archive(root, item))
    return log


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("item", nargs="?")
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    root = repo_root()
    try:
        with file_lock(root, "items"):
            if args.sweep:
                log = sweep(root, args.dry_run)
            elif args.item:
                item = find_item(root, args.item)
                _refuse_legacy([item])
                status = _fm(item).get("status")
                if status not in ARCHIVABLE:
                    print(f"error: {item.id} is '{status}', only done or canceled items can be archived", file=sys.stderr)
                    return 2
                log = [f"would archive {item.id}"] if args.dry_run else [archive(root, item)]
            else:
                ap.error("give an item id or --sweep")
            if not args.dry_run:
                sync_indexes.write_outputs(root)
    except (LookupError, FileExistsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(log) if log else "nothing to do")
    return 0


if __name__ == "__main__":
    sys.exit(main())
