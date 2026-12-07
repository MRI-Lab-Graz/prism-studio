"""Select subjects by any participants.tsv column (``--where column=value[,value]``)."""

from __future__ import annotations

import csv
from pathlib import Path

from src.recipes_path_utils import _normalize_participant_id_for_join


def _parse_term(term: str) -> tuple[str, set[str]]:
    column, sep, raw = str(term).partition("=")
    values = {v.strip() for v in raw.replace(";", ",").split(",") if v.strip()}
    if not sep or not column.strip() or not values:
        raise ValueError(f"--where expects column=value[,value], got: {term!r}")
    return column.strip(), values


def select_subjects(prism_root: str | Path, where: list[str] | None) -> set[str] | None:
    """Return the ``sub-<id>`` set matching every term, or None when there are no terms.

    Values of one term are alternatives (OR), terms are combined with AND.
    Values are compared as exact strings.
    """
    if not where:
        return None
    terms = [_parse_term(t) for t in where]

    tsv = Path(prism_root) / "participants.tsv"
    if not tsv.is_file():
        raise ValueError(f"--where needs participants.tsv, not found under: {prism_root}")
    with tsv.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        columns = reader.fieldnames or []
        rows = list(reader)

    for column, _values in terms:
        if column not in columns:
            raise ValueError(
                f"participants.tsv has no column {column!r} "
                f"(columns: {', '.join(c for c in columns if c != 'participant_id')})"
            )

    selected: set[str] = set()
    for row in rows:
        sub = _normalize_participant_id_for_join(row.get("participant_id"))
        if sub and all((row.get(c) or "").strip() in values for c, values in terms):
            selected.add(sub)
    return selected
