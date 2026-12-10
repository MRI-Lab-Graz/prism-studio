"""Run-map prism_tools command handlers (thin adapters over src.run_map)."""

from __future__ import annotations

import json
import sys

from src.run_map import RunMapError, load_run_map, remove_run_entries, set_run_entries


def _fail(exc: Exception) -> None:
    print(f"Error: {exc}")
    sys.exit(2)


def cmd_run_map_show(args) -> None:
    try:
        data = load_run_map(args.project)
    except RunMapError as exc:
        _fail(exc)
    if getattr(args, "json", False):
        print(json.dumps({"map": data}, indent=2, ensure_ascii=False))
        return
    for section, entries in data.items():
        print(f"{'all sessions' if section == '*' else section}:")
        for label, target in entries.items():
            print(f"  {label!r} -> {target}")
    if not any(data.values()):
        print("  (no entries; add them with `run-map set`)")


def cmd_run_map_set(args) -> None:
    try:
        set_run_entries(args.project, {args.label: args.target}, session=args.session)
    except RunMapError as exc:
        _fail(exc)
    print(f"Mapped {args.label!r} -> {args.target}" + (f" in session {args.session}" if args.session else ""))


def cmd_run_map_unset(args) -> None:
    try:
        remove_run_entries(args.project, [args.label], session=args.session)
    except RunMapError as exc:
        _fail(exc)
    print(f"Removed {args.label!r} from the run map")
