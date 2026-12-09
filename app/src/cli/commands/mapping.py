"""Mapping prism_tools command handlers (thin adapters over src.mapping_dir)."""

from __future__ import annotations

import sys

from src.mapping_dir import MappingMigrationError, migrate


def cmd_mapping_migrate(args) -> None:
    try:
        lines = migrate(args.project)
    except MappingMigrationError as exc:
        print(f"Error: {exc}")
        sys.exit(2)
    print("\n".join(lines) if lines else "Nothing to move: no mapping files directly in code/.")
