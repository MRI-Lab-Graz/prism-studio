"""Run map: ``code/mapping/runs.json``, source run label -> written run label.

``{"*": {"vorher": "pre"}, "ses-3": {"vorher": "baseline"}}``: ``*`` holds the project-wide entries, a
``ses-<written session>`` section adds to them and overrides them for that session. Labels compare by exact
string; nothing is guessed. An empty run label means no run entity is written.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from src.label_map import TARGET, LabelMap
from src.mapping_dir import MAPPING_DIR, legacy_message
from src.participants_sessions import (
    session_label as run_label,  # a cell -> its exact string ('' when missing)
)
from src.session_map import project_timepoints

RUNS_FILE = MAPPING_DIR / "runs.json"
ALL = "*"
_SECTION = re.compile(r"\*|ses-[A-Za-z0-9]+")


class RunMapError(ValueError):
    """Anything wrong with the run map."""


class RunsNotMappedError(RunMapError):
    def __init__(self, labels: Iterable[str]) -> None:
        self.labels = list(labels)
        shown = ", ".join(repr(label) for label in self.labels)
        first = self.labels[0]
        # data text goes into a command people paste only when no shell reads anything into it
        first = f'"{first}"' if re.fullmatch(r"[\w .-]+", first) else "<label>"
        super().__init__(
            f"Run label {shown} is not in {RUNS_FILE.as_posix()}. Every run label must be mapped by you. "
            f'Add it with: prism_tools.py run-map set --project <project> --label {first} --target <label> '
            "(add --session <written session> for one session only), then run again."
        )


_labels = LabelMap(RUNS_FILE, "run label", "run map", RunMapError, run_label, RunsNotMappedError, legacy_message)
map_path = _labels.path


def _section(session: str | None) -> str:
    if session is None:
        return ALL
    if not TARGET.fullmatch(str(session)):
        raise RunMapError(f"The session of a run map section is its written label (letters and digits), got {session!r}")
    return f"ses-{session}"


def load_run_map(project_path: str | Path) -> dict[str, dict[str, str]]:
    if stop := legacy_message(project_path):
        raise RunMapError(stop)
    path = map_path(project_path)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RunMapError(f"{path} could not be read: {exc}") from exc
    if not isinstance(raw, dict):
        raise RunMapError(f"{path} must be a JSON object with the sections '*' and 'ses-<session>'")
    out: dict[str, dict[str, str]] = {}
    for name, entries in raw.items():
        if not _SECTION.fullmatch(str(name)):
            raise RunMapError(f"{path}: section {name!r} must be '*' or 'ses-<session>'")
        out[name] = _labels.clean(entries, f"{path} [{name}]")
    return out


def save_run_map(project_path: str | Path, data: Mapping[str, Mapping[str, str]]) -> None:
    path = map_path(project_path)
    clean = {name: _labels.clean(dict(entries), f"{path} [{name}]") for name, entries in data.items() if entries}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def set_run_entries(project_path, entries: Mapping[str, str], session: str | None = None) -> dict:
    data, name = load_run_map(project_path), _section(session)
    data[name] = {**data.get(name, {}), **_labels.clean(dict(entries), "entries")}
    save_run_map(project_path, data)
    return data


def remove_run_entries(project_path, labels: Iterable[str], session: str | None = None) -> dict:
    data, name = load_run_map(project_path), _section(session)
    current = data.get(name, {})
    wanted = [str(label).strip() for label in labels]
    unknown = [label for label in wanted if label not in current]
    if unknown:
        where = "the project-wide entries" if session is None else f"session {session}"
        shown = ", ".join(repr(label) for label in unknown)
        raise RunMapError(f"Not in the run map ({where}; labels match exactly): {shown}")
    data[name] = {k: v for k, v in current.items() if k not in wanted}
    save_run_map(project_path, data)
    return data


def run_map_for_session(project_path, written_session: str | None) -> dict[str, str]:
    """The entries that apply in one written session: ``*``, overridden by that session's section."""
    data = load_run_map(project_path)
    scoped = {} if written_session is None else data.get(f"ses-{written_session}", {})
    return {**data.get(ALL, {}), **scoped}


def run_target(project_path, label: object, written_session: str | None) -> str | None:
    """The run name a source label becomes, None for an empty label (no run entity).
    Raises ``RunsNotMappedError`` for a label without an entry."""
    key = run_label(label)
    if key == "":
        return None
    mapping = run_map_for_session(project_path, written_session)
    if key in mapping:
        return mapping[key]
    raise RunsNotMappedError([key])


def check_run_collisions(project_path, labels: Iterable[object], written_session: str | None) -> None:
    """Two different source labels of one session that become the same run stop the import."""
    seen: dict[str, str] = {}
    for raw in labels:
        key = run_label(raw)
        target = run_target(project_path, key, written_session)
        if target is None:
            continue
        if seen.setdefault(target, key) != key:
            raise RunMapError(
                f"Run labels {seen[target]!r} and {key!r} both become run-{target}"
                f"{'' if written_session is None else f' in session {written_session}'}. Fix {RUNS_FILE.as_posix()}."
            )


class ImportRuns:
    """One import's run labels: ``resolve`` per row, ``check`` once at the end.

    A folder without project.json has no run map: the label is written as it is (a leading "run-" is not doubled)."""

    def __init__(self, project_path: str | Path | None) -> None:
        self.project = project_path if project_path and project_timepoints(project_path) is not None else None
        self._seen: dict[str | None, set[str]] = {}

    def resolve(self, label: object, written_session: str | None) -> str | None:
        key = run_label(label)
        if self.project is None:  # as a run entity is written: no second "run-"
            name = key[4:] if key[:4].lower() == "run-" else key
            if key and not TARGET.fullmatch(name):
                raise RunMapError(f"Run label {key!r} cannot be written as run-<label>: use letters and digits only.")
            return name or None
        self._seen.setdefault(written_session, set()).add(key)
        return run_target(self.project, key, written_session)

    def check(self) -> None:
        for session, labels in self._seen.items():
            check_run_collisions(self.project, sorted(labels), session)
