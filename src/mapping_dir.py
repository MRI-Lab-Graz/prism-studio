"""``code/mapping/``: the one folder for session map, run map and participant code maps.

Older projects keep these files directly in ``code/``. They are never read there; ``migrate``
moves them (``prism_tools.py mapping migrate``), and every reader says so until it was run.
"""

from __future__ import annotations

from pathlib import Path

from src.label_map import project_root

MAPPING_DIR = Path("code") / "mapping"
LEGACY_SESSION_MAP = Path("code") / "session_map.json"
SESSION_MAP_NAME = "sessions.json"
_NOT_A_TABLE = (".py", ".r", ".m", ".sh", ".ipynb", ".md", ".json")  # a script or note about maps is not one


class MappingMigrationError(ValueError):
    pass


def legacy_files(project_path: str | Path) -> list[str]:
    """Mapping files still directly in ``code/`` (posix paths relative to the project, sorted)."""
    root = project_root(project_path)
    folder = root / "code"
    found = [p for p in folder.iterdir() if p.is_file() and "code_map" in p.name.lower() and p.suffix.lower() not in _NOT_A_TABLE] if folder.is_dir() else []
    if (root / LEGACY_SESSION_MAP).is_file():
        found.append(root / LEGACY_SESSION_MAP)
    return sorted(p.relative_to(root).as_posix() for p in found)


def legacy_message(project_path: str | Path) -> str | None:
    old = legacy_files(project_path)
    if not old:
        return None
    return (
        f"Mapping files are now kept in {MAPPING_DIR.as_posix()}/, but this project still has "
        f"{', '.join(old)} in code/. Move them with: prism_tools.py mapping migrate --project {project_root(project_path)}"
    )


def _target(rel: str) -> str:
    name = Path(rel).name
    return (MAPPING_DIR / (SESSION_MAP_NAME if rel == LEGACY_SESSION_MAP.as_posix() else name)).as_posix()


def migrate(project_path: str | Path) -> list[str]:
    """Move the old files into ``code/mapping/``; returns "moved X -> Y" lines ([] when nothing is left).
    Nothing is moved when any target already exists."""
    root = project_root(project_path)
    moves = [(rel, _target(rel)) for rel in legacy_files(root)]
    taken = [dst for _, dst in moves if (root / dst).exists()]
    if taken:
        raise MappingMigrationError(
            f"Not moved: {', '.join(taken)} already exist. Compare the two files, remove the one you do not need, then run again."
        )
    for src, dst in moves:
        (root / dst).parent.mkdir(parents=True, exist_ok=True)
        (root / src).rename(root / dst)
    return [f"moved {src} -> {dst}" for src, dst in moves]
