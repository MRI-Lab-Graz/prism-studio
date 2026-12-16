"""Dropouts and missing data declared in the project's Missing Files table, so they are not reported as missing.

A row's ``Session`` is the first session the participant is missing; labels are exact strings.
Spec: docs/superpowers/specs/2026-12-16-declared-dropouts-design.md
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# Missing Files reasons (the project page's table) that take a participant out of the sample.
EXCLUDING_REASONS = {"participant_withdrew", "excluded_criteria", "excluded_quality"}
_ROW_FIELDS = (
    "Participant",
    "Session",
    "Modality",
    "Category",
    "Reason",
)  # subject | session | modality | reason | detail


def parse_missing_files(text) -> list[dict]:
    """The rows of MissingData.MissingFiles ("subject | session | modality | reason | detail" per line); empty parts are left out."""
    rows = []
    for line in str(text or "").splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("|", len(_ROW_FIELDS) - 1)]
        parts += [""] * (len(_ROW_FIELDS) - len(parts))
        rows.append(
            {
                key: value
                for key, value in zip(_ROW_FIELDS, parts)
                if value or key == "Participant"
            }
        )
    return rows


_NUMBERED = re.compile(r"ses-(\d+)")


class Dropouts:
    def __init__(self, rows, declared, data_sessions) -> None:
        """`rows`: Missing Files entries; `declared`: Sessions[].id in order; `data_sessions`: ses-* in the data."""
        self.rows = [r for r in rows if isinstance(r, dict) and r.get("Participant")]
        self.declared = list(declared)
        self.data_sessions = set(data_sessions)

    def _of(self, subject):
        return [r for r in self.rows if r["Participant"] == subject]

    def order(self, start) -> list[str] | None:
        """All sessions in study order, or None: names are never guessed."""
        labels = self.data_sessions | {start}
        if labels <= set(self.declared):
            return self.declared
        if all(_NUMBERED.fullmatch(s) for s in labels):
            return sorted(labels, key=lambda s: (int(s[4:]), s))
        return (
            self.declared if start in self.declared else None
        )  # an undeclared session is in no order

    def session_covered(self, subject: str, session: str) -> bool:
        """Is no data expected from this participant in this session?"""
        for row in self._of(subject):
            if row.get("Modality"):
                continue  # about one file, not the session
            start, leaves = row.get("Session"), row.get("Category") in EXCLUDING_REASONS
            if start == session or (leaves and not start):
                return True
            order = self.order(start) if leaves else None
            if (
                order
                and session in order
                and order.index(session) >= order.index(start)
            ):
                return True
        return False

    def modality_missing(self, subject: str, modality: str) -> bool:
        """For data without sessions: is this modality declared missing for the participant?"""
        return any(
            row.get("Modality") == modality
            or (
                not row.get("Modality")
                and not row.get("Session")
                and row.get("Category") in EXCLUDING_REASONS
            )
            for row in self._of(subject)
        )

    def issues(
        self, sessions_by_subject: dict[str, set[str]], project_json: str
    ) -> list[tuple[str, str, str]]:
        found, unordered = [], set()
        for row in self.rows:
            start = row.get("Session")
            if (
                not start
                or row.get("Modality")
                or row.get("Category") not in EXCLUDING_REASONS
            ):
                continue
            order = self.order(start)
            if order is None:
                unordered.add(start)
            # excluded data stays in the rawdata by design; a withdrawn participant has none to give
            if row["Category"] != "participant_withdrew":
                continue
            later = order[order.index(start) :] if order else [start]
            data = [
                s for s in later if s in sessions_by_subject.get(row["Participant"], ())
            ]
            if data:
                found.append(
                    (
                        "WARNING",
                        f"PRISM604 {row['Participant']} is declared withdrawn from {start} but has data in {', '.join(data)}",
                        project_json,
                    )
                )
        for start in sorted(unordered):
            message = (
                f"PRISM605 The order of the sessions is unknown, so a dropout from {start} only covers {start}; "
                "declare the sessions in order in project.json (Sessions)"
            )
            found.append(("WARNING", message, project_json))
        return found


def load_dropouts(project_root, data_sessions) -> Dropouts:
    """The dropouts of a project.json; none when it is absent or unreadable (reported elsewhere)."""
    try:
        data = json.loads(
            (Path(project_root) / "project.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        data = None
    data = data if isinstance(data, dict) else {}
    missing = data.get("MissingData")
    sessions = data.get("Sessions")
    return Dropouts(
        parse_missing_files(
            missing.get("MissingFiles") if isinstance(missing, dict) else ""
        ),
        (
            [s["id"] for s in sessions if isinstance(s, dict) and s.get("id")]
            if isinstance(sessions, list)
            else []
        ),
        data_sessions,
    )
