"""What the validator knows (modalities, schemas, terms) as one object, current for one validation run.

Phase 0 of docs/superpowers/specs/2026-10-23-specification-contributions-design.md (removed after v1.24.0; in git history). Validation code asks
`current_specification()` instead of reading constants frozen at import or hand-written modality lists, so a
project's local additions (later phases) can be part of one run without leaking into the next project.
Outside a run the official specification is current, so converters and CLI tools without a project behave as before.
"""

from __future__ import annotations

import contextlib
import contextvars
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache
from typing import Iterator

from src.entity_rules import EntityRules, load_entity_rules
from src.schema_manager import DEFAULT_SCHEMA_DIR, load_all_schemas
from src.spec_overlay import (
    _vendored, load_local_mappings, load_local_patches, load_local_terms, local_patch_modalities, merge_terms,
)
from src.term_registry import borrowed_terms, load_mappings, load_registry, project_terms, read_mappings_root


@dataclass(frozen=True, eq=False)  # compared by identity: the dict fields would make a generated __eq__/__hash__ costly or fail
class Specification:
    rules: EntityRules
    schemas: dict
    terms: dict  # modality -> {term file stem -> term}, the official registry plus the project's local terms
    local_terms: frozenset = frozenset()  # TermIDs of the local terms in use
    ignored_local: tuple = ()  # TermIDs of local terms the official registry now has (the official one wins)
    overlay_problems: tuple = ()  # one message per project overlay file that was skipped
    local_patches: tuple = ()  # modalities whose schema carries the project's patch
    ignored_patch_items: tuple = ()  # additions of a patch the official schema now has (the official one wins)
    pin_problems: tuple = ()  # the project's pinned term version cannot be used
    mappings: dict = field(default_factory=dict)  # modality -> {ID -> {SameAs, Measures, ValueRules, Levels}}: the links of mappings/

    def mappings_for(self, term_id: str) -> dict:
        """The mapping entry of an ID (official, else the project's own), or {} when it has none."""
        return next((m[term_id] for m in self.mappings.values() if term_id in m), {})

    def registry_for(self, modality: str, terms: dict | None = None) -> dict[str, dict]:
        """The terms a column of this kind may resolve to: its own, plus those of its declaration's `termsFrom`."""
        found: dict = {}
        for source in (*self.term_modalities.get(modality, {}).get("termsFrom", ()), modality):
            found.update((self.terms if terms is None else terms).get(source, {}))
        return found

    # Derived once per specification (the rules compute them on every access); they replace the constants
    # validator.py used to freeze at import.
    def patchable_fields(self, modality: str) -> list[str]:
        """Dotted paths of the enum fields of `modality` a project may extend (none when the scripts are missing)."""
        try:
            return _vendored("schema_patch").enum_fields(self.schemas.get(modality) or {})
        except OSError:
            return []

    @cached_property
    def prism_modalities(self) -> set[str]:
        return self.rules.prism_modalities

    @cached_property
    def term_modalities(self) -> dict[str, dict]:
        return self.rules.term_modalities

    @cached_property
    def described_columns(self) -> set[str]:
        return self.rules.described_columns_modalities

    @cached_property
    def bids_modalities(self) -> set[str]:
        return self.rules.bids_modalities

    @cached_property
    def modality_patterns(self) -> dict[str, str]:
        """Filename regex per modality that has suffixes (strict enforcement applies to PRISM modalities)."""
        return {name: self.rules.pattern_for(name) for name, rule in self.rules.modalities.items() if rule.suffixes}


def load_specification(
    rules: EntityRules | None = None, schemas: dict | None = None, project_root=None
) -> Specification:
    """Build a specification: the official one, or with other `rules` / already loaded `schemas`.

    The runner passes the schemas it loaded with the project's version pins and the project's root, whose
    pinned terms and code/specification/ overlay apply (the official registry always wins over the overlay).
    """
    with project_terms(project_root):
        spec = _load(rules, schemas, project_root)
    if project_root is not None:
        from src.modality_versions import pinned_release  # lazy, as in term_registry

        problem = pinned_release(project_root)[1]
        spec = replace(spec, pin_problems=(problem,) if problem else ())
    return spec


def _load(rules: EntityRules | None, schemas: dict | None, project_root) -> Specification:
    terms: dict = {}
    local: set = set()
    ignored: list = []
    problems: list = []
    schemas = schemas if schemas is not None else load_all_schemas(DEFAULT_SCHEMA_DIR)
    patched: list = []
    official_now: list = []
    rules = rules if rules is not None else load_entity_rules()
    root = read_mappings_root()
    folders = sorted(root.iterdir()) if root.is_dir() else []  # a build may not carry mappings/
    mappings = {folder.name: load_mappings(folder.name) for folder in folders if folder.is_dir()}
    for modality in rules.term_modalities:
        registry = load_registry(modality)
        if project_root is not None:
            found, skipped = load_local_terms(project_root, modality)
            registry, in_use, dropped = merge_terms(registry, found, borrowed_terms(rules.term_modalities[modality]))
            local |= in_use
            ignored += dropped
            problems += skipped
        terms[modality] = registry
    if project_root is not None:
        for modality in (*rules.term_modalities, "survey"):  # survey IDs are derived from templates, not a term registry
            if modality in rules.prism_modalities or modality in rules.tables:
                mappings[modality] = {**load_local_mappings(project_root, modality), **mappings.get(modality, {})}  # official wins
        names, skipped = local_patch_modalities(project_root, schemas)
        problems += skipped
        for modality in names:
            patch, notes = load_local_patches(project_root, modality)
            official_now += [n for n in notes if n.endswith(" is already official")]
            problems += [n for n in notes if n not in official_now]
            if patch and isinstance(schemas.get(modality), dict):
                try:
                    schemas = {**schemas, modality: _vendored("schema_patch").apply_patch(schemas[modality], patch)[0]}
                    patched.append(modality)
                except ValueError as exc:  # the run's (version-pinned) schema may not fit the patch
                    problems.append(f"patches/{modality}.json: {exc}")
    return Specification(
        rules=rules,
        schemas=schemas,
        terms=terms,
        local_terms=frozenset(local),
        ignored_local=tuple(ignored),
        overlay_problems=tuple(problems),
        local_patches=tuple(patched),
        ignored_patch_items=tuple(official_now),
        mappings=mappings,
    )


@lru_cache(maxsize=None)
def official_specification() -> Specification:
    return load_specification()


_current: contextvars.ContextVar[Specification | None] = contextvars.ContextVar("prism_specification", default=None)


@contextlib.contextmanager
def use_specification(spec: Specification) -> Iterator[Specification]:
    """Make `spec` the current specification for the duration of one validation run."""
    token = _current.set(spec)
    try:
        yield spec
    finally:
        _current.reset(token)


def current_specification() -> Specification:
    return _current.get() or official_specification()
