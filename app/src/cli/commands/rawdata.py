"""Rawdata prism_tools command handlers (thin adapters over src.rawdata_state)."""

from __future__ import annotations

import json
import sys

from src.rawdata_state import (
    close_rawdata,
    describe_exclusion,
    rawdata_state,
    reopen_rawdata,
    write_methods_summary,
)


def cmd_rawdata_close(args) -> None:
    try:
        result = close_rawdata(
            args.project,
            no_missing_data=args.no_missing_data,
            deviations=args.deviations,
            no_deviations=args.no_deviations,
            confirm_warnings=args.yes,
        )
    except ValueError as exc:  # RawDataGateError is a ValueError
        problems = getattr(exc, "problems", None) or [str(exc)]
        print("Error: the rawdata was not closed:")
        for problem in problems:
            print(f"  - {problem}")
        if getattr(exc, "needs_confirmation", False):
            print("Run again with --yes to close despite these warnings.")
        sys.exit(2)
    for warning in result.warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    print(result.message)


def cmd_rawdata_reopen(args) -> None:
    try:
        marker = reopen_rawdata(args.project, reason=args.reason)
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(2)
    print(f"Rawdata reopened (version {marker['Version']}).")


def cmd_rawdata_status(args) -> None:
    state = rawdata_state(args.project)
    if args.json:
        print(json.dumps(state, indent=2, ensure_ascii=False))
        return
    if not state["closed"]:
        print("Rawdata is open.")
        return
    print(f"Rawdata is closed (version {state['version']}, {state['closed_at']}).")
    for entry in state["exclusions"]:
        print(f"  {describe_exclusion(entry)}")
    print(f"Deviations: {state['deviations'] or 'none'}")


def cmd_rawdata_methods(args) -> None:
    try:
        out = write_methods_summary(args.project)
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        sys.exit(2)
    print(f"Wrote {out}")
