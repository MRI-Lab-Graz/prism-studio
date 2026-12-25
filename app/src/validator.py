"""
Core validation logic for prism
"""

import os
import re
import json
import csv
import gzip
from pathlib import Path
from datetime import datetime
from typing import Callable
from jsonschema import ValidationError
from jsonschema.exceptions import best_match
from jsonschema.validators import validator_for
from src.schema_manager import (
    apply_schema_validation_profile,
    is_compatible_version,
    validate_schema_version,
)
from src.modality_versions import current_version, read_pins
from src.entity_rules import check_entities, load_entity_rules
from src.instrument_ids import stub_id_problems
from src.specification import current_specification
from src.term_registry import context_value, resolve_column, term_columns
from src.converters.survey_core import get_allowed_values, is_blank_label, is_end_anchored
from src.cross_platform import (
    normalize_path,
    safe_path_join,
    CrossPlatformFile,
    validate_filename_cross_platform,
)

# The constants below (_ENTITY_RULES, PRISM_MODALITIES, BIDS_MODALITIES, MODALITY_PATTERNS) are the OFFICIAL
# defaults, for code without a project and for tests that import them. Validation reads
# current_specification() instead (tests/test_specification_boundaries.py).
_ENTITY_RULES = load_entity_rules()

# PRISM-specific modalities that we validate with our schemas
# Standard BIDS modalities are passed through and should be validated by
# the optional BIDS validator instead.
# Sourced from app/schemas/stable/entities.schema.json (see src/entity_rules.py)
# rather than hardcoded here, so adding/changing a modality's suffix grammar
# only requires a rules-file edit.
PRISM_MODALITIES = _ENTITY_RULES.prism_modalities

# Standard BIDS modalities - we only do minimal checks (subject/session consistency)
# Full validation is delegated to the BIDS validator
BIDS_MODALITIES = _ENTITY_RULES.bids_modalities

# Modality patterns used for discovery and PRISM checks.
# Strict pattern enforcement is applied only to PRISM modalities.
MODALITY_PATTERNS = {
    modality: _ENTITY_RULES.pattern_for(modality)
    for modality, rule in _ENTITY_RULES.modalities.items()
    if rule.suffixes
}

# BIDS naming patterns
BIDS_REGEX = re.compile(
    r"^sub-[a-zA-Z0-9]+"  # subject
    r"(_ses-[a-zA-Z0-9]+)?"  # optional session; labels are free-form strings, no length/format coercion (e.g. ses-1, ses-01, ses-pre are all valid and distinct)
    r"(_[a-zA-Z0-9]+-[a-zA-Z0-9]+(-[a-zA-Z0-9]+)*)*"  # key-value pairs; values may contain hyphens (e.g., task-bfi-s)
    r"(_[a-zA-Z0-9]+)?$"  # generic suffix (e.g., _dwi, _T1w, _bold, _physio, _events)
)

# Raw-data codes for censored assay results; accepted in biosample columns that
# are not categorical (see validate_data_content). Exact strings only.
BIOSAMPLE_CENSORED_CODES = frozenset({"<LOD", "<LLOQ", ">ULOQ"})

# Not required by biosample.schema.json, but a template without them hides how
# the sample was taken and measured; validate_sidecar warns once per sidecar.
BIOSAMPLE_RECOMMENDED_TECHNICAL = (
    "CollectionMethod",
    "Anticoagulant",
    "FastingRequired",
    "ProcessingProtocol",
    "StorageTemperature",
    "Laboratory",
    "AssayMethod",
    "AssayKit",
)

# Column fields a resolved term supplies when the column does not set them. The specification's
# frozen-terms check reads the same list (check_terms.INHERITED_FIELDS); a test keeps both equal.
TERM_INHERITED_FIELDS = (
    "Units", "DataType", "MinValue", "MaxValue", "WarnMinValue", "WarnMaxValue", "Levels",
)

MRI_SUFFIX_REGEX = re.compile(
    r"_(T1w|T2w|T2star|FLAIR|PD|PDw|T1map|T2map|bold|dwi|magnitude1|magnitude2|phasediff|fieldmap|epi|sbref)$"
)

# File extensions that need special handling
COMPOUND_EXTS = (".nii.gz", ".tsv.gz", ".edf.gz")

# Columns that once broke the 1.1.0 privacy rules; now a WARNING (they can identify a session).
ENV_FORBIDDEN_COLUMNS = {
    "date",
    "datetime",
    "timestamp",
    "acquisition_datetime",
    "acquisition_time",
    "acquisition_date",
    "latitude",
    "longitude",
    "lat",
    "lon",
    "location",
    "location_label",
    "source_weather",
    "source_air_quality",
    "source_pollen",
}

ENV_RETIRED_MESSAGE = (
    "environment format 1.1.0 is retired; re-create it with: python prism_tools.py environment convert ..."
)


SURVEY_STUB_MESSAGE = (
    "texts missing: this survey is a stub (Study.ItemTextsIncluded is false); "
    "fill in your own licensed copy of the item texts"
)


def is_survey_stub(sidecar_data: dict) -> bool:
    """A survey template without item texts (see docs/specs/instrument-ids.md)."""
    study = sidecar_data.get("Study")
    return isinstance(study, dict) and study.get("ItemTextsIncluded") is False


def is_retired_environment_sidecar(sidecar_data: dict) -> bool:
    """A 1.1.0 environment sidecar: a Privacy or Columns block, or Metadata.SchemaVersion 1.x."""
    version = (sidecar_data.get("Metadata") or {}).get("SchemaVersion")
    return (
        "Privacy" in sidecar_data
        or "Columns" in sidecar_data
        or (isinstance(version, str) and version.startswith("1."))
    )


def _environment_forbidden_columns(fieldnames, file_name: str) -> list:
    """WARNING for columns that can identify when or where a session took place."""
    found = sorted({str(c).strip().lower() for c in fieldnames if c} & ENV_FORBIDDEN_COLUMNS)
    if not found:
        return []
    return [(
        "WARNING",
        f"{file_name}: column(s) that can identify the time or place of a session: {', '.join(found)}. "
        "Check that the dataset may carry them before sharing it.",
    )]


def split_compound_ext(filename):
    """Return (stem, ext) and handle compound extensions like .nii.gz."""
    if any(filename.endswith(ext) for ext in COMPOUND_EXTS):
        for ext in COMPOUND_EXTS:
            if filename.endswith(ext):
                stem = filename[: -len(ext)]
                return stem, ext
    base, ext = os.path.splitext(filename)
    return base, ext


def derive_sidecar_path(file_path):
    """Derive the JSON sidecar path for a data file."""
    file_path = normalize_path(file_path)
    dirname = os.path.dirname(file_path)
    fname = os.path.basename(file_path)
    stem, _ext = split_compound_ext(fname)
    return safe_path_join(dirname, f"{stem}.json")


def _extract_entity_value(stem, key):
    # Capture the value up to the next underscore (BIDS entity separator) or end
    # of string.  Values may contain hyphens (e.g., task-bfi-s).
    match = re.search(rf"_{key}-([^_]+)", stem)
    if match:
        return match.group(1)
    return None


def _resolve_survey_variant(file_path: str, sidecar_data: dict | None) -> str | None:
    """Resolve variant from filename acq entity or sidecar Study.Version."""
    stem = Path(file_path).stem.replace(".tsv", "").replace(".json", "")
    acq_value = _extract_entity_value(stem, "acq")
    if acq_value:
        return acq_value

    if isinstance(sidecar_data, dict):
        study = sidecar_data.get("Study", {})
        if isinstance(study, dict):
            version = study.get("Version")
            if version:
                return str(version)
    return None


def _value_candidates(base_value: str | None, acq_value: str | None) -> list[str]:
    """Return name-lookup candidates for base_value, acq-qualified variant first."""
    if not base_value:
        return []
    candidates = []
    if acq_value:
        candidates.append(f"{base_value}_acq-{acq_value}")
    candidates.append(base_value)
    return candidates


def _dir_contains(directory, name, dir_cache=None):
    """Existence probe that costs one listdir per directory, not one stat per name.

    Sidecar resolution probes the same handful of directories with dozens of
    candidate filenames per data file. On a network share each stat is a round
    trip, so a whole-directory listing (cached for the run) is dramatically
    cheaper. With no cache this falls back to a plain stat.
    """
    if dir_cache is None:
        return os.path.exists(safe_path_join(directory, name))
    key = normalize_path(directory)
    names = dir_cache.get(key)
    if names is None:
        try:
            names = frozenset(os.listdir(directory))
        except OSError:
            names = frozenset()
        dir_cache[key] = names
    return name in names


def resolve_sidecar_path(file_path, root_dir, library_path=None, dir_cache=None):
    """Return best-matching sidecar path, supporting dataset-level survey sidecars."""
    candidate = derive_sidecar_path(file_path)
    if _dir_contains(
        os.path.dirname(candidate), os.path.basename(candidate), dir_cache
    ):
        return candidate

    stem, _ext = split_compound_ext(os.path.basename(file_path))
    suffix = ""
    if "_" in stem:
        suffix = stem.split("_")[-1]

    survey_value = _extract_entity_value(stem, "survey")
    biometrics_value = _extract_entity_value(stem, "biometrics")
    biosample_value = _extract_entity_value(stem, "biosample")
    task_value = _extract_entity_value(stem, "task")
    acq_value = _extract_entity_value(stem, "acq")

    label_candidates = []
    for survey_candidate in _value_candidates(survey_value, acq_value):
        label_candidates.append(("survey", survey_candidate))
    for biometrics_candidate in _value_candidates(biometrics_value, acq_value):
        label_candidates.append(("biometrics", biometrics_candidate))
    for biosample_candidate in _value_candidates(biosample_value, acq_value):
        label_candidates.append(("biosample", biosample_candidate))
    if task_value:
        for task_candidate in _value_candidates(task_value, acq_value):
            label_candidates.append(("task", task_candidate))
        if not survey_value and not biometrics_value:
            for task_candidate in _value_candidates(task_value, acq_value):
                label_candidates.append(("survey", task_candidate))
                label_candidates.append(("biometrics", task_candidate))

    search_dirs = [
        root_dir,
        safe_path_join(root_dir, "surveys"),
        safe_path_join(root_dir, "biometrics"),
        safe_path_join(root_dir, "biosample"),
    ]

    # Add library paths if provided
    if library_path:
        library_root = Path(library_path)
        search_dirs.append(str(library_root))
        search_dirs.append(str(library_root / "survey"))
        search_dirs.append(str(library_root / "biometrics"))
        search_dirs.append(str(library_root / "biosample"))

    for prefix, value in label_candidates:
        base_name = f"{prefix}-{value}"
        suffix_part = f"_{suffix}" if suffix and suffix != base_name else ""
        file_name = f"{base_name}{suffix_part}.json"
        for directory in search_dirs:
            if not directory:
                continue
            if _dir_contains(directory, file_name, dir_cache):
                return safe_path_join(directory, file_name)

    return candidate


def _deep_merge(base: object, override: object) -> object:
    """
    Deep merge two values. Override values take precedence.

    For nested dicts, recursively merge; for anything else, override replaces
    base outright. This implements BIDS inheritance where subject-level
    values override root-level values.
    """
    if isinstance(base, dict) and isinstance(override, dict):
        result = dict(base)
        for key, value in override.items():
            if key in result:
                result[key] = _deep_merge(result[key], value)
            else:
                result[key] = value
        return result
    return override


def _find_inherited_root_sidecar(
    file_path: str, root_dir: str, dir_cache=None
) -> str | None:
    """Find a dataset-level sidecar that can provide inherited defaults.

    Supports task-based and legacy survey/biometrics naming conventions so
    root-level metadata can be merged with subject-level overrides.
    """
    file_path = normalize_path(file_path)
    fname = os.path.basename(file_path)
    stem, _ext = split_compound_ext(fname)

    suffix = ""
    if "_" in stem:
        suffix = stem.split("_")[-1]
    if not suffix:
        return None

    survey_value = _extract_entity_value(stem, "survey")
    biometrics_value = _extract_entity_value(stem, "biometrics")
    biosample_value = _extract_entity_value(stem, "biosample")
    task_value = _extract_entity_value(stem, "task")
    acq_value = _extract_entity_value(stem, "acq")
    path_parts = set(Path(file_path).parts)
    is_physio_context = bool(path_parts.intersection({"physio"}))

    candidate_names = []
    for survey_candidate in _value_candidates(survey_value, acq_value):
        candidate_names.append(f"survey-{survey_candidate}_{suffix}.json")
    for biometrics_candidate in _value_candidates(biometrics_value, acq_value):
        candidate_names.append(f"biometrics-{biometrics_candidate}_{suffix}.json")
    for biosample_candidate in _value_candidates(biosample_value, acq_value):
        candidate_names.append(f"biosample-{biosample_candidate}_{suffix}.json")
    if task_value:
        for task_candidate in _value_candidates(task_value, acq_value):
            candidate_names.append(f"task-{task_candidate}_{suffix}.json")

        # Legacy physio compatibility: files named like *_task-rest_ecg.edf should
        # be allowed to inherit canonical root sidecars like
        # task-rest_recording-ecg_physio.json during migration.
        # (a deliberate subset, not "all modalities": the suffixes that have their own template names)
        if is_physio_context and suffix not in {"physio", "survey", "biometrics"}:
            for task_candidate in _value_candidates(task_value, acq_value):
                candidate_names.append(
                    f"task-{task_candidate}_recording-{suffix}_physio.json"
                )

        # Backward-compatible fallback: some datasets use survey-/biometrics-
        # naming with task labels.
        for task_candidate in _value_candidates(task_value, acq_value):
            candidate_names.append(f"survey-{task_candidate}_{suffix}.json")
            candidate_names.append(f"biometrics-{task_candidate}_{suffix}.json")

    # Also support inherited sidecars that keep additional entities (for example
    # task-rest_recording-ecg_physio.json) while omitting subject/session.
    parts = stem.split("_") if stem else []
    non_subject_session_parts = [
        part
        for part in parts
        if not part.startswith("sub-")
        and not part.startswith("ses-")
        and not part.startswith("run-")
    ]
    if non_subject_session_parts:
        candidate_names.append(f"{'_'.join(non_subject_session_parts)}.json")

    # De-duplicate while preserving order for deterministic lookup.
    seen_names = set()
    deduped_candidate_names = []
    for name in candidate_names:
        if name in seen_names:
            continue
        seen_names.add(name)
        deduped_candidate_names.append(name)
    candidate_names = deduped_candidate_names

    # BIDS inheritance: search from file directory up to dataset root, so
    # nearest matching ancestor metadata takes precedence.
    root_abs = os.path.abspath(root_dir)
    search_dirs = []
    current_dir = os.path.dirname(os.path.abspath(file_path))
    while True:
        search_dirs.append(current_dir)
        if current_dir == root_abs:
            break
        parent = os.path.dirname(current_dir)
        if parent == current_dir or not parent.startswith(root_abs):
            break
        current_dir = parent

    # Keep historical fixed locations for backward compatibility.
    search_dirs.extend(
        [
            root_abs,
            safe_path_join(root_abs, "surveys"),
            safe_path_join(root_abs, "biometrics"),
            safe_path_join(root_abs, "physio"),
        ]
    )

    seen_dirs = set()
    deduped_search_dirs = []
    for directory in search_dirs:
        if not directory or directory in seen_dirs:
            continue
        seen_dirs.add(directory)
        deduped_search_dirs.append(directory)
    search_dirs = deduped_search_dirs

    for directory in search_dirs:
        if not directory:
            continue
        for candidate_name in candidate_names:
            if _dir_contains(directory, candidate_name, dir_cache):
                return safe_path_join(directory, candidate_name)

    return None


_EMPTY_SIDECAR = "empty sidecar"


def _reject_json_constant(name: str):
    """json accepts NaN/Infinity; they are not JSON (the BIDS validator rejects them too)."""
    raise json.JSONDecodeError(f"{name} is not valid JSON", name, 0)


def _strict_loads(content: str):
    return json.loads(content, parse_constant=_reject_json_constant)


def _default_load_sidecar_json(sidecar_path: str | None) -> dict | None:
    """Uncached read+parse of a sidecar JSON file; None if absent or unparseable."""
    if not sidecar_path or not os.path.exists(sidecar_path):
        return None
    try:
        content = CrossPlatformFile.read_text(sidecar_path)
        return _strict_loads(content)
    except (json.JSONDecodeError, Exception):
        return None


def _resolve_inherited_sidecar_core(
    file_path: str,
    root_dir: str,
    library_path: str | None,
    load_json: Callable[[str | None], "dict | None"],
    resolve_library_sidecar_path: Callable[[], "str | None"] | None = None,
    dir_cache=None,
) -> tuple[dict | None, str | None]:
    """
    Build inherited sidecar content following BIDS inheritance principle.

    Resolution order:
    1. Root-level sidecar (task-{name}_{suffix}.json at dataset root) - provides defaults
    2. Subject-level sidecar (alongside the data file) - overrides root-level
    3. Library sidecar (from global library) - fallback if no local sidecars

    The subject-level sidecar is OPTIONAL. If only root-level exists, it's used.
    If both exist, they are deep-merged with subject-level values taking precedence.

    `load_json` is injected so callers can choose whether reads are cached
    (DatasetValidator, across a whole validation run) or not (one-off callers
    like the fixer). `resolve_library_sidecar_path`, if given, replaces the
    default (uncached) library sidecar path lookup with a cached one.

    Returns:
        Tuple of (merged_sidecar_data, primary_sidecar_path)
        - merged_sidecar_data: The merged sidecar content (or None if not found)
        - primary_sidecar_path: Path to report errors against (subject-level if exists, else root)
    """
    subject_sidecar_path = derive_sidecar_path(file_path)
    root_sidecar_path = _find_inherited_root_sidecar(file_path, root_dir, dir_cache)

    root_data = load_json(root_sidecar_path)
    subject_data = load_json(subject_sidecar_path)

    # Merge according to BIDS inheritance
    if root_data and subject_data:
        # Both exist: merge (subject overrides root)
        merged = _deep_merge(root_data, subject_data)
        assert isinstance(merged, dict)
        return merged, subject_sidecar_path
    elif subject_data:
        # Only subject-level exists
        return subject_data, subject_sidecar_path
    elif root_data:
        # Only root-level exists (subject-level is optional)
        return root_data, root_sidecar_path

    # Neither exists locally - try library fallback via existing resolution
    if resolve_library_sidecar_path is not None:
        library_sidecar = resolve_library_sidecar_path()
    else:
        library_sidecar = resolve_sidecar_path(
            file_path, root_dir, library_path, dir_cache
        )
    library_data = load_json(library_sidecar)
    if library_data:
        return library_data, library_sidecar

    return None, None


def resolve_inherited_sidecar(
    file_path: str, root_dir: str, library_path: str | None = None
) -> tuple[dict | None, str | None]:
    """One-off (uncached) BIDS-inheritance sidecar resolution.

    See `_resolve_inherited_sidecar_core` for the resolution algorithm. For
    validation runs that resolve many files against a shared dataset, use
    `DatasetValidator._resolve_inherited_sidecar_cached` instead so repeated
    reads of the same root-level sidecar are not re-parsed per file.
    """
    return _resolve_inherited_sidecar_core(
        file_path, root_dir, library_path, _default_load_sidecar_json
    )


class UnofficialColumn(str):
    """A column no official term names; group_unofficial_columns turns all of a run into one note."""

    def __new__(cls, message, column, similar, example, root_dir):
        note = super().__new__(cls, message)
        note.label, note.example, note.root_dir = f"{column}{similar}", example, root_dir
        return note


def group_unofficial_columns(issues: list) -> list:
    """One optional note for all unofficial columns, with one example command each, instead of one per column."""
    found = [i[1] for i in issues if isinstance(i[1], UnofficialColumn)]
    if not found:
        return issues
    labels = sorted(dict.fromkeys(c.label for c in found))
    first = found[0]
    head = "1 column is not an official term" if len(labels) == 1 else f"{len(labels)} columns are not official terms"
    note = (
        f"{head}: {', '.join(labels)}. This is optional. To use one in this project (Studio: Propose changes): "
        f'python prism_tools.py spec local add-term --project "{first.root_dir}" {first.example}; '
        f"to share it with the PRISM community: python prism_tools.py terms propose {first.example} (add --open to send it)."
    )
    return [i for i in issues if not isinstance(i[1], UnofficialColumn)] + [("INFO", note)]


class DatasetValidator:
    """Main dataset validation class"""

    def __init__(self, schemas=None, library_path=None):
        self.schemas = schemas or {}
        self.library_path = library_path
        self._sidecar_path_cache = {}
        self._inherited_sidecar_cache = {}
        self._sidecar_json_cache = {}
        self._sidecar_json_error_cache = {}
        self._original_name_cache = {}
        self._biosample_warned = set()
        # a run's schemas never change: prepare each (modality, profile) once, not once per data file
        self._profile_schemas = {}
        self._schema_validators = {}
        self._schema_results = {}  # many data files carry the same sidecar content
        self._terms_checked = set()
        self._registries = current_specification().terms  # one registry per term modality
        # One directory listing per directory for the whole run, replacing tens
        # of thousands of per-candidate stat() calls on network shares.
        self._dir_cache = {}

    def _sidecar_cache_key(self, file_path: str, root_dir: str) -> tuple:
        """Build a stable cache key for sidecar resolution within one run."""
        normalized_library = (
            normalize_path(self.library_path) if self.library_path else None
        )
        return (
            normalize_path(file_path),
            os.path.abspath(root_dir),
            normalized_library,
        )

    def _resolve_sidecar_path_cached(self, file_path: str, root_dir: str) -> str:
        """Resolve sidecar path once per file/root combination."""
        cache_key = self._sidecar_cache_key(file_path, root_dir)
        cached_path = self._sidecar_path_cache.get(cache_key)
        if cached_path is not None:
            return cached_path

        resolved_path = resolve_sidecar_path(
            file_path, root_dir, self.library_path, self._dir_cache
        )
        self._sidecar_path_cache[cache_key] = resolved_path
        return resolved_path

    def _load_sidecar_json_cached(self, sidecar_path: str | None):
        """Read and parse a sidecar JSON file at most once per validation run."""
        if not sidecar_path:
            return None

        # Check the cache before touching the filesystem: a shared root-level
        # sidecar is resolved once per data file, and the existence stat alone
        # is a round trip on a remote share.
        normalized_path = normalize_path(sidecar_path)
        if normalized_path in self._sidecar_json_cache:
            return self._sidecar_json_cache[normalized_path]

        if not _dir_contains(
            os.path.dirname(sidecar_path),
            os.path.basename(sidecar_path),
            self._dir_cache,
        ):
            return None

        parsed = None
        try:
            content = CrossPlatformFile.read_text(sidecar_path)
            if not content.strip():
                self._sidecar_json_error_cache[normalized_path] = _EMPTY_SIDECAR
                self._sidecar_json_cache[normalized_path] = None
                return None
            parsed = _strict_loads(content)
        except json.JSONDecodeError as e:
            # Record the parse failure distinctly from "file not found" so
            # validate_sidecar() can report a precise error instead of
            # masking it as a missing sidecar.
            self._sidecar_json_error_cache[normalized_path] = str(e)
            parsed = None
        except Exception:
            parsed = None

        self._sidecar_json_cache[normalized_path] = parsed
        return parsed

    def _sidecar_json_error(self, sidecar_path: str | None) -> str | None:
        """Return the recorded JSON parse error for a sidecar path, if any."""
        if not sidecar_path:
            return None
        return self._sidecar_json_error_cache.get(normalize_path(sidecar_path))

    def _resolve_inherited_sidecar_cached(
        self, file_path: str, root_dir: str
    ) -> tuple[dict | None, str | None]:
        """Resolve inherited sidecars once per file/root combination.

        Delegates the actual BIDS-inheritance algorithm to
        `_resolve_inherited_sidecar_core`, injecting this validator's
        per-run JSON/path caches so repeated reads of a shared root-level
        sidecar across many files only hit disk once.
        """
        cache_key = self._sidecar_cache_key(file_path, root_dir)
        cached_result = self._inherited_sidecar_cache.get(cache_key)
        if cached_result is not None:
            return cached_result

        result = _resolve_inherited_sidecar_core(
            file_path,
            root_dir,
            self.library_path,
            load_json=self._load_sidecar_json_cached,
            resolve_library_sidecar_path=lambda: self._resolve_sidecar_path_cached(
                file_path, root_dir
            ),
            dir_cache=self._dir_cache,
        )

        self._inherited_sidecar_cache[cache_key] = result
        return result

    def get_sidecar_original_name(self, file_path: str, root_dir: str):
        """Return Study.OriginalName from the effective sidecar, if present."""
        cache_key = self._sidecar_cache_key(file_path, root_dir)
        if cache_key in self._original_name_cache:
            return self._original_name_cache[cache_key]

        sidecar_data, _sidecar_path = self._resolve_inherited_sidecar_cached(
            file_path, root_dir
        )
        original_name = None
        if isinstance(sidecar_data, dict):
            study = sidecar_data.get("Study")
            if isinstance(study, dict):
                original_name = study.get("OriginalName")

        self._original_name_cache[cache_key] = original_name
        return original_name

    def _is_official_template_path(self, sidecar_path: str | None) -> bool:
        """Return True when sidecar path points to an official template library."""
        if not sidecar_path:
            return False
        normalized = normalize_path(sidecar_path).lower()
        return "/official/" in normalized or normalized.endswith("/official")

    def _schema_for_sidecar(self, modality: str, sidecar_path: str | None):
        """Return effective schema for a sidecar by validation profile."""
        schema = self.schemas.get(modality)
        if not schema:
            return None

        profile = (
            "official" if self._is_official_template_path(sidecar_path) else "project"
        )
        key = (modality, profile)
        if key not in self._profile_schemas:
            self._profile_schemas[key] = apply_schema_validation_profile(schema, profile=profile)
        return self._profile_schemas[key]

    def _validate_against(self, instance, schema) -> None:
        """`jsonschema.validate()`, once per schema and sidecar content instead of once per data file."""
        key = (id(schema), json.dumps(instance))  # the schema lives in _profile_schemas
        if key not in self._schema_results:
            compiled = self._schema_validators.get(id(schema))
            if compiled is None:
                cls = validator_for(schema)
                cls.check_schema(schema)
                compiled = self._schema_validators[id(schema)] = cls(schema)
            self._schema_results[key] = best_match(compiled.iter_errors(instance))
        if self._schema_results[key] is not None:
            raise self._schema_results[key]

    @staticmethod
    def _enum_addition_hint(modality: str, error, root_dir: str) -> str:
        """For a value outside an enum that a project may extend, the exact command that adds it to the project."""
        field = ".".join(str(p) for p in error.path)
        if modality != "biosample" or error.validator != "enum" or not isinstance(error.instance, str):
            return ""
        if not 1 <= len(error.path) <= 2 or field not in current_specification().patchable_fields(modality):
            return ""
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", error.instance):
            return ""
        return (
            f'. If this is a real addition, add it to this project: python prism_tools.py spec local add-values '
            f'--project "{root_dir}" --field {field} --value {error.instance}'
        )

    @staticmethod
    def _outdated_pin_hint(modality: str, root_dir: str) -> str:
        """An error against an older pinned schema may be fixed by the current one: say so."""
        pinned = read_pins(root_dir)[0].get(modality)
        if not pinned or pinned == current_version(modality):
            return ""
        return (
            f". This project uses {modality} schema {pinned}; {current_version(modality)} may allow it: "
            f'python prism_tools.py modality-version update "{root_dir}" {modality}'
        )

    def _build_effective_defs(self, sidecar_data: dict, modality: str, term_levels: set | None = None) -> dict:
        """Resolve AliasOf and Aliases in sidecar data to build a flat definition table.

        Columns whose Levels come from a registry term (not the sidecar) are added to `term_levels`.
        """
        effective_defs = {}
        # First pass: identify canonical items and their direct aliases
        for k, v in sidecar_data.items():
            if not isinstance(v, dict):
                continue
            effective_defs[k] = v
            if "Aliases" in v and isinstance(v["Aliases"], list):
                for alias in v["Aliases"]:
                    # If the alias column doesn't have its own explicit definition,
                    # point it to this canonical parent.
                    if alias not in sidecar_data:
                        effective_defs[alias] = v

        # Second pass: resolve explicit AliasOf pointers
        for k, v in sidecar_data.items():
            if isinstance(v, dict) and "AliasOf" in v:
                target = v["AliasOf"]
                if target in sidecar_data:
                    effective_defs[k] = sidecar_data[target]

        # Third pass: columns naming a registry term inherit its definition
        # (the column's own values win). Name matches only suggest, see
        # _check_terms.
        registry = current_specification().registry_for(modality, self._registries)
        specimen = context_value(sidecar_data, modality)
        for k, v in sidecar_data.items():
            if isinstance(v, dict) and isinstance(v.get("Term"), str) and v["Term"]:
                res = resolve_column(registry, k, v, specimen)
                if res.kind in ("term", "deprecated") and res.term:
                    # a count of hours is not a value of the term: it takes no unit, type or range from it
                    inherited = {} if v.get("Statistic") == "count" else {f: res.term[f] for f in TERM_INHERITED_FIELDS if f in res.term}
                    # the column's own values win, but null/"" must not switch an inherited check off
                    own = {f: x for f, x in v.items() if x not in (None, "")}
                    merged = {**inherited, **own}
                    names = [k] + [a for a in v.get("Aliases") or [] if isinstance(a, str) and a not in sidecar_data]
                    for name in names:
                        effective_defs[name] = merged
                    if term_levels is not None and "Levels" in inherited and "Levels" not in own:
                        term_levels.update(names)
        return effective_defs

    def _check_empty_levels_labels(self, col_name: str, col_def: dict, file_name: str) -> list:
        """Warn when Levels contain empty labels (e.g. '2': '')."""
        levels = col_def.get("Levels")
        if not isinstance(levels, dict) or not levels or is_end_anchored(levels):
            return []

        issues = []
        for level_key, level_label in levels.items():
            if is_blank_label(level_label):
                issues.append(
                    (
                        "WARNING",
                        f"{file_name}: Column '{col_name}' has empty Levels label for key '{level_key}'. "
                        "Define a non-empty label to keep value meanings explicit in outputs.",
                    )
                )
        return issues

    def _check_allowed_values(
        self, value: str, col_name: str, col_def: dict, file_name: str, row_idx: int, severity: str = "ERROR"
    ) -> list:
        """Checks if a value is within the allowed values or levels (WARNING for Levels a term supplies)."""
        allowed = get_allowed_values(col_def)
        if not allowed or value in allowed:
            return []

        # Try numeric normalization (e.g., "7.0" -> "7")
        try:
            f_val = float(value)
            if f_val.is_integer() and str(int(f_val)) in allowed:
                return []
        except (ValueError, TypeError):
            pass

        return [
            (
                severity,
                f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not in allowed values: {allowed}",
            )
        ]

    def _check_data_type(
        self, value: str, col_name: str, col_def: dict, file_name: str, row_idx: int
    ) -> list:
        """Checks if a value matches the expected DataType (integer, float, date)."""
        issues = []
        dtype = col_def.get("DataType")

        # Check Units="date" if DataType is missing
        if not dtype and (col_def.get("Unit") or col_def.get("Units")) == "date":
            dtype = "date"

        if not dtype:
            unit = str(col_def.get("Units") or col_def.get("Unit") or "").strip().lower()
            measured = unit not in {"", "n/a", "text", "string", "date", "time", "datetime"} and not (col_def.get("Levels") or col_def.get("AllowedValues"))
            if measured and ":" not in value:  # "01:30" is a duration, not a typo
                try:
                    float(value)
                except ValueError:
                    return [
                        (
                            "WARNING",
                            f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not a number, "
                            f"although the item has the unit '{unit}'",
                        )
                    ]
            return []

        if dtype == "integer":
            try:
                # Support both periods and commas as decimal separators (EU locales use commas)
                if not float(value.replace(",", ".")).is_integer():
                    issues.append(
                        (
                            "ERROR",
                            f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not a valid integer",
                        )
                    )
            except ValueError:
                issues.append(
                    (
                        "ERROR",
                        f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not a valid integer",
                    )
                )
        elif dtype == "float":
            try:
                # Support both periods and commas as decimal separators (EU locales use commas)
                float(value.replace(",", "."))
            except ValueError:
                issues.append(
                    (
                        "ERROR",
                        f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not a valid float",
                    )
                )
        elif dtype == "date":
            formats = ["%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"]
            valid_date, date_val = False, None
            for fmt in formats:
                try:
                    date_val = datetime.strptime(value, fmt)
                    valid_date = True
                    break
                except ValueError:
                    continue

            if valid_date:
                if date_val is not None and date_val > datetime.now():
                    issues.append(
                        (
                            "WARNING",
                            f"{file_name} line {row_idx}: Date '{value}' for '{col_name}' is in the future",
                        )
                    )
                if date_val is not None and date_val.year < 1900:
                    issues.append(
                        (
                            "WARNING",
                            f"{file_name} line {row_idx}: Date '{value}' for '{col_name}' is before 1900",
                        )
                    )
            else:
                issues.append(
                    (
                        "ERROR",
                        f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not a valid date (YYYY-MM-DD [HH:MM[:SS]])",
                    )
                )
        return issues

    def _check_numeric_range(
        self, value: str, col_name: str, col_def: dict, file_name: str, row_idx: int
    ) -> list:
        """Checks if a numeric value is within Min/Max or WarnMin/Max ranges."""
        range_keys = ["MinValue", "MaxValue", "WarnMinValue", "WarnMaxValue"]
        if not any(col_def.get(k) not in [None, ""] for k in range_keys):
            return []

        issues = []
        try:
            # Support both periods and commas as decimal separators (EU locales use commas)
            num_val = float(value.replace(",", "."))
            # Mandatory bounds (ERROR)
            for key, op, msg in [
                ("MinValue", lambda a, b: a < b, "less than MinValue"),
                ("MaxValue", lambda a, b: a > b, "greater than MaxValue"),
            ]:
                limit = col_def.get(key)
                if limit is not None and limit != "":
                    limit_num = float(limit)
                    if op(num_val, limit_num):
                        issues.append(
                            (
                                "ERROR",
                                f"{file_name} line {row_idx}: Value {num_val} for '{col_name}' is {msg} {limit}",
                            )
                        )

            # Warning bounds (WARNING)
            for key, op, msg in [
                ("WarnMinValue", lambda a, b: a < b, "less than WarnMinValue"),
                ("WarnMaxValue", lambda a, b: a > b, "greater than WarnMaxValue"),
            ]:
                limit = col_def.get(key)
                if limit is not None and limit != "":
                    limit_num = float(limit)
                    if op(num_val, limit_num):
                        issues.append(
                            (
                                "WARNING",
                                f"{file_name} line {row_idx}: Value {num_val} for '{col_name}' is {msg} {limit}",
                            )
                        )
        except ValueError:
            issues.append(
                (
                    "ERROR",
                    f"{file_name} line {row_idx}: Value '{value}' for '{col_name}' is not numeric but has numeric constraints",
                )
            )
        return issues

    def _extract_bids_entities(
        self, file_path: str
    ) -> tuple[str, str | None, str | None]:
        """Extract (task_name, session, run) from a BIDS-style file path.

        Returns empty string for task_name if the entity is not found.
        """
        stem = Path(file_path).stem.replace(".tsv", "").replace(".json", "")
        parts = stem.split("_")
        task_name = ""
        session = None
        run = None
        for part in parts:
            if part.startswith("task-"):
                task_name = part[len("task-") :]
            elif part.startswith("ses-"):
                session = part
            elif part.startswith("run-"):
                run = part
        # Also check directory parts for session
        if session is None:
            for p in Path(file_path).parts:
                if p.startswith("ses-"):
                    session = p
                    break
        return task_name, session, run

    def _apply_variant_col_def(
        self, col_def: dict, resolved_version: str | None
    ) -> dict:
        """Return a col_def with VariantScales overrides applied for resolved_version.

        If resolved_version is None or the item has no VariantScales, returns col_def unchanged.
        """
        if not resolved_version:
            return col_def
        variant_scales = col_def.get("VariantScales")
        if not isinstance(variant_scales, list):
            return col_def
        for entry in variant_scales:
            if isinstance(entry, dict) and entry.get("VariantID") == resolved_version:
                # Merge: variant entry overrides top-level for scale/range keys
                merged = dict(col_def)
                for key in (
                    "ScaleType",
                    "DataType",
                    "MinValue",
                    "MaxValue",
                    "WarnMinValue",
                    "WarnMaxValue",
                    "AllowedValues",
                    "Levels",
                    "Unit",
                ):
                    if key in entry and entry[key] is not None:
                        merged[key] = entry[key]
                return merged
        return col_def

    def validate_data_content(self, file_path, modality, root_dir):
        """Validate data content against constraints in sidecar (with BIDS inheritance)"""
        issues = []

        # Only validate content for tabular data modalities
        if modality not in current_specification().described_columns:
            return issues

        # Use BIDS inheritance to resolve sidecar (root-level + subject-level merged)
        sidecar_data, sidecar_path = self._resolve_inherited_sidecar_cached(
            file_path, root_dir
        )

        if sidecar_data is None or (modality == "environment" and is_retired_environment_sidecar(sidecar_data)):
            # Missing or retired sidecar is already reported by validate_sidecar
            return issues

        try:
            # Check for empty file
            if os.path.getsize(file_path) == 0:
                return [
                    (
                        "ERROR",
                        f"File {os.path.basename(file_path)} is empty. If data is missing, please delete the file.",
                    )
                ]

            # sidecar_data is already loaded and merged by resolve_inherited_sidecar

            # Build flat lookup table for validation, resolving AliasOf and Aliases
            term_levels: set[str] = set()
            effective_defs = self._build_effective_defs(sidecar_data, modality, term_levels)

            # Metadata quality checks: warn when Levels contain empty labels.
            file_name = os.path.basename(file_path)
            is_stub = modality == "survey" and is_survey_stub(sidecar_data)
            for col_name, col_def in effective_defs.items():
                if isinstance(col_def, dict) and not is_stub:
                    issues.extend(
                        self._check_empty_levels_labels(col_name, col_def, file_name)
                    )

            # Resolve survey variant for this file (multi-version support)
            resolved_version: str | None = None
            excluded_columns: set[str] = set()
            if modality == "survey":
                resolved_version = _resolve_survey_variant(file_path, sidecar_data)
                if resolved_version:
                    # Identify items not applicable to this variant
                    for col, cdef in effective_defs.items():
                        applicable = cdef.get("ApplicableVersions")
                        if (
                            isinstance(applicable, list)
                            and applicable
                            and resolved_version not in applicable
                        ):
                            excluded_columns.add(col)

            # Read TSV file
            opener = gzip.open if file_path.endswith(".gz") else open
            with opener(file_path, "rt", newline="", encoding="utf-8-sig") as tsvfile:
                reader = csv.DictReader(tsvfile, delimiter="\t")

                if not reader.fieldnames:
                    return [
                        (
                            "ERROR",
                            f"File {file_name} is not a valid TSV (no header found).",
                        )
                    ]

                repeated = sorted({c for c in reader.fieldnames if reader.fieldnames.count(c) > 1})
                if repeated:
                    issues.append(
                        (
                            "ERROR",
                            f"{file_name}: column {', '.join(map(repr, repeated))} appears more than once; "
                            "only one of its values can be read. Rename or remove the copy.",
                        )
                    )

                if modality == "environment":
                    issues.extend(_environment_forbidden_columns(reader.fieldnames, file_name))

                undescribed = [c for c in reader.fieldnames if c not in effective_defs]
                if undescribed:
                    shown = ", ".join(repr(c) for c in undescribed[:8])
                    more = f" (+{len(undescribed) - 8} more)" if len(undescribed) > 8 else ""
                    issues.append(
                        (
                            "WARNING",
                            f"{file_name}: column(s) not described in the sidecar: {shown}{more}. "
                            "Check the column names (a trailing space or the wrong separator hides items) "
                            "or add them to the sidecar.",
                        )
                    )

                row_count = 0
                for row_idx, row in enumerate(
                    reader, start=2
                ):  # start=2 for 1-based line number (header is 1)
                    row_count += 1

                    extra_cells = len(row.get(None) or [])
                    missing_cells = sum(1 for f in reader.fieldnames if row.get(f) is None)
                    if extra_cells or missing_cells:
                        cells = len(reader.fieldnames) - missing_cells + extra_cells
                        issues.append(
                            (
                                "ERROR",
                                f"{file_name} line {row_idx}: row has {cells} cells but the header has "
                                f"{len(reader.fieldnames)}.",
                            )
                        )
                        continue

                    # Check for completely empty row (all values are empty strings)
                    if all(v is None or v.strip() == "" for v in row.values()):
                        issues.append(
                            (
                                "WARNING",
                                f"{file_name} line {row_idx}: Row contains only empty values. Use 'n/a' for missing data, or delete the file if no data exists.",
                            )
                        )
                        continue

                    for col_name, value in row.items():
                        if col_name in effective_defs:
                            col_def = effective_defs[col_name]

                            # Warn if column should not appear in this variant
                            if col_name in excluded_columns:
                                issues.append(
                                    (
                                        "WARNING",
                                        f"{file_name} line {row_idx}: Column '{col_name}' is not in "
                                        f"ApplicableVersions for variant '{resolved_version}'. "
                                        "Check that the correct survey variant was administered.",
                                    )
                                )
                                continue

                            # Apply variant-specific scale overrides (VariantScales)
                            col_def = self._apply_variant_col_def(
                                col_def, resolved_version
                            )

                            # Skip empty values
                            if (
                                value is None
                                or value.strip() == ""
                                or value.lower() in ("n/a", "na")
                            ):
                                continue

                            # Censored assay results are valid raw data in
                            # numeric biosample columns; categorical columns
                            # (Levels/AllowedValues) still reject them.
                            if (
                                modality == "biosample"
                                and value in BIOSAMPLE_CENSORED_CODES
                                and not (
                                    col_def.get("Levels") or col_def.get("AllowedValues")
                                )
                            ):
                                continue

                            # Apply validation helpers
                            issues.extend(
                                self._check_allowed_values(
                                    value, col_name, col_def, file_name, row_idx,
                                    "WARNING" if col_name in term_levels else "ERROR",
                                )
                            )
                            issues.extend(
                                self._check_data_type(
                                    value, col_name, col_def, file_name, row_idx
                                )
                            )
                            issues.extend(
                                self._check_numeric_range(
                                    value, col_name, col_def, file_name, row_idx
                                )
                            )

                if row_count > 1 and modality == "survey":
                    issues.append(
                        (
                            "WARNING",
                            f"File {file_name} has {row_count} rows; a survey file holds one row per participant and session.",
                        )
                    )

                if row_count == 0:
                    issues.append(
                        (
                            "WARNING",
                            f"File {file_name} contains no data rows. If data is missing, please delete the file.",
                        )
                    )

        except Exception as e:
            issues.append(
                (
                    "ERROR",
                    f"Error validating content of {os.path.basename(file_path)}: {str(e)}",
                )
            )

        return issues

    def validate_filename(
        self,
        filename,
        modality,
        subject_id=None,
        session_id=None,
        file_path=None,
    ):
        """Validate filename against BIDS conventions and modality patterns"""
        spec = current_specification()
        issues = []

        if modality == "environment" and file_path:
            path_parts = Path(normalize_path(file_path)).parts
            has_subject = any(part.startswith("sub-") for part in path_parts)
            has_session = any(part.startswith("ses-") for part in path_parts)
            has_environment_dir = "environment" in path_parts
            if not (has_subject and has_session and has_environment_dir):
                issues.append(
                    (
                        "ERROR",
                        (
                            "Environment files must be stored under "
                            "sub-*/ses-*/environment/"
                        ),
                    )
                )

        # For standard BIDS modalities, skip detailed validation
        # The BIDS validator handles these properly
        if modality in spec.bids_modalities:
            # Only do basic subject/session consistency checks
            if subject_id and not filename.startswith(subject_id + "_"):
                issues.append(
                    (
                        "WARNING",
                        f"Filename {filename} does not start with subject ID {subject_id}",
                    )
                )
            if session_id:
                expected_prefix = f"{subject_id}_{session_id}_"
                if not filename.startswith(expected_prefix):
                    issues.append(
                        (
                            "WARNING",
                            f"Filename {filename} does not match session directory {session_id}",
                        )
                    )
            return issues  # Skip PRISM-specific validation for BIDS modalities

        # Cross-platform filename validation (PRISM modalities only)
        platform_issues = validate_filename_cross_platform(filename)
        for issue in platform_issues:
            issues.append(("WARNING", issue))

        base, ext = split_compound_ext(filename)
        pattern = re.compile(spec.modality_patterns.get(modality, r".*"))
        is_sidecar = filename.endswith(".json")

        # Check BIDS naming for PRISM files
        if not BIDS_REGEX.match(base):
            issues.append(("ERROR", f"Invalid BIDS filename format: {filename}"))

        rule = spec.rules.modalities.get(modality)
        if rule is not None and rule.allowed_entities is not None:
            has_task = any(t.startswith("task-") for t in base.split("_")[1:])
            is_physio_task = modality == "physio" and has_task
            for message in check_entities(base, rule.allowed_entities, spec.rules.entity_order):
                if is_physio_task and message.startswith("entity 'task' "):
                    message += (
                        " - task-bound physio belongs next to its task: "
                        "beh/, func/ or eeg/ (re-convert with destination beh/func/eeg "
                        "(BIDS .tsv.gz) using the Physio converter)"
                    )
                issues.append(("ERROR", f"{message}: {filename}"))

        # Check modality pattern (strict for modalities with describedColumns)
        if modality in spec.described_columns:
            if not pattern.match(filename):
                issues.append(
                    (
                        "ERROR",
                        f"Filename doesn't match expected pattern for modality '{modality}': {filename}",
                    )
                )
            elif modality == "biosample" and not _extract_entity_value(base, "biosample"):
                issues.append(
                    (
                        "ERROR",
                        f"Filename must contain biosample-<label> naming the assay panel "
                        f"(e.g. sub-01_biosample-inflammation_biosample.tsv): {filename}",
                    )
                )
        elif modality == "environment":
            if not is_sidecar and not pattern.match(filename):
                issues.append(
                    (
                        "ERROR",
                        f"Filename doesn't match expected pattern for modality '{modality}': {filename}",
                    )
                )
        elif modality in spec.prism_modalities:
            if not is_sidecar and not pattern.match(filename):
                issues.append(
                    (
                        "WARNING",
                        f"Filename doesn't match expected pattern for modality '{modality}': {filename}",
                    )
                )

        # Check subject consistency
        if subject_id:
            if not filename.startswith(subject_id + "_"):
                issues.append(
                    (
                        "ERROR",
                        f"Filename {filename} does not start with subject ID {subject_id}",
                    )
                )

        # Check session consistency
        if session_id:
            # Expecting sub-XX_ses-YY_...
            expected_prefix = f"{subject_id}_{session_id}_"
            if not filename.startswith(expected_prefix):
                issues.append(
                    (
                        "ERROR",
                        f"Filename {filename} does not match session directory {session_id}",
                    )
                )
        elif subject_id:
            # If no session directory, filename should not contain session entity
            # But we need to be careful not to match "ses-" if it appears elsewhere (unlikely in BIDS but possible)
            # BIDS session entity is always "_ses-<label>"
            if "_ses-" in filename:
                issues.append(
                    (
                        "ERROR",
                        f"Filename {filename} contains session entity but is not in a session directory",
                    )
                )

        return issues

    def _check_biosample_sidecar(self, sidecar_data, sidecar_path, file_path, root_dir) -> list:
        """Filename label must equal Study.BiosampleName; warn (once per sidecar) about missing recommended Technical fields."""
        issues = []
        study = sidecar_data.get("Study") or {}
        technical = sidecar_data.get("Technical") or {}

        stem, _ext = split_compound_ext(os.path.basename(file_path))
        file_label = _extract_entity_value(stem, "biosample")
        declared = study.get("BiosampleName")
        if file_label and declared and file_label != declared:
            issues.append(
                (
                    "ERROR",
                    f"{normalize_path(sidecar_path)}: Study.BiosampleName '{declared}' does not match "
                    f"the biosample-{file_label} label in {os.path.basename(file_path)}",
                )
            )

        key = normalize_path(sidecar_path)
        if key not in self._biosample_warned:
            self._biosample_warned.add(key)
            missing = [
                f for f in BIOSAMPLE_RECOMMENDED_TECHNICAL if technical.get(f) in (None, "")
            ]
            if missing:
                issues.append(
                    (
                        "WARNING",
                        f"{key}: recommended Technical fields missing: {', '.join(missing)}",
                    )
                )
        return issues

    def _check_terms(self, sidecar_data, key, file_path, root_dir, modality) -> list:
        """Relate each term column to the modality's term registry (spec severity table)."""
        issues = []
        registry = current_specification().registry_for(modality, self._registries)
        declaration = current_specification().term_modalities.get(modality, {})
        has_context = bool(declaration.get("contextField"))
        specimen = context_value(sidecar_data, modality)
        local_terms = current_specification().local_terms
        for col, col_def in term_columns(sidecar_data, modality):
            res = resolve_column(registry, col, col_def, specimen)
            ref = col_def.get("Term")
            term = res.term or {}
            if not declaration.get("unitsOptional") and isinstance(ref, str) and ref and not col_def.get("Units") and not term.get("Units") and not (
                res.kind == "term" and term.get("Levels")
            ):
                where = f" or has no definition for specimen {specimen!r}" if has_context else ""
                issues.append((
                    "ERROR",
                    f"{key}: {col}: Term {ref!r} is not in the term registry{where}, and the column has no Units",
                ))
                continue
            if not registry:
                continue  # nothing to compare against
            if res.kind in ("term", "deprecated") and res.term and res.term.get("TermID") in local_terms:
                tid = res.term["TermID"]
                issues.append((
                    "INFO",
                    f"{key}: {col}: uses the local term {tid} (not official yet; it applies to this project only). "
                    f'Share it: python prism_tools.py spec propose --project "{root_dir}" --term {tid} --modality {modality}',
                ))
            if res.kind == "term":
                term = res.term or {}
                declared, recommended = col_def.get("Units"), term.get("Units")
                if declared and recommended and declared != recommended and col_def.get("Statistic") != "count":
                    known = declared in (term.get("AlternativeUnits") or [])
                    issues.append((
                        "INFO",
                        f"{key}: {col}: unit {declared!r} differs from the recommended "
                        f"{recommended!r} of {term['TermID']}"
                        f"{' (a listed alternative)' if known else ''}",
                    ))
            elif res.kind in ("specimen_mismatch", "deprecated"):
                issues.append(("ERROR" if res.kind == "specimen_mismatch" else "WARNING", f"{key}: {col}: {res.message}"))
            elif res.kind == "known_analyte_new_specimen":
                issues.append(("INFO", f"{key}: {col}: {res.message}; you can share this specimen with the PRISM community. Run: python prism_tools.py "
                    f"terms propose --data \"{normalize_path(file_path)}\" --column \"{col}\" --modality {modality} (add --open to send it)."))
            elif res.kind == "suggestion":
                if col not in registry:  # the canonical word itself needs no hint
                    issues.append(("INFO", f"{key}: {res.message}"))
            else:
                similar = f" (similar: {', '.join(res.similar)})" if res.similar else ""
                example = f'--data "{normalize_path(file_path)}" --column "{col}" --modality {modality}'
                message = (
                    f"{key}: {col} is not an official metric{similar}. Use it in this project: python prism_tools.py "
                    f'spec local add-term --project "{root_dir}" {example}; share it: python prism_tools.py terms propose {example}'
                )
                issues.append(("INFO", UnofficialColumn(message, col, similar, example, root_dir)))
        return issues

    def validate_table_sidecars(self, root_dir):
        """Term notices for the sidecars of the dataset's tables (participants.json); no schema, never a new error."""
        issues = []
        for table in current_specification().rules.tables:
            path = os.path.join(root_dir, f"{table}.json")
            sidecar = _default_load_sidecar_json(path)  # None: absent or unparseable (no notices to give)
            if isinstance(sidecar, dict):
                data = os.path.join(root_dir, f"{table}.tsv")  # what the hinted commands take as --data
                issues.extend(self._check_terms(sidecar, normalize_path(path), data, root_dir, table))
        return issues

    def validate_sidecar(self, file_path, modality, root_dir):
        """Validate JSON sidecar against schema (with BIDS inheritance)"""

        # Skip sidecar validation for standard BIDS modalities
        # The BIDS validator handles these
        if modality in current_specification().bids_modalities:
            return []

        issues = []

        # Use BIDS inheritance to resolve sidecar (root-level + subject-level merged)
        sidecar_data, sidecar_path = self._resolve_inherited_sidecar_cached(
            file_path, root_dir
        )

        if sidecar_data is None:
            # A missing sidecar and a malformed-JSON sidecar look the same from
            # _resolve_inherited_sidecar_cached (both yield None). Check whether
            # a candidate sidecar exists but failed to parse, so users get a
            # precise "invalid JSON" error instead of a misleading "missing"
            # one that sends them looking for a file that's actually right there.
            subject_sidecar_path = derive_sidecar_path(file_path)
            root_sidecar_path = _find_inherited_root_sidecar(
                file_path, root_dir, self._dir_cache
            )
            for candidate_path in (subject_sidecar_path, root_sidecar_path):
                parse_error = self._sidecar_json_error(candidate_path)
                if parse_error == _EMPTY_SIDECAR:
                    return [("ERROR", f"{normalize_path(candidate_path)} is an empty sidecar file")]
                if parse_error:
                    return [
                        (
                            "ERROR",
                            f"{normalize_path(candidate_path)} is not valid JSON: {parse_error}",
                        )
                    ]
            return [("ERROR", f"Missing sidecar for {normalize_path(file_path)}")]

        try:
            if modality == "environment" and is_retired_environment_sidecar(sidecar_data):
                key = normalize_path(sidecar_path)
                if ("retired", key) in self._terms_checked:
                    return []  # reported once per sidecar, not once per data file
                self._terms_checked.add(("retired", key))
                return [("ERROR", f"{key}: {ENV_RETIRED_MESSAGE}")]
            if modality == "survey" and is_survey_stub(sidecar_data):
                # before schema validation, so it shows even when the schema also fails
                key = normalize_path(sidecar_path)
                if ("stub", key) not in self._terms_checked:  # once per sidecar, not per data file
                    self._terms_checked.add(("stub", key))
                    issues.append(("WARNING", f"{key}: {SURVEY_STUB_MESSAGE}"))
                    issues.extend(("ERROR", f"{key}: {p}") for p in stub_id_problems(sidecar_data))
            # Validate against schema if available (PRISM modalities only)
            schema = self._schema_for_sidecar(modality, sidecar_path)
            if schema:
                # Version compatibility checks (only warns when explicitly specified and incompatible)
                # offer the update only when the current schema would accept this file
                declared = (sidecar_data.get("Metadata") or {}).get("SchemaVersion")
                pin_hint = ""
                if declared and is_compatible_version(current_version(modality), declared):
                    pin_hint = self._outdated_pin_hint(modality, root_dir)
                for level, message in validate_schema_version(sidecar_data, schema):
                    issues.append((level, message.rstrip(".") + pin_hint if pin_hint else message))
                self._validate_against(sidecar_data, schema)
                if modality == "biosample":
                    issues.extend(
                        self._check_biosample_sidecar(sidecar_data, sidecar_path, file_path, root_dir)
                    )
                key = normalize_path(sidecar_path)
                if modality in current_specification().term_modalities and (modality, key) not in self._terms_checked:
                    self._terms_checked.add((modality, key))
                    issues.extend(self._check_terms(sidecar_data, key, file_path, root_dir, modality))

        except ValidationError as e:
            key = normalize_path(sidecar_path)
            if ("schema", key) in self._terms_checked:
                return issues  # reported once per sidecar, not once per data file
            self._terms_checked.add(("schema", key))
            # Format message to be more descriptive (include field path)
            field_path = " -> ".join([str(p) for p in e.path])
            prefix = f"{field_path}: " if field_path else ""
            issues.append(
                (
                    "ERROR",
                    f"{normalize_path(sidecar_path)} schema error: {prefix}{e.message}"
                    + self._enum_addition_hint(modality, e, root_dir)
                    + self._outdated_pin_hint(modality, root_dir),
                )
            )
        except json.JSONDecodeError as e:
            issues.append(
                ("ERROR", f"{normalize_path(sidecar_path)} is not valid JSON: {e}")
            )
        except Exception as e:
            issues.append(
                ("ERROR", f"Error processing {normalize_path(sidecar_path)}: {e}")
            )

        return issues
