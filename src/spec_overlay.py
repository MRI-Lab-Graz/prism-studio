"""A project's own, not yet official specification: terms in `<project>/code/specification/terms/<modality>/`.

Phase 1 of docs/superpowers/specs/2026-10-23-specification-contributions-design.md (removed after v1.24.0; in git history). A local term file is
exactly a proposal term (no `Status`), so sharing it later is a plain copy into prism-specification. The
validator reads the overlay through `load_specification(project_root=...)`; the official registry always wins.
Project files are data: a bad file is skipped and reported, never trusted and never a crash.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from src.term_proposal import (
    MODALITY_NAME,
    ProposalError,
    as_v2,
    attach_links,
    build_proposal,
    check_with_specification,
    issue_url,
    load_inherited_sidecar,
    specification_scripts_dir,
)
from src.term_registry import borrowed_terms, context_value, load_registry, pinned_terms, term_columns, resolve_column, term_names

OVERLAY_PARTS = ("code", "specification")


class OverlayError(ValueError):
    """The overlay cannot be changed as asked; the message says why."""


@lru_cache(maxsize=None)
def _vendored(name: str):
    """A prism-specification script (scripts/specification/<name>.py): the rules for terms live there once."""
    spec = importlib.util.spec_from_file_location(f"overlay_{name}", specification_scripts_dir() / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"prism-specification script {name}.py cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _vendored_or_error(name: str):
    """A vendored script, or OverlayError when this installation lacks it."""
    try:
        return _vendored(name)
    except OSError as exc:
        raise OverlayError(
            f"the specification scripts (scripts/specification) are not installed, so local specification files are not used ({exc})"
        ) from exc


def _scripts():
    """The vendored term rules (check_terms, term_proposal), or OverlayError when this installation lacks them."""
    return _vendored_or_error("check_terms"), _vendored_or_error("term_proposal")


def overlay_root(project_root) -> Path:
    return Path(project_root).joinpath(*OVERLAY_PARTS)


def _terms_folder(project_root, modality: str) -> Path:
    return overlay_root(project_root) / "terms" / _checked_modality(modality)


def _real_overlay_folder(project_root, *parts: str) -> Path:
    """A folder under code/specification for writing or removing: no part of its path inside the project may be a symbolic link.

    A shared project could ship `code/specification -> /somewhere/else`; following it would write or delete
    outside the project.
    """
    current = Path(project_root)
    for part in (*OVERLAY_PARTS, *parts):
        current = current / part
        if current.is_symlink():
            raise OverlayError(f"{current} is a symbolic link; the specification folder of a project must be a real folder")
    return current


def _real_terms_folder(project_root, modality: str) -> Path:
    return _real_overlay_folder(project_root, "terms", _checked_modality(modality))


def _local_part(term_id) -> str | None:
    """The file stem of a `local:` term ID (`prism:` is accepted: old project files, and the form of a proposal)."""
    prefix, _, local = term_id.partition(":") if isinstance(term_id, str) else ("", "", "")
    return local if prefix in ("local", "prism") and _scripts()[1]._LOCAL.fullmatch(local) else None


def _relabel(term: dict, prefix: str, stems) -> dict:
    """The term with its ID (and its Parent, when the parent's stem is in `stems`) under `prefix`.

    A project's own terms are `local:<slug>`; the proposal that shares them is `prism:<slug>`. A child of an
    official parent keeps the official `prism:` parent.
    """
    out = {**term, "TermID": f"{prefix}:{term['TermID'].partition(':')[2]}"}
    parent = term.get("Parent")
    if isinstance(parent, str) and parent.partition(":")[2] in stems:
        out["Parent"] = f"{prefix}:{parent.partition(':')[2]}"
    return out


def load_local_terms(project_root, modality: str = "biosample") -> tuple[dict[str, dict], list[str]]:
    """The valid local terms (file stem -> term) and one message per file that was skipped."""
    folder = _terms_folder(project_root, modality)
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    if not files:
        return {}, []
    try:
        check_terms = _scripts()[0]
    except OverlayError as exc:
        return {}, [str(exc)]
    terms: dict[str, dict] = {}
    problems: list[str] = []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:  # RecursionError: absurdly nested JSON
            problems.append(f"{path.name}: cannot read ({type(exc).__name__})")
            continue
        if not isinstance(data, dict):
            problems.append(f"{path.name}: must be a JSON object")
        elif "Status" in data:
            problems.append(f"{path.name}: a local term has no Status (the maintainers' merge sets it)")
        elif _local_part(data.get("TermID")) != path.stem:
            problems.append(f"{path.name}: TermID {data.get('TermID')!r} must be local:{path.stem}")
        elif (bad := check_terms.type_problems(data, path.name)):
            problems += bad
        else:
            terms[path.stem] = data
    return {stem: _relabel(term, "local", terms) for stem, term in terms.items()}, problems


def _checked_modality(modality) -> str:
    """`modality` when it is a kind of data with an official stable schema; every caller-supplied name that becomes a path passes here."""
    from src.specification import current_specification  # lazy: specification imports this module

    spec = current_specification()
    if not (
        isinstance(modality, str) and re.fullmatch(MODALITY_NAME, modality)
        and (modality in spec.rules.tables
             or (modality in spec.prism_modalities and isinstance(_official_schema(modality), dict)))
    ):
        raise OverlayError(f"{modality}: not a kind of data of this specification")
    return modality


check_modality = _checked_modality  # the one public name: routes and commands refuse a bad name before they look for files


def _patch_file(project_root, modality: str) -> Path:
    return overlay_root(project_root) / "patches" / f"{_checked_modality(modality)}.json"


def load_local_patches(project_root, modality: str = "biosample") -> tuple[dict | None, list[str]]:
    """The project's schema patch for `modality` (operations the official schema already has are dropped) and messages.

    Invalid, unreadable or symlinked files are a message, never an exception; None when nothing is left to add.
    """
    try:
        path = _patch_file(project_root, modality)
    except OverlayError as exc:
        return None, [str(exc)]
    if not path.is_file():
        return None, []
    try:
        _real_overlay_folder(project_root, "patches")
    except OverlayError as exc:
        return None, [f"{path.name}: {exc}"]
    if path.is_symlink():
        return None, [f"{path.name}: is a symbolic link, not used"]
    try:
        schema_patch = _vendored("schema_patch")
        from src.schema_manager import DEFAULT_SCHEMA_DIR, load_schema  # lazy: specification imports this module

        data = json.loads(path.read_text(encoding="utf-8"))
        adds, notes = schema_patch.additions(load_schema(modality, DEFAULT_SCHEMA_DIR, "stable"), data)
    except OSError as exc:
        return None, [f"{path.name}: cannot be used ({type(exc).__name__}; the specification scripts may not be installed)"]
    except (ValueError, RecursionError) as exc:  # PatchError is a ValueError (but a different class per loaded copy)
        return None, [f"{path.name}: {exc}" if isinstance(exc, ValueError) else f"{path.name}: cannot read ({type(exc).__name__})"]
    operations = [
        {"op": "add_enum_values", "path": a["path"], "values": a["values"]} if a["kind"] == "enum"
        else {"op": "add_optional_properties", "path": a["path"], "properties": a["properties"]}
        for a in adds
    ]
    return {"operations": operations}, [f"{path.name}: {note}" for note in notes]


def local_patch_modalities(project_root, schemas: dict) -> tuple[list[str], list[str]]:
    """The modalities that have a patch file in the project, and one message per file that is not a kind of data of this run."""
    try:
        folder = _real_overlay_folder(project_root, "patches")
    except OverlayError as exc:
        return [], [f"patches: {exc}"]
    found: list[str] = []
    problems: list[str] = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        if re.fullmatch(MODALITY_NAME, path.stem) and path.stem in schemas:
            found.append(path.stem)
        else:
            problems.append(f"patches/{path.name}: not a kind of data of this run")
    return found, problems


def merge_terms(official: dict[str, dict], local: dict[str, dict], borrowed: dict[str, dict] | None = None) -> tuple[dict, frozenset[str], tuple[str, ...]]:
    """The official registry plus the local terms that add something.

    A local term is ignored when the official registry has its file stem, its TermID or ANY name it answers to
    (label, alias, equivalent), so a project can never shadow an official name. Returns (merged with official
    first, the TermIDs of the local terms in use, the TermIDs of the local terms ignored).
    """
    merged = dict(official)
    taken = {**(borrowed or {}), **official}  # `termsFrom` terms are official here too, but stay in their registry
    official_ids = {term.get("TermID") for term in taken.values()}
    official_names = {name for stem, term in taken.items() for name in term_names(stem, term)}
    in_use: set[str] = set()
    ignored: list[str] = []
    for stem, term in local.items():
        if stem in taken or term["TermID"] in official_ids or official_names & set(term_names(stem, term)):
            ignored.append(term["TermID"])
        else:
            merged[stem] = term
            in_use.add(term["TermID"])
    return merged, frozenset(in_use), tuple(ignored)


def _borrowed(modality: str) -> dict[str, dict]:
    from src.specification import current_specification  # lazy: specification imports this module

    return borrowed_terms(current_specification().term_modalities.get(modality, {}))


def write_local_terms(project_root, modality: str, terms: list[dict]) -> list[Path]:
    """Write one file per term (exactly the proposal term); every ID is checked before anything is written."""
    for term in terms:
        if _local_part(term.get("TermID")) is None:
            raise OverlayError(f"{term.get('TermID')!r} is not a valid local term ID (local:<slug>[.<specimen>])")
    folder = _real_terms_folder(project_root, modality)
    stems = {_local_part(term["TermID"]) for term in terms} | set(load_local_terms(project_root, modality)[0])
    terms = [_relabel(term, "local", stems) for term in terms]
    targets = [folder / f"{_local_part(term['TermID'])}.json" for term in terms]
    for path in targets:  # all of them first: nothing is written when one is in the way, and nothing is overwritten
        if path.exists() or path.is_symlink():
            raise OverlayError(f"{path.name} already exists in the project's specification folder; remove it first")
    folder.mkdir(parents=True, exist_ok=True)
    for term, path in zip(terms, targets):
        path.write_text(json.dumps(term, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return targets


def _links_folder(project_root, modality: str) -> Path:
    return overlay_root(project_root) / "mappings" / _checked_modality(modality)


def _family(term_id: str) -> str:
    return term_id.partition(":")[2].partition(".")[0]


def load_local_links(project_root, modality: str = "biosample") -> dict[str, dict]:
    """{`prism:` ID: {vocabulary: URL}} of the project's local links (`code/specification/mappings/<modality>/<family>.json`).

    Project data is untrusted: a file or entry that is not the expected shape is skipped; the proposal check judges the rest."""
    return {f"prism:{_local_part(term_id)}": entry["SameAs"] for term_id, entry in load_local_mappings(project_root, modality).items()
            if isinstance(entry.get("SameAs"), dict)}


def load_local_mappings(project_root, modality: str = "biosample") -> dict[str, dict]:
    """{ID: mapping entry} of the project's own mapping files, whole entries (SameAs, Measures, ValueRules, Levels).

    Project data is untrusted: an unreadable file, a non-object file, an entry that is not an object or an ID that
    is not `local:`/`prism:<slug>` is skipped (the mappings checker reports problems)."""
    folder = _links_folder(project_root, modality)
    found: dict[str, dict] = {}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        for term_id, entry in (data.items() if isinstance(data, dict) else ()):
            if isinstance(entry, dict) and _local_part(term_id) is not None:
                found[term_id] = entry
    return found


def write_local_links(project_root, modality: str, links: dict[str, dict]) -> list[Path]:
    """Add the links ({ID: {vocabulary: URL}}) to the family files of the project's local mappings; the IDs become `local:`."""
    folder = _real_overlay_folder(project_root, "mappings", _checked_modality(modality))
    by_family: dict[str, dict] = {}
    for term_id, same in links.items():
        if _local_part(term_id) is None:
            raise OverlayError(f"{term_id!r} is not a valid local term ID")
        by_family.setdefault(_family(term_id), {})[f"local:{term_id.partition(':')[2]}"] = {"SameAs": same}
    written = []
    for family, entries in by_family.items():
        path = folder / f"{family}.json"
        if path.is_symlink():
            raise OverlayError(f"{path} is a symbolic link; the specification folder of a project must be a real folder")
        try:
            existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, ValueError, RecursionError) as exc:
            raise OverlayError(f"{path.name} cannot be read ({type(exc).__name__}); fix or remove it first") from exc
        if not isinstance(existing, dict):
            raise OverlayError(f"{path.name} must be a JSON object; fix or remove it first")
        folder.mkdir(parents=True, exist_ok=True)
        for key, entry in entries.items():  # an entry keeps its other vocabularies
            old = existing.get(key)
            old_same = old.get("SameAs") if isinstance(old, dict) and isinstance(old.get("SameAs"), dict) else {}
            existing[key] = {**(old if isinstance(old, dict) else {}), "SameAs": {**old_same, **entry["SameAs"]}}
        path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    return written


def _remove_local_links(project_root, modality: str, term_ids: list[str]) -> None:
    """Drop the links of removed local terms; a family file left empty is removed."""
    folder = _real_overlay_folder(project_root, "mappings", _checked_modality(modality))
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(data, dict) or path.is_symlink():
            continue
        kept = {k: v for k, v in data.items() if _local_part(k) not in term_ids}
        if kept != data:
            path.write_text(json.dumps(kept, indent=2, ensure_ascii=False) + "\n", encoding="utf-8") if kept else path.unlink()


def remove_local_terms(project_root, modality: str, term_id: str) -> list[Path]:
    """Remove a local term and, for a parent, the local children that name it as their Parent."""
    stem = _local_part(term_id)
    if stem is None:
        raise OverlayError(f"{term_id!r} is not a valid local term ID")
    folder = _real_terms_folder(project_root, modality)
    target = folder / f"{stem}.json"
    if target.is_symlink() or not target.is_file():
        raise OverlayError(f"no local term {term_id} in this project")
    doomed = [target]
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        if isinstance(data, dict) and data.get("Parent") in (f"prism:{stem}", f"local:{stem}") and path != target and not path.is_symlink():
            doomed.append(path)
    _remove_local_links(project_root, modality, [p.stem for p in doomed])  # first: refuses a symlinked folder before anything is deleted
    for path in doomed:
        path.unlink()
    return doomed


# --- a project's survey fingerprints (code/specification/survey/<task>.json) ----------------------------

_HASH = re.compile(r"[0-9a-f]{64}")
# one segment, as scripts/specification/survey_ids.py _LOCAL: a task name with a "." would collide with an item ID
_TASK = re.compile(r"[a-z][a-z0-9-]{0,62}")


def _survey_problem(data, stem: str) -> str | None:
    """Why a fingerprint file's content is not valid, or None."""
    if not isinstance(data, dict):
        return "must be a JSON object"
    from src.survey_fingerprints import VERSION  # lazily: it imports the survey term machinery

    if type(data.get("Version")) is not int or data["Version"] != VERSION:
        return f"Version {data.get('Version')!r} is not supported (expected {VERSION})"
    if data.get("Task") != stem or not _TASK.fullmatch(stem):
        return f"Task {data.get('Task')!r} must be the file name {stem!r} (a slug)"
    items = data.get("Items")
    if not isinstance(items, dict):
        return "Items must be an object"
    for key, item in items.items():
        wording = item.get("Wording") if isinstance(item, dict) else None
        scales = item.get("Scales") if isinstance(item, dict) else None
        if not isinstance(wording, dict) or not all(isinstance(k, str) and isinstance(v, str) and _HASH.fullmatch(v) for k, v in wording.items()):
            return f"item {key!r}: Wording must map a language to a 64-character hash"
        if not isinstance(scales, list) or not all(isinstance(v, str) and _HASH.fullmatch(v) for v in scales):
            return f"item {key!r}: Scales must be a list of 64-character hashes"
    return None


def load_local_survey(project_root) -> tuple[dict[str, dict], list[str]]:
    """The valid local survey fingerprints (task -> content) and one message per file that was skipped."""
    try:
        folder = _real_overlay_folder(project_root, "survey")  # never follow a symlinked folder out of the project
    except OverlayError as exc:
        return {}, [str(exc)]
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    found: dict[str, dict] = {}
    problems: list[str] = []
    for path in files:
        if path.is_symlink():
            problems.append(f"{path.name}: is a symbolic link, not read")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            problems.append(f"{path.name}: cannot read ({type(exc).__name__})")
            continue
        if (why := _survey_problem(data, path.stem)):
            problems.append(f"{path.name}: {why}")
        else:
            found[path.stem] = data
    return found, problems


def write_local_survey(project_root, fingerprint: dict) -> Path:
    """Write the task's fingerprint file, or merge new items, languages and scale hashes into the existing one.

    A language already present for an item raises OverlayError; everything is checked before anything is written.
    """
    task = fingerprint.get("Task")
    if (why := _survey_problem(fingerprint, task if isinstance(task, str) else "")):
        raise OverlayError(f"not a valid survey fingerprint: {why}")
    folder = _real_overlay_folder(project_root, "survey")
    path = folder / f"{task}.json"
    merged = fingerprint
    if path.exists() or path.is_symlink():
        try:
            if path.is_symlink():
                raise OSError("symbolic link")
            old = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            old = None
        if old is None or _survey_problem(old, task):
            raise OverlayError(f"{path.name} already exists in the project's specification folder and is not a valid fingerprint; remove it first")
        for key, item in fingerprint["Items"].items():
            clash = set(item["Wording"]) & set(old["Items"].get(key, {}).get("Wording", {}))
            if clash:
                raise OverlayError(f"{path.name} already has {', '.join(sorted(clash))} for item {key!r}; remove the file first")
        merged = old
        for key, item in fingerprint["Items"].items():
            target = merged["Items"].setdefault(key, {"Wording": {}, "Scales": []})
            target["Wording"].update(item["Wording"])
            target["Scales"] += [h for h in item["Scales"] if h not in target["Scales"]]
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def remove_local_survey(project_root, task: str) -> Path:
    """Remove a task's fingerprint file."""
    if not isinstance(task, str) or not _TASK.fullmatch(task):
        raise OverlayError(f"{task!r} is not a valid task name")
    target = _real_overlay_folder(project_root, "survey") / f"{task}.json"
    if target.is_symlink() or not target.is_file():
        raise OverlayError(f"no local survey fingerprint {task} in this project")
    target.unlink()
    return target


# --- operations the CLI and the Contribute page share ------------------------------------------------

_NOT_PROJECT_DATA = {"code", "derivatives", "sourcedata", ".git", ".datalad"}


@pinned_terms
def merged_registry(project_root, modality: str = "biosample") -> dict[str, dict]:
    """The official registry plus the project's local terms (the official one wins)."""
    return merge_terms(load_registry(modality), load_local_terms(project_root, modality)[0], _borrowed(modality))[0]


def _project_specimens(project_root, modality: str) -> list[str] | None:
    """The SpecimenType values of the official schema plus the project's patch; None when there is no patch."""
    patch, _ = load_local_patches(project_root, modality)
    if patch is None:
        return None
    from src.schema_manager import DEFAULT_SCHEMA_DIR, load_schema

    schema = _vendored("schema_patch").apply_patch(load_schema(modality, DEFAULT_SCHEMA_DIR, "stable"), patch)[0]
    try:
        return schema["properties"]["Technical"]["properties"]["SpecimenType"]["enum"]
    except (KeyError, TypeError):  # a kind of data without sample types (survey, ...): callers use the official ones
        return None


@pinned_terms
def add_local_term(
    project_root, *, column: str, data_file=None, sidecar_file=None, label=None, modality: str = "biosample",
    links: dict[str, str] | None = None,
) -> dict:
    """Make a column's metric a local term of this project: build the proposal, check it, write the term files."""
    if bool(data_file) == bool(sidecar_file):
        raise OverlayError("give exactly one of a data file and a sidecar file")
    try:
        if data_file:
            sidecar, _path = load_inherited_sidecar(data_file)
        else:
            sidecar = json.loads(Path(sidecar_file).read_text(encoding="utf-8"))
        registry = merged_registry(project_root, modality)
        proposal = build_proposal(registry, sidecar, column, label, modality)
        attach_links(proposal, links or {})
    except (ProposalError, OSError, ValueError, RecursionError) as exc:
        raise OverlayError(str(exc) or type(exc).__name__) from exc
    local_stems = set(load_local_terms(project_root, modality)[0])  # the check speaks prism: (the proposal's form)
    proposal["terms"] = [_relabel(term, "prism", local_stems) for term in proposal["terms"]]
    # the check wants a Status on every registry entry; a local term has none until the maintainers merge it
    checked_against = {
        stem: term if "Status" in term else {**_relabel(term, "prism", local_stems), "Status": "official"}
        for stem, term in registry.items()
    }
    new_stems = {term["TermID"].partition(":")[2] for term in proposal["terms"]}
    if taken := sorted(new_stems & local_stems):
        raise OverlayError("; ".join(f"local:{stem} is already a local term of this project" for stem in taken))
    other_stems = local_stems - new_stems  # existing local terms
    # another, already broken local term must not stop an unrelated metric: drop only the problems that name one
    # (the registry check prefixes its messages with the file stem); everything else blocks, the safe default
    problems = [
        p for p in check_with_specification(proposal, checked_against, _project_specimens(project_root, modality))
        if not any(p.startswith(f"{stem}:") for stem in other_stems)
    ]
    if problems:
        raise OverlayError("; ".join(problems))
    terms = write_local_terms(project_root, modality, proposal["terms"])
    try:
        links = write_local_links(project_root, modality, proposal.get("links", {}))
    except OverlayError:
        for path in terms:  # no half-added term: a retry must not meet "already a local term"
            path.unlink()
        raise
    return {"proposal": proposal, "written": terms + links}


@pinned_terms
def list_local_items(project_root, modality: str = "biosample") -> list[dict]:
    """Every file of the overlay: layer, ID, and whether it is local, now official (ignored) or invalid."""
    terms, problems = load_local_terms(project_root, modality)
    _merged, _in_use, ignored = merge_terms(load_registry(modality), terms, _borrowed(modality))  # the validator's decision, not a second one
    folder = _terms_folder(project_root, modality)
    items = []
    for stem, term in terms.items():
        now_official = term["TermID"] in ignored
        items.append({
            "layer": 3, "modality": modality, "id": term["TermID"], "label": term.get("Label") or term["TermID"],
            "path": str(folder / f"{stem}.json"), "status": "now-official" if now_official else "local",
        })
    for problem in problems:
        items.append({
            "layer": 3, "modality": modality, "id": None, "label": None, "problem": problem,
            "path": str(folder / problem.split(":", 1)[0]), "status": "invalid",
        })
    items += _patch_items(project_root, modality)
    return items


def list_all_local_items(project_root) -> list[dict]:
    """The Propose page's list: biosample's terms and additions, plus the additions of every other kind of data."""
    from src.specification import current_specification  # lazy: specification imports this module

    items = list_local_items(project_root, "biosample")
    for modality in local_patch_modalities(project_root, current_specification().schemas)[0]:
        if modality != "biosample":
            items += _patch_items(project_root, modality)
    return items


def _patch_items(project_root, modality: str) -> list[dict]:
    """Layer 2 items of the overlay: one per added value or property, with the status the validator would give it."""
    patch, messages = load_local_patches(project_root, modality)
    path = str(_patch_file(project_root, modality))
    items = []
    for op in (patch or {}).get("operations", []):
        for name in op.get("values") or op["properties"]:
            ident = f"{op['path']}: {name}"
            items.append({
                "layer": 2, "modality": modality, "id": ident, "label": ident, "path": path, "status": "local",
                **({"field": op["path"], "value": name} if op["op"] == "add_enum_values" else {}),
            })
    for message in messages:
        official = message.endswith(" is already official")
        items.append({
            "layer": 2, "modality": modality, "id": message.partition(": ")[2].removesuffix(" is already official") if official else None,
            "label": None, "path": path, "status": "now-official" if official else "invalid",
            **({} if official else {"problem": message}),
        })
    return items


def _official_schema(modality: str) -> dict:
    from src.schema_manager import DEFAULT_SCHEMA_DIR, load_schema  # lazy: specification imports this module

    return load_schema(modality, DEFAULT_SCHEMA_DIR, "stable")


def _existing_patch(project_root, modality: str) -> tuple[Path, dict]:
    """The patch file for changing (symlinks refused) and its raw content; a broken file is an error, never overwritten."""
    path = _real_overlay_folder(project_root, "patches") / f"{_checked_modality(modality)}.json"
    if path.is_symlink():
        raise OverlayError(f"{path} is a symbolic link; the specification folder of a project must be a real folder")
    if not path.exists():
        return path, {"operations": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise OverlayError(f"{path.name} cannot be read ({type(exc).__name__}); fix or remove it first") from exc
    if not (isinstance(data, dict) and isinstance(data.get("operations"), list)):
        raise OverlayError(f"{path.name} is not a schema patch; fix or remove it first")
    return path, data


def _write_patch(path: Path, patch: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(patch, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _enum_op(patch: dict, field: str) -> dict | None:
    return next((op for op in patch["operations"] if isinstance(op, dict) and op.get("op") == "add_enum_values" and op.get("path") == field), None)


def add_local_values(project_root, field: str, values: list[str], modality: str = "biosample") -> dict:
    """Add enum values (for example a new SpecimenType) to this project's patch: {"patch", "written", "skipped"}.

    Values the official schema has are skipped; when nothing is left nothing is written. The patch is checked by
    the vendored schema_patch.py (which also decides which fields may be extended) before anything is written.
    """
    sp = _vendored_or_error("schema_patch")
    path, patch = _existing_patch(project_root, modality)
    schema = _official_schema(modality)
    values = list(values) if isinstance(values, (list, tuple)) else values
    try:
        adds, _ = sp.additions(schema, {"operations": [{"op": "add_enum_values", "path": field, "values": values}]})
    except ValueError as exc:  # PatchError, a different class per loaded copy of the script
        if str(exc).startswith("nothing to add"):
            return {"patch": patch if patch["operations"] else None, "written": None, "skipped": list(values)}
        raise OverlayError(str(exc)) from exc
    new = adds[0]["values"]
    op = _enum_op(patch, field)
    if op is None:
        patch["operations"].append({"op": "add_enum_values", "path": field, "values": new})
    else:
        op["values"] = [*op["values"], *(v for v in new if v not in op["values"])]
    problems = sp.validate_patch(patch, schema)
    if problems:
        raise OverlayError("; ".join(problems))
    _write_patch(path, patch)
    return {"patch": patch, "written": path, "skipped": [v for v in values if v not in new]}


def remove_local_values(project_root, field: str, values: list[str], modality: str = "biosample") -> dict:
    """Remove enum values from this project's patch; the last one removes the file: {"removed", "written"}."""
    path, patch = _existing_patch(project_root, modality)
    op = _enum_op(patch, field)
    missing = [v for v in values if op is None or v not in op["values"]]
    if op is None or missing:
        raise OverlayError(f"{', '.join(map(str, missing or values))}: not in this project's additions to {field}")
    op["values"] = [v for v in op["values"] if v not in values]
    patch["operations"] = [o for o in patch["operations"] if o is not op or op["values"]]
    if patch["operations"]:
        _write_patch(path, patch)
        return {"removed": list(values), "written": path}
    path.unlink()
    return {"removed": list(values), "written": None}


def _enum_of(schema: dict, field: str):
    node = schema
    for part in field.split("."):
        node = (node.get("properties") or {}).get(part, {}) if isinstance(node, dict) else {}
    return node.get("enum") if isinstance(node, dict) else None


def _value_at(data, field: str):
    for part in field.split("."):
        data = data.get(part) if isinstance(data, dict) else None
    return data


def find_unknown_values(project_root, modality: str = "biosample") -> list[dict]:
    """Sidecar values outside the (patched) enums that could be added: {"field", "value", "sidecar"}, once per sidecar and value."""
    from src.specification import load_specification  # lazy: specification imports this module

    root = Path(project_root)
    spec = load_specification(project_root=root)
    schema = spec.schemas.get(modality) or {}
    sp = _vendored_or_error("schema_patch")
    found = []
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = sorted(name for name in subfolders if name not in _NOT_PROJECT_DATA)
        for name in sorted(n for n in names if n.endswith(f"_{modality}.json")):
            path = Path(folder) / name
            try:
                sidecar = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError):
                continue
            for field in spec.patchable_fields(modality):
                value = _value_at(sidecar, field)
                op = {"operations": [{"op": "add_enum_values", "path": field, "values": [value]}]}
                if isinstance(value, str) and value not in _enum_of(schema, field) and not sp.validate_patch(op, schema):
                    found.append({"field": field, "value": value, "sidecar": str(path)})
    return found


def find_unknown_metrics(project_root, modality: str = "biosample") -> list[dict]:
    """Analyte columns of the project's data files that neither the official registry nor a local term knows."""
    root = Path(project_root)
    registry = merged_registry(root, modality)
    found, seen = [], set()
    data_files = []
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = sorted(name for name in subfolders if name not in _NOT_PROJECT_DATA)  # never descend into them
        data_files += [Path(folder) / name for name in sorted(names) if name.endswith(f"_{modality}.tsv")]
    for data_file in data_files:
        try:
            sidecar, sidecar_path = load_inherited_sidecar(data_file)
        except ProposalError:
            continue
        specimen = context_value(sidecar, modality)
        for column, definition in term_columns(sidecar, modality):
            res = resolve_column(registry, column, definition, specimen)
            if res.kind == "unknown" and (sidecar_path, column) not in seen:
                seen.add((sidecar_path, column))
                found.append({
                    "modality": modality, "column": column, "data_file": str(data_file), "specimen": specimen,
                    "units": definition.get("Units"), "similar": list(res.similar),
                })
    return found


@pinned_terms
def proposal_for_local_terms(
    project_root, term_ids: list[str] | None = None, modality: str = "biosample", include_patch: bool = False
) -> dict:
    """The proposal that shares local terms: the named ones (default: every local term).

    `include_patch` adds the project's schema additions (patches/<modality>.json); a chosen term on a specimen
    that only the patch adds brings the patch along, so a proposal is never incomplete.

    A named child brings its local parent and a named parent its local children, so a proposal is never
    incomplete. Local terms the official registry has adopted since are left out and listed in `skipped`.
    Returns {"proposal": {"modality", "terms"}, "document" (format v2), "issue_url", "problems", "skipped"}.
    """
    local, _problems = load_local_terms(project_root, modality)
    official = load_registry(modality)
    _merged, in_use, ignored = merge_terms(official, local)
    usable = {stem: term for stem, term in local.items() if term["TermID"] in in_use}
    if term_ids is None:
        chosen_stems = list(usable)
        skipped = list(ignored)
    else:
        chosen_stems, skipped = [], []
        for term_id in term_ids:
            stem = _local_part(term_id)
            if stem is None or stem not in local:
                raise OverlayError(f"no local term {term_id} in this project")
            if local[stem]["TermID"] in ignored:
                if local[stem]["TermID"] not in skipped:
                    skipped.append(local[stem]["TermID"])
                continue
            term = usable[stem]
            related = [
                other_stem for other_stem, other in usable.items()
                if other["TermID"] == term.get("Parent") or other.get("Parent") == term["TermID"]
            ]
            chosen_stems += [stem, *related]
    chosen = [_relabel(usable[stem], "prism", local) for stem in dict.fromkeys(chosen_stems)]
    patch, patch_messages = load_local_patches(project_root, modality)
    added = {v for op in (patch or {}).get("operations", []) if op.get("path") == "Technical.SpecimenType" for v in op.get("values", [])}
    if patch and (include_patch or any(t.get("SpecimenType") in added for t in chosen)):
        skipped += [m.partition(": ")[2] for m in patch_messages if m.endswith(" is already official")]
    else:
        patch = None
    if not chosen and not patch:
        raise OverlayError("nothing to share" + (f" (covered by official terms: {', '.join(skipped)})" if skipped else ""))
    proposal = {"modality": modality, "terms": sorted(chosen, key=lambda t: t["TermID"]), **({"patch": patch} if patch else {})}
    local_links = load_local_links(project_root, modality)
    if links := {t["TermID"]: local_links[t["TermID"]] for t in chosen if t["TermID"] in local_links}:
        proposal["links"] = links
    document = as_v2(proposal)
    return {
        "proposal": proposal,
        "document": document,
        "issue_url": issue_url(document),
        "problems": check_with_specification(document, official),
        "skipped": skipped,
    }
