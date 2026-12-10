"""Select subjects by any participants.tsv column.

``--where column=value[,value]``, or for a number column ``column<value`` (also ``<=``, ``>``, ``>=``).
"""

from __future__ import annotations

import csv
import json
import math
import operator
import re
from pathlib import Path

from src.recipes_path_utils import _normalize_participant_id_for_join


_COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_TERM = re.compile(r"(.*?)(<=|>=|<|>|=)(.*)", re.DOTALL)
_MISSING = {"", "n/a"}


def _number(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _parse_term(term: str) -> tuple[str, str, set[str]]:
    match = _TERM.fullmatch(str(term))
    column, op, raw = match.groups() if match else ("", "", "")
    values = {v.strip() for v in raw.replace(";", ",").split(",") if v.strip()}
    if not column.strip() or not values:
        raise ValueError(f"--where expects column=value[,value] or column<number (<=, >, >=), got: {term!r}")
    if op in _COMPARE and (len(values) != 1 or _number(next(iter(values))) is None):
        raise ValueError(f"--where {term!r}: {op} needs one number")
    return column.strip(), op, values


def _read_participants(tsv: Path) -> tuple[list[str], list[dict[str, str]]]:
    with tsv.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        return reader.fieldnames or [], list(reader)


def _levels(prism_root: str | Path) -> dict[str, dict[str, str]]:
    """``{column: {code: label}}`` of the columns participants.json codes as groups."""
    try:
        sidecar = json.loads((Path(prism_root) / "participants.json").read_text(encoding="utf-8-sig"))
        items = sidecar.items()
    except (OSError, ValueError, AttributeError, RecursionError):  # no or unreadable sidecar: nothing is coded
        return {}
    coded = {}
    for column, definition in items:
        levels = definition.get("Levels") if isinstance(definition, dict) else None
        if isinstance(levels, dict) and set(levels) - _MISSING:
            labels = {code: (label.get("en") if isinstance(label, dict) else label) for code, label in levels.items()}
            coded[column] = {code: label for code, label in labels.items() if isinstance(label, str)}
    return coded


def _column_values(rows: list[dict[str, str]], column: str) -> set[str]:
    return {(r.get(column) or "").strip() for r in rows} - {""}


def _is_number_column(values: set[str]) -> bool:
    measured = values - _MISSING
    return bool(measured) and all(_number(v) is not None for v in measured)


def where_options(prism_root: str | Path) -> dict[str, dict]:
    """What ``--where`` can select: every participants.tsv column (except the ID).

    ``kind`` "number" (``min``, ``max``: comparisons apply) or "values" (pick from ``values``; ``labels`` are the
    Levels of participants.json). The Studio pull-downs and ``recipes where-options`` both show this.
    No participants.tsv: nothing to select.
    """
    tsv = Path(prism_root) / "participants.tsv"
    if not tsv.is_file():
        return {}
    columns, rows = _read_participants(tsv)
    levels = _levels(prism_root)
    options = {}
    for column in columns:
        if column == "participant_id":
            continue
        values = _column_values(rows, column)
        ordered = sorted(values, key=lambda v: (_number(v) is None, _number(v) or 0, v))
        if column not in levels and _is_number_column(values):
            numbers = [_number(v) for v in values - _MISSING]
            low, high = (int(n) if n.is_integer() else n for n in (min(numbers), max(numbers)))
            options[column] = {"kind": "number", "values": ordered, "min": low, "max": high}
        else:
            options[column] = {"kind": "values", "values": ordered, "labels": levels.get(column, {})}
    return options


def _holds(cell: str, op: str, values: set[str]) -> bool:
    if op == "=":
        return cell in values
    number = _number(cell)  # a missing value never matches a comparison
    return number is not None and _COMPARE[op](number, _number(next(iter(values))))


def select_subjects(prism_root: str | Path, where: list[str] | None) -> set[str] | None:
    """Return the ``sub-<id>`` set matching every term, or None when there are no terms.

    Values of one ``=`` term are alternatives (OR), terms are combined with AND.
    ``=`` compares exact strings; ``<``, ``<=``, ``>``, ``>=`` compare numbers, only in a number column.
    """
    if not where:
        return None
    terms = [_parse_term(t) for t in where]

    tsv = Path(prism_root) / "participants.tsv"
    if not tsv.is_file():
        raise ValueError(f"--where needs participants.tsv, not found under: {prism_root}")
    columns, rows = _read_participants(tsv)
    levels = _levels(prism_root)

    for column, op, _values in terms:
        if column not in columns:
            raise ValueError(
                f"participants.tsv has no column {column!r} "
                f"(columns: {', '.join(c for c in columns if c != 'participant_id')})"
            )
        if op in _COMPARE and (column in levels or not _is_number_column(_column_values(rows, column))):
            raise ValueError(
                f"--where: {column!r} is not a number column (coded groups or text), so {op} does not apply; "
                f"name the values: {column}=value[,value]"
            )

    selected: set[str] = set()
    for row in rows:
        sub = _normalize_participant_id_for_join(row.get("participant_id"))
        if sub and all(_holds((row.get(c) or "").strip(), op, values) for c, op, values in terms):
            selected.add(sub)
    return selected
