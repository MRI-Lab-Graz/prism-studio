"""Fail when a released term is changed in a way that can change an existing validation result.

Usage: check_terms_frozen.py <base_ref> <head_ref>
A term that exists in the base is frozen in three ways:
- its file is never deleted (a wrong term is deprecated with ReplacedBy and replaced by a new one);
- its TermID never changes;
- the fields a column inherits from it never change: Units, DataType, MinValue, MaxValue, WarnMinValue,
  WarnMaxValue, Levels (the one list is check_terms.INHERITED_FIELDS; PRISM Studio's validator reads it too).
Everything else (Label, Description, Aliases, links, Status -> deprecated) may change, and new terms are free.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def _sibling(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_terms = _sibling("check_terms")
INHERITED = check_terms.INHERITED_FIELDS


def _term(text: str | None) -> dict | None:
    try:
        data = json.loads(text) if text else None
    except ValueError:
        return None
    return data if isinstance(data, dict) and "TermID" in data else None


def check(changes, read_base, read_head) -> list[str]:
    errors: list[str] = []
    for status, path in changes:
        if not (path.startswith("terms/") and path.endswith(".json") and status in ("M", "D")):
            continue
        old = _term(read_base(path))
        if old is None:  # not a term in the base: nothing depends on it yet
            continue
        if status == "D":
            errors.append(f"{path}: {old['TermID']} is released and must not be removed; deprecate it with ReplacedBy")
            continue
        new = _term(read_head(path))
        if new is None:
            errors.append(f"{path}: {old['TermID']} is released; the file is no longer a term (TermID missing or invalid JSON)")
            continue
        if new["TermID"] != old["TermID"]:
            errors.append(f"{path}: TermID changed from {old['TermID']} to {new['TermID']}; a released ID never changes")
        errors += [
            f"{path}: {field} of {old['TermID']} is released and must not change (deprecate the term and add a new one)"
            for field in INHERITED
            if old.get(field) != new.get(field)
        ]
    return errors


def _git_show(ref: str, path: str) -> str | None:
    result = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def main(argv: list[str]) -> int:
    base, head = argv[1], argv[2]
    # --no-renames: a move shows up as D + A, so a removal cannot hide as a rename.
    diff = subprocess.run(
        ["git", "diff", "--no-renames", "--name-status", f"{base}...{head}"],
        capture_output=True, text=True, check=True,
    ).stdout
    changes = [tuple(line.split("\t", 1)) for line in diff.splitlines() if "\t" in line]
    fork = subprocess.run(["git", "merge-base", base, head], capture_output=True, text=True, check=True).stdout.strip()
    errors = check(changes, lambda p: _git_show(fork, p), lambda p: _git_show(head, p))
    for message in errors:
        print(f"ERROR: {message}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
