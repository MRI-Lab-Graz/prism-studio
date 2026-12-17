"""Pick one of the recent projects by the name the user typed (`prism-studio -rp NAME`)."""

from __future__ import annotations

import json
from pathlib import Path

RECENT_MAX = 20  # the stored history; the project page shows the first 5 and lists the rest


def recent_projects_file() -> Path:
    import src.config  # the settings folder tests redirect

    cfg_dir = src.config._get_user_app_settings_dir()
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / "prism_recent_projects.json"


def recent_project_paths() -> list[str]:
    """The folders of the stored recent projects; [] if there is no readable list."""
    try:
        data = json.loads(recent_projects_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [str(p["path"]) for p in data if isinstance(p, dict) and p.get("path")]


# Folders under which an absent drive leaves no trace (its mount point is missing too).
_MOUNT_CONTAINERS = ("/Volumes", "/mnt", "/media", "/run/media")


def _is_gone(path: str) -> bool:
    """True only when the folder is surely deleted: the nearest folder above it that exists holds other things.

    An unmounted USB stick or network drive stays: it has no folder above it at all (a Windows drive letter),
    sits in an empty mount point, or its mount point is missing from a mount container such as /Volumes.
    """
    try:
        folder = Path(path).expanduser()
        if folder.exists():
            return False
        above = next((p for p in folder.parents if p.is_dir()), None)
        return above is not None and str(above) not in _MOUNT_CONTAINERS and any(above.iterdir())
    except (OSError, RuntimeError):
        return False


def forget_missing_recent() -> list[str]:
    """Drop the recent projects whose folder was deleted from the stored list; returns the dropped paths.

    A project on a drive that is not mounted or reachable stays. Never raises.
    """
    # ponytail: no lock shared with the Studio writer; a project recorded in the same instant could be lost
    file = recent_projects_file()
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return []
        kept = [p for p in data if not (isinstance(p, dict) and p.get("path") and _is_gone(str(p["path"])))]
        if len(kept) != len(data):
            file.write_text(json.dumps(kept, indent=2), encoding="utf-8")
        return [str(p["path"]) for p in data if p not in kept]
    except (OSError, ValueError):
        return []


def record_recent(stored: list[dict], entry: dict) -> list[dict]:
    """`entry` moved to the front of `stored` (same path = same project), the list cut to RECENT_MAX."""
    return [entry, *(p for p in stored if p.get("path") != entry.get("path"))][:RECENT_MAX]


def find_recent_project(projects: list[dict], query: str) -> dict | None:
    """The project named `query` (case-insensitive); else the most recent one whose name contains it.

    `projects` is the recent list, most recent first. A blank query or no match gives None.
    """
    needle = (query or "").strip().casefold()
    if not needle:
        return None
    names = [(str(p.get("name") or "").casefold(), p) for p in projects]
    return next((p for name, p in names if name == needle), None) or next(
        (p for name, p in names if needle in name), None
    )


def last_recent_name(projects: list[dict]) -> str | None:
    """Name of the project worked on last (`prism-studio -lp`): the list is most recent first."""
    return str(projects[0].get("name") or "") or None if projects else None


def recent_project_notice(projects: list[dict], query: str) -> str:
    """The line the launcher prints: which project opens, or why none does and what the list holds."""
    project = find_recent_project(projects, query)
    if project:
        return f"Opening recent project '{project['name']}' ({project['path']})"
    names = ", ".join(str(p.get("name")) for p in projects) or None
    seen = f"recent: {names}" if names else "the recent list is empty"
    return f"No recent project matches '{query}' ({seen}); starting as usual"


def recent_project_listing(projects: list[dict]) -> str:
    """What `prism-studio -rp` (no name) prints: the recent projects, numbered, and how to open one."""
    if not projects:
        return "The recent list is empty: open a project in Studio once and it appears here."
    lines = [f"  {i}. {p.get('name')}  {p.get('path')}" for i, p in enumerate(projects, 1)]
    return "\n".join(["Recent projects (most recent first):", *lines, "Open one with: prism-studio.py -rp NAME"])
