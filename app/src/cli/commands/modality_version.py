"""Per-modality schema version commands for prism_tools."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from src import spec_fetch
from src.modality_versions import (
    ModalityVersionError,
    available_versions,
    check_update,
    current_version,
    editor_versions,
    format_update_report,
    freeze_modality,
    modality_names,
    pending_updates,
    pin_modalities,
    pin_unpinned_in_use,
    project_versions,
    pinned_release,
    read_pins,
    read_terms_pin,
    set_version,
    terms_versions,
    update_modality,
)


def _emit(args, payload: dict, text: str) -> None:
    print(json.dumps(payload, ensure_ascii=False) if getattr(args, "json", False) else text)


def _fail(args, message: str) -> None:
    _emit(args, {"success": False, "error": message}, f"Error: {message}")
    sys.exit(1)


def _require_project(args) -> None:
    try:
        ok = isinstance(json.loads(Path(args.project, "project.json").read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        ok = False
    if not ok:
        _fail(args, f"{args.project} is not a PRISM project (no readable project.json)")


def cmd_modality_version_status(args) -> None:
    _require_project(args)
    pins, _ = read_pins(args.project)
    pending = pending_updates(args.project)
    try:
        rows = project_versions(args.project)
    except (ModalityVersionError, OSError) as exc:
        _fail(args, str(exc))
        return
    lines = [f"{n}: pinned {v}" for n, v in sorted(pins.items())] or ["No modality versions pinned."]
    terms = read_terms_pin(args.project)
    if terms:
        lines.append(f"terms: pinned {terms}")
    lines += [f"{n}: {latest} is available (pinned {pinned})" for n, pinned, latest in pending]
    _emit(
        args,
        {"success": True, "pins": pins, "terms": terms, "rows": rows, "pending": [
            {"modality": n, "pinned": p, "latest": latest} for n, p, latest in pending]},
        "\n".join(lines),
    )


def cmd_modality_version_list(args) -> None:
    try:
        names = [args.name] if args.name else [*modality_names(), "terms"]
        versions = {n: terms_versions() if n == "terms" else available_versions(n) for n in names}
        project = getattr(args, "project", None)
        editor = {n: editor_versions(n, project) for n in names if n != "terms"} if project else {}
        if project and "terms" in names:
            tags = versions["terms"]
            editor["terms"] = {"versions": tags[::-1], "selected": pinned_release(project)[0] or spec_fetch.shipped_tag()}
    except (ModalityVersionError, OSError) as exc:
        _fail(args, str(exc))
        return
    used = {n: f", this project uses {e['selected']}" for n, e in editor.items()}
    _emit(args, {"success": True, "versions": versions, **({"editor": editor} if editor else {})},
          "\n".join(f"{n}: {', '.join(v)} (latest {v[-1] if n == 'terms' else current_version(n)}{used.get(n, '')})" for n, v in versions.items()))


def cmd_modality_version_pin(args) -> None:
    if not args.names:  # no names: exactly what `ensure` does
        cmd_modality_version_ensure(args)
        return
    _require_project(args)
    try:
        new = pin_modalities(args.project, args.names)
    except (ModalityVersionError, OSError) as exc:
        _fail(args, str(exc))
        return
    _emit(args, {"success": True, "pinned": new},
          "\n".join(f"Pinned {n} {v}" for n, v in new.items()) or "Nothing to pin.")


def cmd_modality_version_ensure(args) -> None:
    """What Studio runs when a project is opened: pin the latest exact version of every modality in use."""
    _require_project(args)
    try:
        result = pin_unpinned_in_use(args.project)
    except (ModalityVersionError, OSError) as exc:
        _fail(args, str(exc))
        return
    _emit(args, {"success": not result["blocked"], **result}, result["notice"] or "Every modality in use has a version pinned.")
    if result["blocked"]:
        sys.exit(1)


def _change(args, fn, verb: str) -> None:
    _require_project(args)
    try:
        version = fn(args.project, args.name)
    except (ModalityVersionError, OSError) as exc:
        _fail(args, str(exc))
        return
    _emit(args, {"success": True, "modality": args.name, "version": version},
          f"{verb} {args.name}: now {version}")


def cmd_modality_version_update(args) -> None:
    if not getattr(args, "check", False):
        _change(args, update_modality, "Updated")
        return
    _require_project(args)
    try:
        report = check_update(args.project, args.name)
    except (ModalityVersionError, OSError) as exc:
        _fail(args, str(exc))
        return
    _emit(args, {"success": True, **report}, format_update_report(report) + ("" if report["ok"] else "\nNothing was changed."))
    if not report["ok"]:
        sys.exit(1)


def cmd_modality_version_set(args) -> None:
    _change(args, lambda project, name: set_version(project, name, args.version), "Set")


def cmd_modality_version_freeze(args) -> None:
    _change(args, freeze_modality, "Kept")
