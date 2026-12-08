"""The marker that says "this is a PRISM project": ``"PRISM": {"Version": ...}`` in project.json.

Worldline reads it. It names the PRISM that added it and is never updated or rewritten.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from pathlib import Path

from src import __version__
from src.project_root import resolve_project_root_path
from src.recent_projects import forget_missing_recent, recent_project_paths

logger = logging.getLogger(__name__)


def new_marker() -> dict[str, str]:
    return {"Version": __version__}


def mark_project(path: str | Path) -> tuple[str, str]:
    """Add the marker to an older PRISM project (folder or project.json).

    Returns ``(status, reason)``; status is "marked", "present", "not_prism" or "failed". Never raises.
    """
    try:
        status, reason = _mark(path)
    except (OSError, ValueError, RecursionError) as exc:  # the files are shared data: anything can be in them
        status, reason = "failed", str(exc)
    if status == "failed":
        logger.warning("PRISM marker not written to %s: %s", path, reason)
    return status, reason


def mark_recent_projects() -> list[tuple[str, str, str]]:
    """``(path, status, reason)`` for each recent project: `project mark --recent`, and Studio at start-up.

    A project whose folder is gone is forgotten from the recent list; one that cannot be checked
    (no access) is logged and left out. Never raises.
    """
    for gone in forget_missing_recent():
        logger.info("Recent project forgotten, folder not found: %s", gone)
    results = []
    for path in recent_project_paths():
        try:
            if not Path(path).expanduser().exists():
                raise OSError("folder not found")
        except (OSError, RuntimeError) as exc:  # RuntimeError: "~nobody"
            logger.warning("PRISM marker not written to %s: %s", path, exc)
            continue
        results.append((path, *mark_project(path)))
    return results


def _mark(path: str | Path) -> tuple[str, str]:
    root = resolve_project_root_path(str(path))
    if root is None:
        return "failed", "folder not found"
    project_json = root / "project.json"
    if not project_json.is_file():
        return "not_prism", "no project.json"
    raw = project_json.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict):
        return "not_prism", "project.json is not a JSON object"
    if "PRISM" in data:
        return "present", ""
    if "TaskDefinitions" not in data:
        return "not_prism", "project.json has no TaskDefinitions"
    description = root / "dataset_description.json"
    if not description.is_file():
        return "not_prism", "no dataset_description.json"
    described = json.loads(description.read_text(encoding="utf-8-sig"))
    if not (isinstance(described, dict) and described.get("BIDSVersion")):
        return "not_prism", "dataset_description.json has no BIDSVersion"
    # os.replace would overwrite a read-only file (Worldline may set that) and turn a link into a file.
    if project_json.is_symlink() or not os.access(project_json, os.W_OK):
        return "failed", "project.json is read-only or a link"
    data["PRISM"] = new_marker()
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if raw.endswith(b"\n"):
        text += "\n"
    if b"\r\n" in raw:
        text = text.replace("\n", "\r\n")
    _replace(project_json, text.encode("utf-8"), expected=raw)
    return "marked", ""


def _replace(target: Path, content: bytes, *, expected: bytes) -> None:
    """Write beside the target and swap: a failed write leaves the original."""
    # .json: a file left behind by a quit mid-write falls under the plain-git rule of the DataLad policy.
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=".project-", suffix=".json")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(content)
        shutil.copymode(target, temp)
        if target.read_bytes() != expected:  # someone saved meanwhile: theirs stays, the next opening marks it
            raise OSError("project.json changed while it was being marked")
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
