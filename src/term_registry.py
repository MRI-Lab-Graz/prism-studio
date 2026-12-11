"""Term registry: shipped terms (parent = analyte, child = analyte in one specimen).

JSON only (the validator image has no pandas). Spec:
docs/superpowers/specs/2026-10-22-biosample-term-registry-design.md (removed after v1.24.0; in git history)
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]


def terms_root() -> Path:
    """`official/library/terms` in dev, in the validator image and in the frozen build.

    The frozen onedir build bundles `official/` at `<_MEIPASS>/official`
    (scripts/build/build_app.py), like the schemas.
    """
    candidates = [_REPO / "official" / "library" / "terms"]
    meipass = getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None
    if meipass:
        candidates.append(Path(meipass).resolve() / "official" / "library" / "terms")
    return next((c for c in candidates if c.is_dir()), candidates[0])



# (terms, mappings) of the project a run or command works on; None: the shipped ones
_project_dirs: contextvars.ContextVar[tuple[Path, Path] | None] = contextvars.ContextVar("prism_terms", default=None)


@contextlib.contextmanager
def project_terms(project_root):
    """Inside it, `load_registry` and `load_mappings` read the version `project_root` is pinned to
    (None: the shipped one, whatever surrounds the call)."""
    dirs = None
    if project_root is not None:
        from src import spec_fetch  # lazy: spec_fetch reads terms_root() from here
        from src.modality_versions import pinned_release

        tag = pinned_release(project_root)[0]
        if tag and tag != spec_fetch.shipped_tag():
            dirs = spec_fetch.release_dirs(tag)[1:]
    token = _project_dirs.set(dirs)
    try:
        yield
    finally:
        _project_dirs.reset(token)


def pinned_terms(function):
    """For functions whose first argument is the project they work on."""

    @functools.wraps(function)
    def wrapper(project_root, *args, **kwargs):
        with project_terms(project_root):
            return function(project_root, *args, **kwargs)

    return wrapper


def _read_terms_root() -> Path:
    dirs = _project_dirs.get()
    return dirs[0] if dirs else terms_root()


def read_mappings_root() -> Path:
    dirs = _project_dirs.get()
    return dirs[1] if dirs else mappings_root()


def load_registry(modality: str = "biosample", root: Path | None = None) -> dict[str, dict]:
    """Map each term file's stem (the local part of its TermID) to the parsed term.

    A missing folder gives an empty registry; unreadable files are skipped
    (scripts/specification/check_terms.py is the place that reports problems).
    """
    folder = Path(root or _read_terms_root()) / modality
    registry: dict[str, dict] = {}
    for path in sorted(folder.glob("*.json")):
        try:
            term = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(term, dict):
            registry[path.stem] = term
    return registry


@dataclass(frozen=True)
class Resolution:
    """How a sidecar column relates to the registry.

    kind: term | specimen_mismatch | known_analyte_new_specimen | suggestion |
    deprecated | unknown. `term` is the resolved child (or the parent when no
    child exists for the specimen); `similar` lists term IDs worth showing.
    """

    kind: str
    term: dict | None = None
    similar: tuple[str, ...] = ()
    message: str = ""


def term_names(key: str, term: dict) -> list[str]:
    """Every string a term answers to, lowercased."""
    names = [term.get("TermID"), key, term.get("Label")]
    names += list(term.get("Aliases") or []) + list(term.get("Equivalents") or [])
    return [n.lower() for n in names if isinstance(n, str)]


def find_term(registry: dict[str, dict], name: str) -> tuple[str, dict] | None:
    """Exact full ID, then bare slug, then label/alias/equivalent (case-insensitive)."""
    if not isinstance(name, str) or not name:
        return None
    for key, term in registry.items():
        if term.get("TermID") == name:
            return key, term
    if name in registry:
        return name, registry[name]
    lowered = name.lower()
    if lowered in registry:  # the slug in any case beats a label (survey item `DASS21` vs instrument `dass21`)
        return lowered, registry[lowered]
    for key, term in registry.items():
        if lowered in term_names(key, term):
            return key, term
    return None


def mappings_root() -> Path:
    """`official/library/mappings`, next to the terms (dev, validator image, frozen build)."""
    return terms_root().parent / "mappings"


def load_mappings(modality: str = "biosample", root: Path | None = None) -> dict[str, dict]:
    """Every mapping entry of a modality, keyed by full PRISM ID: {ID: {SameAs, Measures, ValueRules, Levels}}.

    Files are `<root>/<modality>/<family>.json`. They are data, not trusted: an unreadable file, a
    non-object file or an entry that is not an object is skipped (scripts/specification/check_mappings.py
    reports problems). Only a plain `*.json` listing is read; no file name is used to build another path.
    """
    if not isinstance(modality, str) or not re.fullmatch(r"[a-z0-9_-]+", modality):
        return {}
    folder = Path(root or read_mappings_root()) / modality
    found: dict[str, dict] = {}
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            found.update({k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)})
    return found


def term_links(
    registry: dict[str, dict], term: dict, mappings: dict[str, dict] | None = None, modality: str = "biosample"
) -> dict[str, dict]:
    """The ontology links (`SameAs` of mappings/) of a term: {system: {"url", "from"}}, its parent's included.

    The term's own win. `from` is the TermID that carries the link. Anything that is not a string URL is
    left out. `mappings` defaults to the official mappings of `modality`.
    """
    if mappings is None:
        mappings = load_mappings(modality)
    parent = next((t for t in registry.values() if t.get("TermID") == term.get("Parent")), None) if term.get("Parent") else None
    links: dict[str, dict] = {}
    for source in (parent, term):
        tid = source.get("TermID") if source else None
        urls = mappings.get(tid, {}).get("SameAs") if isinstance(tid, str) else None
        if isinstance(urls, dict):
            links.update({k: {"url": v, "from": tid} for k, v in urls.items() if isinstance(v, str)})
    return links


def term_meaning(term: dict, mappings: dict[str, dict], registry: dict[str, dict] | None = None) -> dict:
    """`Measures` (own, else the parent's, with `MeasuresFrom` naming the carrying ID) and the term's own `ValueRules`.

    Anything that is not a list counts as none.
    """
    def own(t, key):
        tid = t.get("TermID") if isinstance(t, dict) else None
        value = mappings.get(tid, {}).get(key) if isinstance(tid, str) else None
        return (value if isinstance(value, list) else []), tid

    measures, origin = own(term, "Measures")
    if not measures and registry and isinstance(term.get("Parent"), str):
        parent = next((t for t in registry.values() if t.get("TermID") == term["Parent"]), None)
        measures, origin = own(parent, "Measures")
    return {"Measures": measures, "MeasuresFrom": origin if measures else None, "ValueRules": own(term, "ValueRules")[0]}


def borrowed_terms(declaration: dict) -> dict[str, dict]:
    """The official terms of a declaration's `termsFrom` registries (participants: biometrics)."""
    return {key: term for source in declaration.get("termsFrom", ()) for key, term in load_registry(source).items()}


def _similar(registry: dict[str, dict], probe: str) -> tuple[str, ...]:
    """Parent terms whose name is contained in the probe or contains it (substring only)."""
    lowered = probe.lower()
    if len(lowered) < 3:  # one or two letters match half the registry
        return ()
    hits = []
    for key, term in registry.items():
        if term.get("Level") not in ("analyte", "variable"):
            continue
        tokens = re.split(r"[^a-z0-9]+", lowered)  # a short name (age) must be a whole word, not part of "language"
        if any(len(n) >= 3 and (n in (lowered if len(n) > 3 else tokens) or lowered in n) for n in term_names(key, term)):
            hits.append(term["TermID"])
    return tuple(sorted(hits))


def resolve_column(registry: dict[str, dict], column: str, col_def: dict, specimen: str | None) -> Resolution:
    """Resolve one sidecar column against the registry (spec: "How a sidecar column refers to a term")."""
    ref = col_def.get("Term")
    ref = ref if isinstance(ref, str) and ref else None  # anything else is not a Term
    found = find_term(registry, ref) if ref else None
    if not found:
        hit = None if ref else find_term(registry, column)
        if not hit:
            return Resolution("unknown", None, _similar(registry, ref or column))
        # a name match only ever suggests, also for a deprecated term (then it points at the replacement)
        tid, new = hit[1]["TermID"], hit[1].get("ReplacedBy")
        if hit[1].get("Status") == "deprecated" and new:
            return Resolution("suggestion", hit[1], (new,), f"{column!r} looks like {tid}, which is deprecated; use {new}")
        return Resolution("suggestion", hit[1], (tid,), f"{column!r} looks like {tid}; add Term to use it")

    _key, term = found
    if term.get("Level") == "variable":  # one-level term: no specimen involved
        res = Resolution("term", term)
        if term.get("Status") == "deprecated":
            new = term.get("ReplacedBy", "")
            return Resolution("deprecated", term, (new,) if new else (), f"{term['TermID']} is deprecated; use {new}")
        return res
    res = _by_specimen(registry, term, specimen)
    # A deprecated term (itself or the child reached through it) still supplies
    # its definition, so a rename or merge never breaks a file.
    old = next((t for t in (term, res.term) if t and t.get("Status") == "deprecated"), None)
    if old and res.kind in ("term", "known_analyte_new_specimen"):
        new = old.get("ReplacedBy", "")
        return Resolution("deprecated", res.term, (new,) if new else (), f"{old['TermID']} is deprecated; use {new}")
    return res


def _by_specimen(registry: dict[str, dict], term: dict, specimen: str | None) -> Resolution:
    """Pick the child of `term` for the specimen (or check a child against it)."""
    if term.get("Level") == "analyte-specimen":
        if term.get("SpecimenType") == specimen:
            return Resolution("term", term)
        return Resolution(
            "specimen_mismatch", term, (),
            f"{term['TermID']} is a {term.get('SpecimenType')} term but the sidecar SpecimenType is {specimen!r}",
        )
    for child in registry.values():
        if child.get("Parent") == term["TermID"] and specimen and child.get("SpecimenType") == specimen:
            return Resolution("term", child)
    return Resolution(
        "known_analyte_new_specimen", term, (),
        f"{term['TermID']} is known, but not yet for specimen {specimen!r}",
    )


def _declaration(modality: str) -> dict:
    from src.specification import current_specification  # lazy: specification imports this module

    return current_specification().term_modalities.get(modality, {})


def term_columns(sidecar_data: dict, modality: str) -> list[tuple[str, dict]]:
    """The columns the term checks look at (the validator's notices and the Contribute page share this).

    Skips the sidecar blocks (the top-level properties of the modality's schema), the modality's
    `nonTermColumns` and Units "n/a".
    """
    from src.specification import current_specification  # lazy: specification imports this module

    spec = current_specification()
    if modality in spec.rules.tables:  # no schema: the blocks a template may carry beside its columns
        from src.instrument_ids import SECTIONS

        blocks = {"@context", *SECTIONS}
    else:
        blocks = (spec.schemas.get(modality) or {}).get("properties") or {}
    skip = set(spec.term_modalities.get(modality, {}).get("nonTermColumns", ())) | set(blocks)
    return [
        (name, definition)
        for name, definition in sidecar_data.items()
        if isinstance(definition, dict) and name not in skip and definition.get("Units") != "n/a"
    ]


def context_value(sidecar_data: dict, modality: str) -> str | None:
    """The value at the modality's `contextField` (biosample: Technical.SpecimenType); None when it has none."""
    field = _declaration(modality).get("contextField")
    node: Any = sidecar_data
    for part in field.split(".") if field else ():
        node = node.get(part) if isinstance(node, dict) else None
    return node if field and isinstance(node, str) else None
