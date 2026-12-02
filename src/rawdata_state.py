"""Closing the rawdata of a project: the gate, the marker in project.json, reopen, the writer guard.

One implementation for the CLI (`prism_tools rawdata ...`) and Studio. Worldline reads `RawData.Status`.
Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

CATEGORIES = ("dropout", "withdrew", "excluded-criteria", "excluded-quality", "other")


class RawDataClosedError(ValueError):
    """A command tried to change rawdata of a closed project."""


class RawDataGateError(ValueError):
    """Closing is refused; `problems` says why. `needs_confirmation`: only warnings are left."""

    def __init__(self, problems: list[str], needs_confirmation: bool = False) -> None:
        self.problems = problems
        self.needs_confirmation = needs_confirmation
        super().__init__("Cannot close the rawdata: " + "; ".join(problems))


@dataclass
class CloseResult:
    already_closed: bool = False
    warnings: list[str] = field(default_factory=list)
    marker: dict = field(default_factory=dict)

    @property
    def message(self) -> str:
        """What the CLI prints and Studio shows after a close."""
        if self.already_closed:
            return "The rawdata is already closed."
        return f"Rawdata closed (version {self.marker['Version']}). Methods summary: code/methods.md"


def _root(project_path) -> Path:
    path = Path(project_path).expanduser()
    return path.parent if path.is_file() else path


def _read(root: Path) -> dict | None:
    pj = root / "project.json"
    if not pj.is_file():
        return None
    data = json.loads(pj.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _write(root: Path, data: dict) -> None:
    (root / "project.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _marker(data: dict | None) -> dict:
    marker = (data or {}).get("RawData")
    return marker if isinstance(marker, dict) else {}


def rawdata_status(project_path) -> str:
    return "closed" if rawdata_state(project_path)["closed"] else "open"


def describe_exclusion(entry) -> str:
    """One line for an exclusion, for methods.md and `rawdata status`; tolerates a hand-edited entry."""
    entry = entry if isinstance(entry, dict) else {}
    session = f" (session {entry['Session']})" if entry.get("Session") else ""
    return f"{entry.get('Participant', '?')}{session}: {entry.get('Category', '?')}, {entry.get('Reason', '?')}"


def rawdata_state(project_path) -> dict:
    """What `prism_tools rawdata status` prints and Studio shows; an unreadable project.json counts as open."""
    try:
        marker = _marker(_read(_root(project_path)))
    except (OSError, ValueError):
        marker = {}
    return {
        "closed": marker.get("Status") == "closed",
        "version": int(marker.get("Version") or 1),
        "exclusions": marker.get("Exclusions", []),
        "deviations": marker.get("Deviations", ""),
        "closed_at": marker.get("ClosedAt", ""),
        "categories": list(CATEGORIES),
    }


def _enclosing_project(path) -> Path | None:
    """The nearest folder at or above `path` that holds a project.json (a file path starts at its folder)."""
    start = Path(path).expanduser().resolve()
    for folder in (start, *start.parents):
        if (folder / "project.json").is_file():
            return folder
    return None


def require_rawdata_open(path) -> None:
    """Call before every command that writes rawdata; `path` is the project or anything inside it.

    A path that is not in a project is never gated.
    """
    project = _enclosing_project(path)
    if project is not None and rawdata_status(project) == "closed":
        raise RawDataClosedError(
            "The rawdata of this project is closed. Reopen it with "
            "`prism_tools rawdata reopen --project <path> --reason <text>` to change it."
        )


def _participants(root: Path) -> set[str]:
    return {p.name for p in root.glob("sub-*") if p.is_dir()}


_ENTRY_KEYS = {"Participant", "Category", "Reason", "Session"}  # what the project schema allows


def _entry_problems(index: int, entry) -> list[str]:
    n = index + 1
    if not isinstance(entry, dict):
        return [f"exclusion {n} is not an entry"]
    problems = []
    unknown = sorted(set(entry) - _ENTRY_KEYS)
    if unknown:
        problems.append(f"exclusion {n} has unknown fields: {', '.join(unknown)}")
    for key in _ENTRY_KEYS & set(entry):
        if not isinstance(entry[key], str):
            problems.append(f"exclusion {n}: {key} must be text")
    if not isinstance(entry.get("Participant"), str) or not entry["Participant"].strip():
        problems.append(f"exclusion {n} has no participant")
    if entry.get("Category") not in CATEGORIES:
        problems.append(f"exclusion {n}: category must be one of {', '.join(CATEGORIES)}")
    if not isinstance(entry.get("Reason"), str) or not entry["Reason"].strip():
        problems.append(f"exclusion {n} has no reason")
    return problems


def _default_validate(root: Path) -> list[tuple[str, str]]:
    """(level, message) of every validator issue; the validator's issues carry a path as a third part."""
    from src.runner import validate_dataset

    issues, _stats = validate_dataset(str(root), project_path=str(root))
    return [(str(issue[0]), str(issue[1])) for issue in issues]


def close_rawdata(
    project_path,
    *,
    exclusions: list[dict] | None = None,
    no_exclusions: bool = False,
    deviations: str | None = None,
    no_deviations: bool = False,
    confirm_warnings: bool = False,
    validate=None,
    write_methods: bool = True,
) -> CloseResult:
    """Run the gate and write the marker. Raises RawDataGateError listing every problem."""
    root = _root(project_path)
    try:
        data = _read(root)
    except ValueError as exc:
        raise RawDataGateError([f"project.json could not be read: {exc}"]) from exc
    if data is None:
        raise RawDataGateError(["there is no project.json"])
    if _marker(data).get("Status") == "closed":
        return CloseResult(already_closed=True, marker=_marker(data))

    from src.project_ready import missing_required_fields

    problems: list[str] = []
    if exclusions is None and not no_exclusions:
        problems.append("declare the exclusions and dropouts (add them, or state that there are none)")
    entries = list(exclusions or [])
    for i, entry in enumerate(entries):
        problems += _entry_problems(i, entry)
    if not (deviations or "").strip() and not no_deviations:
        problems.append("declare the deviations (describe them, or state that there are none)")
    missing = missing_required_fields(root)
    if missing:
        problems.append("required project fields are missing: " + ", ".join(missing))
    present = _participants(root)
    if not present:
        problems.append("the project has no participant with data")

    issues = (validate or _default_validate)(root)
    errors = [m for level, m in issues if level.upper().endswith("ERROR")]
    warnings = [m for level, m in issues if level.upper().endswith("WARNING")]
    problems += [f"validator error: {m}" for m in errors]
    if problems:
        raise RawDataGateError(problems)
    if warnings and not confirm_warnings:
        raise RawDataGateError([f"validator warning: {m}" for m in warnings], needs_confirmation=True)

    result = CloseResult(
        warnings=[
            f"{e['Participant']} is not in the dataset"
            for e in entries
            if e["Participant"] not in present
        ]
    )
    from src import __version__

    old = _marker(data)
    marker = {
        "Status": "closed",
        "Version": int(old.get("Version", 1)),
        "ClosedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "PrismVersion": __version__,
        "Exclusions": entries,
        "Deviations": (deviations or "").strip(),
        "ReopenLog": list(old.get("ReopenLog", [])),
    }
    original = (root / "project.json").read_text(encoding="utf-8")
    data["RawData"] = marker
    _write(root, data)
    result.marker = marker
    if write_methods:
        try:
            write_methods_summary(root)
        except Exception as exc:  # closed means closed with its methods summary, or not closed at all
            (root / "project.json").write_text(original, encoding="utf-8")
            raise RawDataGateError([f"could not write the methods summary: {exc}"]) from exc
    return result


def write_methods_summary(project_path) -> Path:
    """Write code/methods.md: the generated methods text plus the declared exclusions. Overwritten on every run."""
    from src import __version__
    from src.methods_project import build_methods

    root = _root(project_path)
    marker = _marker(_read(root))
    lines = [
        f"<!-- Generated by PRISM {__version__}: do not edit; regenerate with `prism_tools rawdata methods`. -->",
        "",
        build_methods(root).md.rstrip(),
        "",
        "## Exclusions and dropouts",
        "",
    ]
    entries = marker.get("Exclusions") or []
    lines += [f"- {describe_exclusion(e)}" for e in entries]
    if not entries:
        lines.append("No participant dropped out or was excluded.")
    else:
        remaining = len(_participants(root) - {e.get("Participant") for e in entries if isinstance(e, dict)})
        lines += ["", f"{remaining} participants remain after the exclusions."]
    deviations = marker.get("Deviations")
    lines += ["", "## Deviations", "", deviations or "No deviations were reported.", ""]
    out = root / "code" / "methods.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def reopen_rawdata(project_path, *, reason: str) -> dict:
    root = _root(project_path)
    data = _read(root)
    old = _marker(data)
    if old.get("Status") != "closed":
        raise ValueError("The rawdata is not closed.")
    if not (reason or "").strip():
        raise ValueError("A reason is required to reopen the rawdata.")
    version = int(old.get("Version", 1))
    marker = {
        **old,
        "Status": "open",
        "Version": version + 1,
        "ReopenLog": [
            *old.get("ReopenLog", []),
            {
                "At": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "Reason": reason.strip(),
                "FromVersion": version,
            },
        ],
    }
    data["RawData"] = marker
    _write(root, data)
    return marker
