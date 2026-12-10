"""Check that `bids::` references in the dataset's tables point to something that is there.

A warning, never an error: a shared copy without sourcedata/ is legitimate. `bids:<name>:` links
point into other datasets and are not checked.
"""

import csv
import os
from pathlib import Path

PREFIX = "bids::"
# Not the dataset itself: raw material, outputs and code.
SKIPPED_DIRS = {"sourcedata", "derivatives", "code"}


def _present(root: str, relative: str) -> bool:
    target = os.path.normpath(os.path.join(root, relative))
    # lexists: an annexed file whose content is not fetched is still part of the dataset
    return target.startswith(os.path.join(root, "")) and os.path.lexists(target)


def check_bids_uris(root_dir: str, scan) -> list[tuple[str, str, str]]:
    """One warning per table that holds `bids::` values with no target.

    ``scan(folder)`` gives {name: DirEntry}; the validator's, so no folder is read twice."""
    root = os.path.abspath(root_dir)
    issues = []
    folders = [root_dir]
    while folders:
        folder = folders.pop()
        try:
            entries = scan(folder)
        except OSError:
            continue
        for name, entry in sorted(entries.items()):
            if name.startswith("."):
                continue
            if entry.is_dir():
                # linked folders are not followed
                if not entry.is_symlink() and not (folder == root_dir and name in SKIPPED_DIRS):
                    folders.append(os.path.join(folder, name))
                continue
            if not name.endswith(".tsv"):
                continue
            path = Path(root, os.path.relpath(folder, root_dir), name)
            try:
                with path.open(encoding="utf-8-sig", newline="") as handle:
                    # a dict, filled while reading: ordered, no repeats, and large tables are not held in memory
                    # QUOTE_NONE: an unmatched quote in a free-text answer must not swallow the cells after it
                    cells = (
                        cell.strip('"')
                        for row in csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
                        for cell in row
                    )
                    missing = list(dict.fromkeys(
                        c for c in cells if c.startswith(PREFIX) and not _present(root, c[len(PREFIX):])
                    ))
            except (OSError, UnicodeError, csv.Error):
                continue  # an unreadable table is reported by the content checks
            if missing:
                more = f" (+{len(missing) - 5} more)" if len(missing) > 5 else ""
                issues.append((
                    "WARNING",
                    f"{name}: referenced file(s) not found in the dataset: {', '.join(missing[:5])}{more}",
                    str(path),
                ))
    return issues
