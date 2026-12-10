"""Mapping prism_tools command handlers (thin adapters over src.mapping_dir)."""

from __future__ import annotations

import sys

from src.mapping_dir import MappingMigrationError, legacy_files, migrate


def cmd_mapping_migrate(args) -> None:
    if getattr(args, "dry_run", False):
        print("\n".join(legacy_files(args.project)) or "Nothing to move.")
        return
    try:
        lines = migrate(args.project)
    except MappingMigrationError as exc:
        print(f"Error: {exc}")
        sys.exit(2)
    print("\n".join(lines) if lines else "Nothing to move: no mapping files directly in code/.")
