"""Per-modality schema versions: which exist, which one applies, pins in project.json."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from src import spec_fetch
from src.cross_platform import _replace_with_retry
from src.schema_manager import DEFAULT_SCHEMA_DIR, _read_schema_file, load_schema, parse_version

VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
TAG_RE = re.compile(r"v\d+\.\d+\.\d+")


class ModalityVersionError(ValueError):
    """A modality name or version that does not exist (the message lists what does)."""


def _dir(schema_dir) -> Path:
    """`schema_dir`, else the schemas of the newest release (the shipped ones when none can be read)."""
    if schema_dir:
        return Path(schema_dir)
    try:
        return spec_fetch.release_dirs(spec_fetch.newest_tag())[0]
    except (spec_fetch.SpecFetchError, OSError):
        return Path(DEFAULT_SCHEMA_DIR)


def schema_dir_for(project_root, schema_dir=None) -> Path:
    """The schema folder for `project_root`: a project may be pinned to a fetched version; a dataset without
    project.json always gets the shipped ones, so its results are reproducible."""
    if schema_dir and Path(schema_dir).resolve() != Path(DEFAULT_SCHEMA_DIR).resolve():
        return Path(schema_dir)
    if project_root and _read_project(project_root) is not None:
        _fetch_pinned(project_root)
        return _dir(None)
    return Path(DEFAULT_SCHEMA_DIR)


def modality_names(schema_dir=None) -> list[str]:
    stable = _dir(schema_dir) / "stable"
    entities = json.loads((stable / "entities.schema.json").read_text(encoding="utf-8"))
    return [n for n in entities.get("modalities", {}) if (stable / f"{n}.schema.json").is_file()]


def _fetch_pinned(project_root) -> None:
    """Download the release a project is pinned to when this computer does not have it yet."""
    tag = read_terms_pin(project_root)
    if tag:
        spec_fetch.fetch_if_missing(tag)


def current_version(name: str, schema_dir=None) -> str:
    names = modality_names(schema_dir)
    if name not in names:
        raise ModalityVersionError(f"unknown modality '{name}'; known: {', '.join(names)}")
    path = _dir(schema_dir) / "stable" / f"{name}.schema.json"
    return json.loads(path.read_text(encoding="utf-8")).get("version", "1.0.0")


def current_survey_schema_version(schema_dir=None) -> str:
    """The survey schema's current version: what every writer of a survey template puts in Metadata.SchemaVersion."""
    return current_version("survey", schema_dir or DEFAULT_SCHEMA_DIR)  # writers write the format their code knows


def available_versions(name: str, schema_dir=None) -> list[str]:
    current = current_version(name, schema_dir)
    archived = {
        p.name[: -len(".schema.json")]
        for p in (_dir(schema_dir) / "archive" / name).glob("*.schema.json")
    }
    return sorted({current, *archived}, key=parse_version)


def load_modality_schema(name: str, version: str, schema_dir=None) -> dict:
    base = _dir(schema_dir)
    if version == current_version(name, schema_dir):  # also validates the name
        return load_schema(name, str(base), "stable")
    if not VERSION_RE.fullmatch(version):
        raise ModalityVersionError(f"'{version}' is not a version (use X.Y.Z)")
    path = base / "archive" / name / f"{version}.schema.json"
    schema = _read_schema_file(str(path), name, f"{name}@{version}")
    if schema is None:
        raise ModalityVersionError(
            f"{name} has no version {version}; available: {', '.join(available_versions(name, schema_dir))}"
        )
    return schema


def load_schema_for_project(name: str, project_root, schema_dir=None, version: str | None = "stable") -> dict | None:
    """The schema a project works against: its pin for ``name`` on the stable base, else what load_schema gives.
    One place, so the template editor, its save and the checks cannot disagree about the version."""
    if project_root:
        schema_dir = schema_dir_for(project_root, schema_dir)
    if version and VERSION_RE.fullmatch(version):  # an explicit number is that exact schema
        return load_modality_schema(name, version, schema_dir)
    if version in (None, "stable") and project_root:
        pinned = read_pins(project_root)[0].get(name)
        if pinned:
            return load_modality_schema(name, pinned, schema_dir)
    return load_schema(name, str(_dir(schema_dir)), version)


def editor_versions(name: str, project_root, schema_dir=None) -> dict:
    """What the template editor offers for ``name``: explicit version numbers, newest first, then the legacy
    schema bundles; and ``selected``, the version it starts on (the project's pin, else the latest)."""
    from src.schema_manager import get_available_schema_versions

    if project_root:
        schema_dir = schema_dir_for(project_root, schema_dir)
    legacy = [v for v in get_available_schema_versions(str(_dir(schema_dir))) if v != "stable"]
    try:
        selected = load_schema_for_project(name, project_root, schema_dir)["version"]
    except (ModalityVersionError, KeyError, TypeError):  # a pin to a version that is gone: start on the latest
        selected = current_version(name, schema_dir)
    return {
        "versions": sorted(available_versions(name, schema_dir), key=parse_version, reverse=True) + legacy,
        "selected": selected,
    }


def parse_overrides(items: list[str]) -> dict[str, str]:
    """['survey=1.0.3'] -> {'survey': '1.0.3'}; anything else is an error."""
    out: dict[str, str] = {}
    for item in items or []:
        name, sep, version = item.partition("=")
        if not (sep and name and VERSION_RE.fullmatch(version)):
            raise ModalityVersionError(f"'{item}': use NAME=X.Y.Z (for example survey=1.0.3)")
        out[name] = version
    return out


def resolve_modality_versions(pins=None, overrides=None, schema_dir=None):
    """(versions, sources): per modality override > project pin > latest."""
    names = modality_names(schema_dir)
    overrides, pins = dict(overrides or {}), dict(pins or {})
    unknown = sorted(set(overrides) - set(names))
    if unknown:
        raise ModalityVersionError(f"unknown modality {unknown}; known: {', '.join(names)}")
    versions: dict[str, str] = {}
    sources: dict[str, str] = {}
    for name in names:
        if name in overrides:
            versions[name], sources[name] = overrides[name], "cli"
        elif name in pins:
            versions[name], sources[name] = pins[name], "project.json"
        else:
            versions[name], sources[name] = current_version(name, schema_dir), "latest"
    return versions, sources


def _read_project(project_root) -> dict | None:
    path = Path(project_root) / "project.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _clean_map(value) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str) and VERSION_RE.fullmatch(v)}


def read_pins(project_root) -> tuple[dict[str, str], dict[str, str]]:
    """(SchemaVersions, SchemaVersionsAcknowledged) of a project; empty when absent or unreadable."""
    data = _read_project(project_root) or {}
    return _clean_map(data.get("SchemaVersions")), _clean_map(data.get("SchemaVersionsAcknowledged"))


def read_terms_pin(project_root) -> str | None:
    """The specification tag a project's terms are pinned to; None when absent or not a tag."""
    tag = (_read_project(project_root) or {}).get("TermsVersion")
    return tag if isinstance(tag, str) and TAG_RE.fullmatch(tag) else None


def new_project_pins() -> dict[str, str]:
    """What a new project.json starts with: the newest terms. Schemas are pinned by the first import."""
    newest = _newest_tag()
    return {"TermsVersion": newest} if newest else {}


def pinned_release(project_root) -> tuple[str | None, str]:
    """(tag, problem) of the terms and mappings a project reads; tag None means the shipped ones."""
    data = _read_project(project_root)
    if data is None:
        return None, ""
    _fetch_pinned(project_root)
    try:
        have = spec_fetch.available_tags()
        shipped = spec_fetch.shipped_tag()
    except (spec_fetch.SpecFetchError, OSError):
        return None, ""
    raw = data.get("TermsVersion")
    if raw is None:
        return have[-1], ""
    if raw in have:
        return raw, ""
    why = "is not downloaded" if read_terms_pin(project_root) else "is not a release tag like v1.0.0"
    return None, f"TermsVersion {raw!r} {why}; the terms shipped with Studio ({shipped}) are used"


def unavailable_pins(project_root, schema_dir=None) -> dict[str, str]:
    """Pinned schema versions this installation does not have: {modality: message}."""
    out = {}
    schema_dir = schema_dir_for(project_root, schema_dir)
    for name, version in read_pins(project_root)[0].items():
        try:
            if version not in available_versions(name, schema_dir):
                out[name] = f"{name} schema {version} (project.json) is not available; the version shipped with Studio is used"
        except ModalityVersionError:
            continue
    return out


def _write_pins(project_root, pins: dict[str, str], acknowledged: dict[str, str]) -> None:
    def change(data):
        data["SchemaVersions"] = dict(sorted(pins.items()))
        if acknowledged:
            data["SchemaVersionsAcknowledged"] = dict(sorted(acknowledged.items()))
        else:
            data.pop("SchemaVersionsAcknowledged", None)

    _write_project(project_root, change)


def _write_terms_pin(project_root, tag: str, acknowledged: str | None = None) -> None:
    def change(data):
        data["TermsVersion"] = tag
        if acknowledged:
            data["TermsVersionAcknowledged"] = acknowledged

    _write_project(project_root, change)


def _write_project(project_root, change) -> None:
    """Apply `change(data)` to project.json and replace the file in one step."""
    data = _read_project(project_root)
    if data is None:
        raise ModalityVersionError(f"no readable project.json in {project_root}")
    change(data)
    path = Path(project_root) / "project.json"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".project.json.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        shutil.copymode(path, tmp)
        _replace_with_retry(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def present_modalities(project_root, schema_dir=None) -> list[str]:
    root = Path(project_root)
    found = []
    for name in modality_names(schema_dir):
        if name == "events":  # events live next to other data (no events/ folder any more)
            has_files = any(root.glob("sub-*/*/*_events.*")) or any(
                root.glob("sub-*/ses-*/*/*_events.*")
            )
        else:
            folders = [*root.glob(f"sub-*/{name}"), *root.glob(f"sub-*/ses-*/{name}")]
            has_files = any(f.is_dir() and any(f.iterdir()) for f in folders)
        if has_files:
            found.append(name)
    return found


def pin_modalities(project_root, names, schema_dir=None) -> dict[str, str]:
    """Pin the current version of each named, not yet pinned modality; returns the new pins."""
    pins, acknowledged = read_pins(project_root)
    new = {n: current_version(n, schema_dir) for n in names if n not in pins}
    if new:
        _write_pins(project_root, {**pins, **new}, acknowledged)
    return new


def pin_present_modalities(project_root, schema_dir=None) -> dict[str, str]:
    if _read_project(project_root) is None:
        return {}
    return pin_modalities(project_root, present_modalities(project_root, schema_dir), schema_dir)


def pending_updates(project_root, schema_dir=None) -> list[tuple[str, str, str]]:
    pins, acknowledged = read_pins(project_root)
    out = []
    for name, pinned in sorted(pins.items()):
        try:
            latest = current_version(name, schema_dir)
        except ModalityVersionError:
            continue
        if parse_version(latest) > parse_version(pinned) and acknowledged.get(name) != latest:
            out.append((name, pinned, latest))
    terms, newest = read_terms_pin(project_root), _newest_tag()
    if terms and newest and spec_fetch._version(newest) > spec_fetch._version(terms):
        if (_read_project(project_root) or {}).get("TermsVersionAcknowledged") != newest:
            out.append(("terms", terms, newest))
    return out


def _newest_tag() -> str | None:
    try:
        return spec_fetch.newest_tag()
    except (spec_fetch.SpecFetchError, OSError):
        return None


def terms_versions() -> list[str]:
    """The term versions that can be chosen: the shipped tag and every downloaded one, oldest first."""
    try:
        return spec_fetch.available_tags()
    except (spec_fetch.SpecFetchError, OSError) as exc:
        raise ModalityVersionError(str(exc)) from exc


def _require_pinned(name: str, pins: dict[str, str]) -> None:
    if name not in pins:
        raise ModalityVersionError(
            f"'{name}' is not pinned in this project; pin it first: modality-version pin <project> {name}"
        )


def _template_files(project_root, name: str) -> list[Path]:
    folder = Path(project_root) / "code" / "library" / name
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def check_update(project_root, name: str, schema_dir=None, target: str | None = None) -> dict:
    """What moving ``name`` to its latest version (or to ``target``) would do, without writing: every template in
    ``code/library/<name>`` validated against the target version (a template without Metadata.SchemaVersion
    fails too). ``pinned`` is None for a project that has no pin yet. Versions are always explicit numbers."""
    from src.constants import SUPPORTED_MODALITIES
    from src.template_validate import validate_template_document

    if name == "terms":  # no template depends on the term version
        tags = terms_versions()
        target = target or tags[-1]
        if target not in tags:
            raise ModalityVersionError(f"terms has no version {target}; available: {', '.join(tags)}")
        return {"modality": name, "pinned": read_terms_pin(project_root), "target": target, "templates": [], "ok": True}
    versions = available_versions(name, schema_dir)  # also validates the name
    target = target or current_version(name, schema_dir)
    if target not in versions:
        raise ModalityVersionError(f"{name} has no version {target}; available: {', '.join(versions)}")
    app_root = _dir(schema_dir).parent
    templates = []
    for path in _template_files(project_root, name) if name in SUPPORTED_MODALITIES else []:
        try:
            template = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(template, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as exc:
            templates.append({"file": path.name, "stamp": None, "problems": [f"not a readable template: {exc}"]})
            continue
        metadata = template.get("Metadata")
        stamp = metadata.get("SchemaVersion") if isinstance(metadata, dict) else None
        found = validate_template_document(template, modality=name, app_root=app_root, schema_version=target)
        problems = [f"{e['path']}: {e['message']}" for e in found["errors"]]
        if not isinstance(stamp, str):
            problems.insert(0, "Metadata.SchemaVersion: missing (saving the template in the editor stamps it)")
        templates.append({"file": path.name, "stamp": stamp if isinstance(stamp, str) else None, "problems": problems})
    return {
        "modality": name,
        "pinned": read_pins(project_root)[0].get(name),
        "target": target,
        "templates": templates,
        "ok": not any(t["problems"] for t in templates),
    }


def format_update_report(report: dict, limit: int = 3) -> str:
    """The check as text: the move, then each failing template with its first few problems."""
    lines = [f"{report['modality']}: {report['pinned'] or 'no version pinned'} -> {report['target']}"]
    failing = [t for t in report["templates"] if t["problems"]]
    lines.append(f"{len(report['templates'])} template(s) checked, {len(failing)} fail")
    for t in failing:
        lines.append(f"  {t['file']} (stamped {t['stamp'] or 'none'}): {len(t['problems'])} problem(s)")
        lines += [f"    - {p}" for p in t["problems"][:limit]]
        if len(t["problems"]) > limit:
            lines.append(f"    - ... and {len(t['problems']) - limit} more")
    return "\n".join(lines)


def update_modality(project_root, name: str, schema_dir=None, target: str | None = None) -> str:
    """Move ``name`` (a modality or "terms") to its latest version or to ``target``, pinned as an explicit number. Refuses (writing nothing) while a
    template in the project fails the new version; on success the templates are stamped with it."""
    from src.utils.io import dump_json_text

    report = check_update(project_root, name, schema_dir, target)
    if name == "terms":
        _write_terms_pin(project_root, report["target"])
        return report["target"]
    if not report["ok"]:
        raise ModalityVersionError(
            f"{format_update_report(report)}\nFix these templates in the template editor, then update again."
        )
    pins, acknowledged = read_pins(project_root)
    target = report["target"]
    if _read_project(project_root) is None:
        raise ModalityVersionError(f"no readable project.json in {project_root}")
    for path in _template_files(project_root, name):  # stamps first: the pin moves only when all of it worked
        template = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(template, dict) and isinstance(template.get("Metadata"), dict) and template["Metadata"].get("SchemaVersion") != target:
            template["Metadata"]["SchemaVersion"] = target
            path.write_text(dump_json_text(template), encoding="utf-8")
    pins[name] = acknowledged[name] = target
    _write_pins(project_root, pins, acknowledged)
    return target


def set_version(project_root, name: str, version: str) -> str:
    """Switch a modality or "terms" to any available version, older or newer."""
    return update_modality(project_root, name, target=version)


def pin_unpinned_in_use(project_root, schema_dir=None) -> dict:
    """On project load: every modality in use (data or templates) without a pin gets the latest version as an
    explicit number, through ``update_modality`` (templates checked and stamped first). A modality whose
    templates fail stays unpinned and is named in the notice. ``notice`` is the one text CLI and Studio show."""
    if _read_project(project_root) is None:
        return {"pinned": {}, "blocked": {}, "notice": ""}
    pins, _ = read_pins(project_root)
    in_use = set(present_modalities(project_root, schema_dir))
    in_use |= {n for n in modality_names(schema_dir) if _template_files(project_root, n)}
    pinned, blocked = {}, {}
    for name in sorted(in_use - set(pins)):
        try:
            pinned[name] = update_modality(project_root, name, schema_dir)
        except (ModalityVersionError, OSError) as exc:  # a read-only project is "could not pin", not a crash
            blocked[name] = str(exc)
    lines = []
    if pinned:
        lines.append(
            "SchemaVersion is required in project.json; no version was set, so the latest was pinned: "
            + ", ".join(f"{n} {v}" for n, v in pinned.items())
            + '. Change it with: python prism_tools.py modality-version update "<project>" <modality> '
            "(Studio: Versions on the Project page)."
        )
    lines += [f"{n} has no SchemaVersion and could not be pinned:\n{m}" for n, m in blocked.items()]
    terms = None
    newest = _newest_tag()
    if (in_use or pins) and newest and "TermsVersion" not in (_read_project(project_root) or {}):
        try:
            _write_terms_pin(project_root, newest)
            terms = newest
            lines.append(f"TermsVersion was not set in project.json, so the newest was pinned: {newest}.")
        except (ModalityVersionError, OSError) as exc:
            lines.append(f"TermsVersion could not be pinned: {exc}")
    return {"pinned": pinned, "blocked": blocked, "terms": terms, "notice": "\n".join(lines)}


def freeze_modality(project_root, name: str, schema_dir=None) -> str:
    if name == "terms":
        pinned = read_terms_pin(project_root)
        if not pinned:
            raise ModalityVersionError("terms are not pinned in this project; pin them: modality-version set <project> terms <tag>")
        _write_terms_pin(project_root, pinned, acknowledged=terms_versions()[-1])
        return pinned
    pins, acknowledged = read_pins(project_root)
    _require_pinned(name, pins)
    acknowledged[name] = current_version(name, schema_dir)
    _write_pins(project_root, pins, acknowledged)
    return pins[name]


def project_versions(project_root) -> list[dict]:
    """What a user can switch: one row per modality the project uses (data, templates or a pin), then "terms".
    ``selected`` is the pin, else what validation uses (the newest); ``newer`` is an update not yet decided."""
    data = _read_project(project_root)
    if data is None:
        raise ModalityVersionError(f"no readable project.json in {project_root}")
    _fetch_pinned(project_root)
    pins, _ = read_pins(project_root)
    names = modality_names()
    in_use = set(present_modalities(project_root)) | (set(pins) & set(names))
    in_use |= {n for n in names if _template_files(project_root, n)}
    newer = {name for name, _, _ in pending_updates(project_root)}

    def row(name, versions, newest, pin):
        return {"name": name, "selected": newest if pin is None else str(pin), "newest": newest,
                "versions": versions, "newer": name in newer, "pinned": pin is not None}

    rows = [row(n, available_versions(n), current_version(n), pins.get(n)) for n in sorted(in_use)]
    tags = terms_versions()
    return [*rows, row("terms", tags, tags[-1], data.get("TermsVersion"))]


def pin_after_import(output_root) -> None:
    """Pin modalities a conversion just wrote; a problem here must never fail the conversion."""
    try:
        new = pin_present_modalities(output_root, DEFAULT_SCHEMA_DIR)  # the version the writers wrote
    except Exception as exc:  # noqa: BLE001 - pinning is best effort
        print(f"Warning: could not record modality versions in project.json: {exc}", file=sys.stderr)
        return
    for name, version in new.items():
        print(f"Pinned {name} schema version {version} in project.json", file=sys.stderr)


def format_pending_hint(project_root, pending) -> list[str]:
    """One note for everything with a newer version; validation runs anyway and the user decides."""
    if not pending:
        return []
    command = "python prism_tools.py modality-version"
    newer = ", ".join(f"{name} {latest} (this project uses {pinned})" for name, pinned, latest in pending)
    name = pending[0][0] if len(pending) == 1 else "<name>"
    return [
        f"Newer versions are available: {newer}. You decide: "
        f'{command} update "{project_root}" {name} switches; {command} freeze "{project_root}" {name} keeps '
        "yours and ends this note. In Studio: Versions on the Project page."
    ]


def project_schema_summary(project_root, schema_dir=None) -> dict:
    """What validation applies to this project: version per modality it has data for, and its local additions."""
    from src.spec_overlay import list_all_local_items  # lazy: spec_overlay imports the specification

    pins, _ = read_pins(project_root)
    schema_dir = schema_dir_for(project_root, schema_dir)  # the folder a validation of this project reads
    versions, sources = resolve_modality_versions(pins, schema_dir=schema_dir)
    newer = {n: latest for n, _, latest in pending_updates(project_root, schema_dir)}
    return {
        "schemas": [
            {"name": n, "version": versions[n], "pinned": sources[n] == "project.json"}
            | ({"newer": newer[n]} if n in newer else {})
            for n in present_modalities(project_root, schema_dir)
        ],
        "local_additions": sum(item["status"] == "local" for item in list_all_local_items(project_root)),
    }
