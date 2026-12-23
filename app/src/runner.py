"""
Runner module exposing the canonical validate_dataset function.
This is a refactor target so other tools (web UI) can import the function
without executing the top-level CLI script.
"""

import os
import re
import sys
import json
import csv
from copy import deepcopy
from pathlib import Path
from typing import Callable, Optional

from jsonschema import validate, ValidationError

from schema_manager import load_all_schemas
import src.spec_fetch as spec_fetch
from src.modality_versions import (
    ModalityVersionError, format_pending_hint, pending_updates, terms_pin_note, unavailable_pins,
)
from src.term_registry import project_terms
from src.specification import Specification, current_specification, load_specification, use_specification
from schema_manager import validate_schema_version
from validator import DatasetValidator, group_unofficial_columns
from citation_cff import validate_citation_cff_file
from cross_platform import normalize_path
from stats import DatasetStats
from system_files import filter_system_files
from bids_integration import STANDARD_BIDS_FOLDERS, check_and_update_bidsignore
from bids_validator import run_bids_validator as _run_bids_validator_cli

# Add current directory to path for imports
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)


# Type alias for progress callback
# callback(current: int, total: int, message: str, file_path: Optional[str])
ProgressCallback = Callable[[int, int, str, Optional[str]], None]


def _has_derivative_dataset_description(dataset_dir: str) -> bool:
    """Return True when a derivative dataset or one of its variant folders has metadata."""
    dataset_path = Path(dataset_dir)
    if (dataset_path / "dataset_description.json").exists():
        return True

    try:
        child_names = filter_system_files(os.listdir(dataset_dir))
    except OSError:
        return False

    return any(
        (dataset_path / child / "dataset_description.json").exists()
        for child in child_names
        if (dataset_path / child).is_dir()
    )


def _prepare_dataset_description_schema(schema: dict, citation_exists: bool) -> dict:
    """Adjust dataset_description schema checks when CITATION.cff is present.

    BIDS recommends that overlapping citation metadata (notably Authors) lives in
    CITATION.cff when that file is present. Our validation keeps enforcing other
    schema requirements but relaxes Authors as a required key in this case.
    """
    if not citation_exists:
        return schema

    schema_copy = deepcopy(schema)
    required = schema_copy.get("required")
    if isinstance(required, list):
        schema_copy["required"] = [
            field_name for field_name in required if field_name != "Authors"
        ]
    return schema_copy


def _validate_citation_cff(root_dir: str) -> list[tuple[str, str, str]]:
    """Validate CITATION.cff and return PRISM issues when it is malformed."""
    citation_path = os.path.join(root_dir, "CITATION.cff")
    if not os.path.exists(citation_path):
        return []

    status = validate_citation_cff_file(Path(citation_path))

    if status.get("valid"):
        return []

    raw_issues = status.get("issues") or ["CITATION.cff is invalid."]
    return [
        (
            "ERROR",
            f"PRISM303 CITATION.cff validation failed: {str(issue_text).strip()}",
            citation_path,
        )
        for issue_text in raw_issues
        if str(issue_text or "").strip()
    ]


def _default_schema_dir() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(__file__)), "schemas")


def _load_schemas(root_dir, schema_version, modality_versions, schema_dir=None):
    """Schemas for one run plus where each modality's version came from.

    Project pins apply on the stable base only; an explicit legacy
    --schema-version ignores them, --modality-version applies on any base.
    """
    from src.modality_versions import current_version, read_pins, resolve_modality_versions, schema_dir_for

    schema_dir = schema_dir or _default_schema_dir()
    pins = read_pins(root_dir)[0] if schema_version in (None, "stable") else {}
    gone = unavailable_pins(root_dir, schema_dir) if pins else {}
    shipped, schema_dir = schema_dir, str(schema_dir_for(root_dir, schema_dir))
    # validate with the shipped version rather than not at all; validate_dataset says so
    pins = {n: (current_version(n, shipped) if n in gone else v) for n, v in pins.items()}
    versions, sources = resolve_modality_versions(pins, modality_versions, schema_dir)
    explicit = {n: v for n, v in versions.items() if sources[n] != "latest"}
    schemas = load_all_schemas(schema_dir, version=schema_version, modality_versions=explicit or None)
    return schemas, sources


def _check_project_json(root_dir: str) -> list[tuple[str, str, str]]:
    """The project's own JSON files: a damaged one breaks scoring and export later, without naming itself."""
    root = Path(root_dir)
    files = [root / "project.json", root / "code" / "mapping" / "sessions.json"]
    # os.walk, not rglob: rglob lists every directory twice (slow on network drives)
    files += sorted(
        Path(folder) / name
        for folder, _dirs, names in os.walk(root / "code" / "library")
        for name in names
        if name.endswith(".json")
    )
    issues = []
    for path in files:
        if not path.is_file() or not filter_system_files([path.name]):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            problem = None if isinstance(data, dict) else "it must hold a JSON object"
        except (OSError, ValueError) as exc:
            problem = str(exc)
        if problem:
            name = path.relative_to(root).as_posix()
            issues.append(("ERROR", f"{name} cannot be read: {problem}", str(path)))
    return issues


def validate_dataset(
    root_dir,
    verbose=False,
    schema_version=None,
    run_bids=False,
    run_prism=True,
    library_path=None,
    project_path: Optional[str] = None,
    progress_callback: Optional[ProgressCallback] = None,
    check_nifti_headers: bool = False,
    modality_versions: Optional[dict] = None,
    specification: Optional[Specification] = None,
):
    """Main dataset validation function; arguments as in `_validate_dataset`.

    The run happens under one `Specification` (what the validator knows: modality rules, schemas, terms),
    made current for the duration of the run. Without one, the official modality rules and terms are used
    with the schemas the project's pins select, exactly as before. A specification passed in is used as it
    is: `schema_version`, `modality_versions` and the project's pins then do not select schemas (the caller
    built the schemas), and `prism_schema_sources` in the stats stays empty.
    """
    schema_sources: dict = {}
    fetched = ""
    pin_notes: list = []
    if specification is None:
        fetched = spec_fetch.auto_fetch()  # downloads only; what this run uses is unchanged
        if schema_version in (None, "stable"):
            gone = unavailable_pins(os.path.abspath(root_dir), _default_schema_dir())
            pin_notes = [note for name, note in gone.items() if name not in (modality_versions or {})]
        if progress_callback:
            progress_callback(0, 100, "Loading schemas...", None)
        try:
            schemas, schema_sources = _load_schemas(os.path.abspath(root_dir), schema_version, modality_versions)
        except ModalityVersionError as exc:
            return [("ERROR", f"Schema version problem: {exc}")], DatasetStats()
        specification = load_specification(schemas=schemas, project_root=os.path.abspath(root_dir))
    with project_terms(os.path.abspath(root_dir)), use_specification(specification):
        issues, stats = _validate_dataset(
            root_dir, verbose, schema_version, run_bids, run_prism, library_path, project_path,
            progress_callback, check_nifti_headers,
            schemas=specification.schemas, schema_sources=schema_sources,
        )
    issues.extend(("WARNING", note) for note in (*specification.pin_problems, *pin_notes))
    if fetched:
        issues.append(("INFO", fetched))
    return issues, stats


def _validate_dataset(
    root_dir,
    verbose=False,
    schema_version=None,
    run_bids=False,
    run_prism=True,
    library_path=None,
    project_path: Optional[str] = None,
    progress_callback: Optional[ProgressCallback] = None,
    check_nifti_headers: bool = False,
    *,
    schemas: dict,
    schema_sources: dict,
):
    """The validation itself (refactored from prism.py); schemas and schema_sources come from validate_dataset

    Args:
        root_dir: Root directory of the dataset
        verbose: Enable verbose output
        schema_version: Schema version to use (e.g., 'stable', 'v0.1', '0.1')
        run_bids: Whether to run the standard BIDS validator
        run_prism: Whether to run PRISM-specific validation
        library_path: Optional path to a template library for sidecar resolution
        progress_callback: Optional callback for progress updates.
                           Called as callback(current, total, message, file_path)
        check_nifti_headers: Whether the BIDS validator should read NIfTI headers.
        schemas, schema_sources: the schemas of this run and where each version came from (validate_dataset loads them).

    Returns: (issues, stats)
    """
    issues: list = []
    if run_prism:
        issues.extend(_check_project_json(root_dir))
    stats = DatasetStats()
    spec = current_specification()  # set by validate_dataset for this run
    # the project's own, not yet official specification: files that were skipped, copies the official registry replaced
    issues.extend(("WARNING", f"ignored local specification file: {problem}") for problem in spec.overlay_problems)
    issues.extend(
        (
            "INFO",
            f"The local term {term_id} is now official (use prism:{term_id.partition(':')[2]}): remove the local copy: "
            f'python prism_tools.py spec local remove --project "{os.path.abspath(root_dir)}" {term_id}',
        )
        for term_id in spec.ignored_local
    )
    # only for pins this run really uses (not overridden by --schema-version / --modality-version)
    in_use = [u for u in pending_updates(root_dir) if (schema_sources or {}).get(u[0]) == "project.json"]
    issues.extend(("INFO", note) for note in format_pending_hint(os.path.abspath(root_dir), in_use))
    if not spec.pin_problems:
        issues.extend(("INFO", note) for note in terms_pin_note(os.path.abspath(root_dir)))
    project_arg = f'--project "{os.path.abspath(root_dir)}"'
    issues.extend(
        (
            "INFO",
            f"This project adds to the {modality} schema locally (code/specification/patches/{modality}.json); "
            f"to share it with the PRISM community: python prism_tools.py spec propose {project_arg} --patch --modality {modality}",
        )
        for modality in spec.local_patches
    )
    issues.extend(
        (
            "INFO",
            f"Local schema addition now official ({item}): remove it from the project's patch: "
            f"python prism_tools.py spec local remove-values {project_arg} --modality {item.partition('.json')[0]} --field <field> --value <value>",
        )
        for item in spec.ignored_patch_items
    )

    def report_progress(
        current: int, total: int, message: str, file_path: Optional[str] = None
    ):
        """Report progress if callback is provided"""
        if progress_callback:
            progress_callback(current, total, message, file_path)

    # Canonical PRISM location: BIDS root is the provided project folder.
    root_dir = os.path.abspath(root_dir)

    if run_bids:
        desc_progress = 4
        compat_progress = 8
        scan_progress = 12
        subject_progress_start = 18
        subject_progress_span = 58
        consistency_progress = 80
        bids_progress = 86
    else:
        desc_progress = 5
        compat_progress = 10
        scan_progress = 15
        subject_progress_start = 20
        subject_progress_span = 70
        consistency_progress = 92
        bids_progress = 92

    # Record which schema files actually answered this run, so callers can
    # show it and detect a schema bump between two validations of the same
    # project (a schema_version bump can turn a previously-passing dataset
    # invalid). version_tag comes from a loaded schema's own _validator_info
    # rather than re-deriving load_all_schemas' folder-name normalization.
    if run_prism:
        schema_versions = {
            name: schema["_validator_info"]["schema_version"]
            for name, schema in schemas.items()
            if isinstance(schema, dict) and "_validator_info" in schema
        }
        version_tag = next(
            (
                schema["_validator_info"]["version_tag"]
                for schema in schemas.values()
                if isinstance(schema, dict) and "_validator_info" in schema
            ),
            schema_version or "stable",
        )
        stats.validator_info = {
            "prism_schema_tag": version_tag,
            "prism_schema_versions": schema_versions,
            "prism_schemas_in_use": {},  # filled from the scan below, so the tree is not read twice
            "prism_schema_sources": schema_sources,
        }

    if verbose:
        version_tag = schema_version or "stable"
        prism_modalities = [
            modality
            for modality in spec.modality_patterns.keys()
            if modality not in spec.bids_modalities
        ]
        bids_modalities_display = ", ".join(sorted(spec.bids_modalities))
        print(f"📋 Loaded {len(schemas)} schemas (version: {version_tag})")
        print(f"📁 Validating PRISM modalities: {prism_modalities}")
        print(
            f"📁 Pass-through BIDS modalities: {bids_modalities_display} (use BIDS validator for these)"
        )

    # Initialize validator
    validator = DatasetValidator(schemas, library_path=library_path)

    report_progress(desc_progress, 100, "Checking dataset description...")

    # Check for dataset description
    dataset_desc_path = os.path.join(root_dir, "dataset_description.json")
    citation_cff_path = os.path.join(root_dir, "CITATION.cff")
    citation_cff_exists = os.path.exists(citation_cff_path)
    if not os.path.exists(dataset_desc_path):
        if run_prism:
            issues.append(
                ("ERROR", "Missing dataset_description.json", dataset_desc_path)
            )
    else:
        # Register file in stats
        stats.register_file("dataset_description.json")

        # Validate dataset_description.json against the dataset_description schema (if present)
        try:
            with open(dataset_desc_path, "r", encoding="utf-8") as f:
                dataset_desc = json.load(f)

            if run_prism:
                dataset_schema = schemas.get("dataset_description")
                if dataset_schema:
                    schema_for_validation = _prepare_dataset_description_schema(
                        dataset_schema,
                        citation_exists=citation_cff_exists,
                    )
                    version_issues = validate_schema_version(
                        dataset_desc, dataset_schema
                    )
                    for level, msg in version_issues:
                        issues.append((level, msg, dataset_desc_path))

                    validate(instance=dataset_desc, schema=schema_for_validation)
        except json.JSONDecodeError as e:
            if run_prism:
                issues.append(
                    (
                        "ERROR",
                        f"dataset_description.json is not valid JSON: {e}",
                        dataset_desc_path,
                    )
                )
        except ValidationError as e:
            if run_prism:
                # Format message to be more descriptive (include field path)
                field_path = " -> ".join([str(p) for p in e.path])
                prefix = f"{field_path}: " if field_path else ""
                issues.append(
                    (
                        "ERROR",
                        f"dataset_description.json schema error: {prefix}{e.message}",
                        dataset_desc_path,
                    )
                )
        except Exception as e:
            if run_prism:
                issues.append(
                    (
                        "ERROR",
                        f"Error processing dataset_description.json: {e}",
                        dataset_desc_path,
                    )
                )

    if citation_cff_exists:
        stats.register_file("CITATION.cff")
    if run_prism:
        issues.extend(_validate_citation_cff(root_dir))

    # Check for other top-level files
    for top_file in [
        "participants.tsv",
        "participants.json",
        "README",
        "README.md",
        "CHANGES",
    ]:
        if os.path.exists(os.path.join(root_dir, top_file)):
            stats.register_file(top_file)

    # Check for recipes/derivatives (BIDS-derivatives style)
    if run_prism:
        issues.extend(validator.validate_table_sidecars(root_dir))
        for folder_name in ["recipes", "derivatives"]:
            folder_dir = os.path.join(root_dir, folder_name)
            if os.path.exists(folder_dir) and os.path.isdir(folder_dir):
                for sub in sorted(filter_system_files(os.listdir(folder_dir))):
                    sub_path = os.path.join(folder_dir, sub)
                    if os.path.isdir(sub_path):
                        if not _has_derivative_dataset_description(sub_path):
                            issues.append(
                                (
                                    "WARNING",
                                    f"{folder_name.capitalize()} dataset '{sub}' is missing dataset_description.json. "
                                    f"BIDS-{folder_name} should have their own description file.",
                                    sub_path,
                                )
                            )

    report_progress(compat_progress, 100, "Checking BIDS compatibility...")

    # Validation must stay side-effect free. Missing .bidsignore guidance is
    # surfaced via fixable issues instead of patching datasets during checks.

    report_progress(scan_progress, 100, "Scanning subjects...")

    # Walk through subject directories
    root_entries = _scan_dir(root_dir, validator._dir_cache)
    all_items = list(root_entries)
    filtered_items = filter_system_files(all_items)

    if verbose and len(all_items) != len(filtered_items):
        ignored_count = len(all_items) - len(filtered_items)
        print(f"🗑️  Ignored {ignored_count} system files (.DS_Store, Thumbs.db, etc.)")

    # Find all subject directories
    subject_dirs = [
        (item, os.path.join(root_dir, item))
        for item in filtered_items
        if item.startswith("sub-") and root_entries[item].is_dir()
    ]

    total_subjects = len(subject_dirs)
    need_procedure_tasks = run_prism and _project_declares_sessions(root_dir)

    for idx, (item, item_path) in enumerate(subject_dirs):
        # Spend most of the progress budget on subject traversal before the final phases.
        progress_pct = subject_progress_start + int(
            (idx / max(total_subjects, 1)) * subject_progress_span
        )
        report_progress(progress_pct, 100, f"Validating {item}...", item_path)

        subject_issues = _validate_subject(
            item_path,
            item,
            validator,
            stats,
            root_dir,
            run_prism=run_prism,
            run_bids=run_bids,
            need_procedure_tasks=need_procedure_tasks,
        )
        issues.extend(subject_issues)

    if run_prism:
        report_progress(consistency_progress, 100, "Checking consistency...")

        # Check cross-subject consistency; declared dropouts are not missing data
        from src.dropouts import load_dropouts

        sessions_by_subject = {s: d["sessions"] for s, d in stats.subject_data.items()}
        dropouts = load_dropouts(root_dir, set().union(*sessions_by_subject.values()))
        issues.extend(stats.check_consistency(dropouts))
        issues.extend(dropouts.issues(sessions_by_subject, os.path.join(root_dir, "project.json")))

    # Procedure validation: cross-check declared sessions/tasks vs. on-disk data
    if run_prism:
        report_progress(82, 100, "Checking declared procedure...")
        project_json = os.path.join(root_dir, "project.json")
        if os.path.exists(project_json):
            from procedure_validator import validate_procedure
            from pathlib import Path as _Path

            procedure_issues = validate_procedure(
                _Path(root_dir),
                _Path(root_dir),
                disk_index=(stats.disk_sessions, stats.procedure_tasks),
            )
            issues.extend(procedure_issues)

    # Recipe coverage: warn if survey data exists but no recipe JSON files
    if run_prism:
        report_progress(84, 100, "Checking survey recipe coverage...")
        issues.extend(
            _check_survey_recipe_coverage(
                root_dir,
                project_path=project_path,
                survey_task_ids=stats.surveys,
            )
        )

    if run_prism:
        from src.survey_template_drift import check_survey_template_drift

        issues.extend(check_survey_template_drift(root_dir, project_path=project_path))

        from src.participants_levels import check_participants_levels

        issues.extend(check_participants_levels(root_dir))

        from src.eligibility import check_eligibility

        issues.extend(check_eligibility(root_dir))

        from src.bids_uri import check_bids_uris

        issues.extend(check_bids_uris(root_dir, lambda folder: _scan_dir(folder, validator._dir_cache)))

    # If no sub-* folder holds data, this usually means the user pointed
    # the validator at the wrong directory (or the dataset is empty).
    # Treat this as an error so users get a non-zero exit status.
    # A metadata-only project (dataset_description.json, no participants.*) is valid.
    if (
        run_prism
        and not stats.subjects
        and _subjects_expected(root_dir)
        and not _has_subject_data(subject_dirs)
    ):
        issues.append(("ERROR", _no_subjects_message(root_dir), root_dir))

    # PRISM707 is a PRISM code: report it in every mode, not only next to the BIDS run
    issues.extend(
        _check_participants_subject_alignment(root_dir, {name for name, _ in subject_dirs})
    )

    if run_prism:
        issues.extend(_check_project_files(root_dir, bool(subject_dirs), stats.modalities))
        used = {"dataset_description", *stats.modalities}
        stats.validator_info["prism_schemas_in_use"] = {
            n: v for n, v in stats.validator_info["prism_schema_versions"].items() if n in used
        }

    # Run standard BIDS validator if requested
    if run_bids:
        report_progress(bids_progress, 100, "Running BIDS validator...")
        bids_backend_info: dict = {}
        bids_issues = _run_bids_validator(
            root_dir,
            verbose,
            check_nifti_headers=check_nifti_headers,
            backend_info=bids_backend_info,
        )
        if bids_backend_info:
            stats.validator_info = {
                **getattr(stats, "validator_info", {}),
                "bids_validator": bids_backend_info,
            }
        if not _has_subject_dirs(root_dir):
            # With no sub-* folders at all, participants.tsv "mismatching" them
            # is not a separate problem: "No subjects found" already says it.
            bids_issues = [
                issue for issue in bids_issues if "PARTICIPANT_ID_MISMATCH" not in issue[1]
            ]
        issues.extend(bids_issues)

    report_progress(100, 100, "Validation complete")
    return group_unofficial_columns(issues), stats


def _check_survey_recipe_coverage(
    root_dir: str,
    project_path: Optional[str] = None,
    survey_task_ids: Optional[set[str]] = None,
) -> list:
    """Note (INFO) when survey data exists but project recipe coverage is incomplete."""
    from src.recipes_surveys import (
        RECIPE_FILENAME_GLOB,
        _extract_task_from_survey_filename,
        _normalize_survey_key,
        _strip_acq_from_task,
    )

    root = Path(root_dir)
    project_root = Path(project_path).resolve() if project_path else None

    if survey_task_ids is None:
        # Direct callers without an existing validation inventory retain the
        # standalone filesystem scan.
        survey_task_ids = {
            task
            for pattern in ("sub-*/**/*_survey.tsv", "sub-*/**/*_survey.json")
            for path in root.glob(pattern)
            if path.is_file()
            for task in [_extract_task_from_survey_filename(path)]
            if task
        }

    required_recipe_ids = {
        base_task
        for task_id in survey_task_ids
        for base_task in [_strip_acq_from_task(task_id)]
        if base_task
    }

    if not required_recipe_ids:
        return []

    target_root = project_root or root
    recipe_dirs = [
        target_root / "code" / "recipes" / "survey",
        target_root / "code" / "recipes" / "surveys",
    ]
    project_recipe_ids = {
        _normalize_survey_key(recipe_path.stem)
        for recipe_dir in recipe_dirs
        if recipe_dir.exists() and recipe_dir.is_dir()
        for recipe_path in recipe_dir.glob(RECIPE_FILENAME_GLOB)
    }

    missing_recipe_ids = sorted(required_recipe_ids - project_recipe_ids)
    if not missing_recipe_ids:
        return []

    recipe_dir = str(target_root / "code" / "recipes" / "survey")
    message = (
        "Missing survey recipes for dataset-used surveys: "
        f"{', '.join(missing_recipe_ids)}."
    )

    # INFO: recipes are optional, so this is a note, not a problem
    return [("INFO", message, recipe_dir)]


def _get_placeholder_files(root_dir):
    """Get list of placeholder files from upload manifest if it exists."""
    manifest_path = os.path.join(root_dir, ".upload_manifest.json")
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
                return {f["path"] for f in manifest.get("placeholder_files", [])}
        except Exception:
            pass
    return set()


def _get_upload_manifest(root_dir):
    """Load upload manifest if present (web structure-only uploads)."""
    manifest_path = os.path.join(root_dir, ".upload_manifest.json")
    if not os.path.exists(manifest_path):
        return None
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None


def _has_subject_dirs(root_dir: str) -> bool:
    """True when the dataset root contains at least one sub-* folder."""
    return any(
        child.is_dir() and child.name.startswith("sub-")
        for child in Path(root_dir).iterdir()
    )


def _has_subject_data(subject_dirs) -> bool:
    """True when a data folder of any subject, with or without ses-*, holds a file or link.

    Asked of the disk: the statistics hold neither pet/, meg/ ... nor git-annex links
    without content. Other folders (.git, .datalad, a misspelled one) are not data.
    """
    spec = current_specification()
    names = set(spec.modality_patterns) | set(spec.bids_modalities) | STANDARD_BIDS_FOLDERS
    return any(
        filter_system_files(files)
        for _, subject_dir in subject_dirs
        for pattern in ("*", "ses-*/*")
        for folder in Path(subject_dir).glob(pattern)
        if folder.name in names
        for _, _, files in os.walk(folder)
    )


def _subjects_expected(root_dir: str) -> bool:
    """False only for a metadata-only project: dataset_description.json and no participants.*.

    A participants file promises subject data; a folder with no dataset_description.json is
    probably the wrong directory, so both keep the "No subjects found" error.
    """
    root = Path(root_dir)
    return not (root / "dataset_description.json").is_file() or any(root.glob("participants.*"))


def _no_subjects_message(root_dir: str) -> str:
    """Message for a dataset without any subject data.

    Keeps the "No subjects found in dataset" prefix (matched by issue-code
    inference). If participants.tsv already lists people, say so: the real
    situation is "participants registered, no data imported yet", not a
    mismatch between the two.
    """
    if _has_subject_dirs(root_dir):
        return (
            "No subjects found in dataset: the sub-* folders hold no files in a data "
            "folder such as anat/, beh/ or survey/."
        )
    message = "No subjects found in dataset (no sub-* folders)."
    participants_path = Path(root_dir) / "participants.tsv"
    try:
        with participants_path.open("r", encoding="utf-8") as handle:
            listed = sum(1 for line in handle if line.strip()) - 1
    except OSError:
        listed = 0
    if listed > 0:
        return (
            f"{message} participants.tsv lists {listed} participant(s), but no "
            "subject data has been imported yet - import it with the Converter "
            "(e.g. Survey) to create the sub-* folders."
        )
    return f"{message} Did you point the validator at the dataset root?"


_MISSING_PROJECT_JSON = "Missing project.json at project root"
_MISSING_PARTICIPANTS_TSV = "Missing participants.tsv although subject folders exist"


def without_project_file_warnings(issues):
    """Issues without the project.json / participants.tsv warnings, for validating a conversion's
    throw-away staging folder, which never holds those files (the real output does)."""
    return [i for i in issues if i[1] not in (_MISSING_PROJECT_JSON, _MISSING_PARTICIPANTS_TSV)]


def _check_project_files(root_dir: str, has_subjects: bool, modalities) -> list[tuple[str, str, str]]:
    """PRISM010 / PRISM004 / PRISM501: the project-level files, as warnings.

    The Projects page check always listed them; `prism.py` stayed silent. Warnings, not errors:
    a dataset can be valid without a PRISM Studio project.json, participants.tsv is only
    recommended by BIDS, and a missing .bidsignore only matters for the BIDS validator run.
    ``modalities`` are the folder names the scan already found, so nothing is walked again."""
    root = Path(root_dir)
    found: list[tuple[str, str, str]] = []
    if not (root / "project.json").exists():
        found.append(("WARNING", _MISSING_PROJECT_JSON, str(root)))
    if has_subjects and not (root / "participants.tsv").exists():
        found.append(("WARNING", _MISSING_PARTICIPANTS_TSV, str(root)))

    present = sorted(m for m in modalities if m in current_specification().prism_modalities)
    ignore_path = root / ".bidsignore"
    rules: set[str] = set()
    if ignore_path.exists():
        rules = {
            line.strip()
            for line in ignore_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip() and not line.startswith("#")
        }
    missing = [f"{m}/" for m in present if f"{m}/" not in rules]
    if missing:
        what = "Add PRISM folders to .bidsignore" if ignore_path.exists() else "Create .bidsignore with PRISM folders"
        found.append(("WARNING", f"{what}: {', '.join(missing)}", str(ignore_path)))
    return found


def _check_participants_subject_alignment(
    root_dir: str, subject_ids: Optional[set[str]] = None
) -> list[tuple[str, str, str]]:
    """Return the mismatches between top-level sub-* folders and participants.tsv.

    Read-only. A sub-* folder missing from participants.tsv is an error. A
    participants.tsv row without a folder is valid: prescreened, not enrolled.
    """
    from src.participant_ids import find_participant_id_source_column, normalize_participant_id

    participants_path = Path(root_dir) / "participants.tsv"
    if not participants_path.exists() or not participants_path.is_file():
        return []

    if subject_ids is None:
        subject_ids = {
            child.name
            for child in Path(root_dir).iterdir()
            if child.is_dir() and child.name.startswith("sub-")
        }

    participant_ids: set[str] = set()
    row_counts: dict[str, int] = {}
    try:
        with participants_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            headers = [str(field) for field in (reader.fieldnames or [])]
            if not headers:
                return []

            id_column = (
                "participant_id"
                if "participant_id" in headers
                else find_participant_id_source_column(headers)
            )
            if not id_column:
                return []

            for row in reader:
                raw_value = (row or {}).get(id_column)
                normalized = normalize_participant_id(raw_value)
                if normalized:
                    participant_ids.add(normalized)
                    row_counts[normalized] = row_counts.get(normalized, 0) + 1
    except Exception:
        return []

    repeated = sorted(pid for pid, count in row_counts.items() if count > 1)
    found: list[tuple[str, str, str]] = []
    if repeated:
        found.append(
            (
                "ERROR",
                "Consistency: participants.tsv has one row per participant, but these participant_id values "
                "appear more than once: " + ", ".join(repeated[:20]) + (f", +{len(repeated) - 20} more" if len(repeated) > 20 else ""),
                str(participants_path),
            )
        )

    if not subject_ids:
        # No sub-* folders at all is a different, deeper problem than a
        # mismatch; it is reported once as "No subjects found in dataset".
        return found

    missing_in_tsv = sorted(subject_ids - participant_ids)
    # a row without a folder is prescreening (screened, not enrolled): valid, no message
    if not missing_in_tsv:
        return found

    def _summarize(values: list[str], limit: int = 20) -> str:
        if len(values) <= limit:
            return ", ".join(values)
        remaining = len(values) - limit
        return f"{', '.join(values[:limit])}, +{remaining} more"

    if missing_in_tsv:
        found.append(
            (
                "ERROR",
                "participants.tsv mismatch with dataset subject folders. "
                "Subjects present as sub-* folders but missing in participants.tsv: "
                + _summarize(missing_in_tsv),
                str(participants_path),
            )
        )
    return found


def _run_bids_validator(
    root_dir, verbose=False, check_nifti_headers=False, backend_info=None
):
    """Run the standard BIDS validator CLI"""
    # Load placeholders to filter out content-related issues (expected in structure-only uploads)
    manifest = _get_upload_manifest(root_dir)
    upload_type = (manifest or {}).get("upload_type")
    structure_only = upload_type == "structure_only"
    placeholders = _get_placeholder_files(root_dir)

    return _run_bids_validator_cli(
        root_dir,
        verbose=verbose,
        placeholders=placeholders,
        structure_only=structure_only,
        check_nifti_headers=check_nifti_headers,
        backend_info=backend_info,
    )


def _project_declares_sessions(root_dir) -> bool:
    """True when project.json declares Sessions, so procedure checks will run.

    ``validate_procedure`` returns immediately when nothing is declared, and
    collecting its on-disk inventory means reading modality folders the walk
    would otherwise skip entirely. On a remote MRI project that is hundreds of
    cold directory reads for an answer nobody looks at, so ask first.
    """
    try:
        with open(os.path.join(root_dir, "project.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    return bool(isinstance(data, dict) and data.get("Sessions"))


def _scan_dir(path, dir_cache=None):
    """Read a directory once: names plus entry types, with no per-entry stat().

    ``os.scandir`` carries is_dir/is_file from the directory read itself, so a
    directory costs one round trip instead of one per entry -- the difference
    between usable and unusable on a network share. The listing is also handed
    to the validator's sidecar-probe cache so directories the walk already
    visited are never listed a second time.
    """
    # OSError is deliberately not caught: the os.listdir calls this replaces
    # propagated it, and a missing dataset root must still fail loudly.
    key = normalize_path(path)
    known = dir_cache.get(key) if dir_cache is not None else None
    if isinstance(known, dict):  # a frozenset is a names-only probe: no entry types
        return known
    with os.scandir(path) as scan:
        entries = {entry.name: entry for entry in scan}
    if dir_cache is not None:
        dir_cache[key] = entries
    return entries


# Folders that used to be PRISM modalities; flagged with where the files go now.
RETIRED_FOLDERS = {
    "events": "move each *_events.tsv next to its task data in func/, beh/ or eeg/",
    "physiological": "rename the folder to physio/",
    "eyetracking": (
        "eye tracking is BIDS physio (PhysioType eyetrack): convert EyeLink .edf with "
        "eye2bids and store it in the datatype folder of its task (func/, beh/ or eeg/)"
    ),
}


def _retired_folder_issue(item, item_path):
    return (
        "ERROR",
        f"Folder '{item}' is not a PRISM modality: {RETIRED_FOLDERS[item]}",
        item_path,
    )


def _validate_subject(
    subject_dir,
    subject_id,
    validator,
    stats,
    root_dir,
    run_prism=True,
    run_bids=False,
    need_procedure_tasks=False,
):
    spec = current_specification()  # the specification of the run that called this
    issues = []

    entries = _scan_dir(subject_dir, validator._dir_cache)
    filtered_items = filter_system_files(list(entries))

    for item in filtered_items:
        item_path = os.path.join(subject_dir, item)
        if entries[item].is_dir():
            if item.startswith("ses-"):
                # Recorded before the empty-directory check so an empty ses-*
                # folder still counts as present on disk, matching the
                # standalone procedure scan this replaces.
                stats.disk_sessions.add(item)
            elif run_bids and item in spec.bids_modalities and item != "func":
                # BIDS checks these files; still count them, as _validate_session does.
                child_entries = _scan_dir(item_path, validator._dir_cache)
                _count_modality_files(
                    filter_system_files(list(child_entries)),
                    child_entries, subject_id, None, item, stats,
                )
                continue

            # The retired-folder hint wins over "Empty directory" (even if empty).
            if item in RETIRED_FOLDERS:
                if run_prism:
                    issues.append(_retired_folder_issue(item, item_path))
                continue

            # Check for empty directory
            child_entries = _scan_dir(item_path, validator._dir_cache)
            filtered_contents = filter_system_files(list(child_entries))

            if not filtered_contents:
                if run_prism:
                    issues.append(
                        ("ERROR", f"Empty directory found: {item}", item_path)
                    )
                continue

            if item.startswith("ses-"):
                issues.extend(
                    _validate_session(
                        item_path,
                        subject_id,
                        item,
                        validator,
                        stats,
                        root_dir,
                        run_prism=run_prism,
                        run_bids=run_bids,
                        need_procedure_tasks=need_procedure_tasks,
                        entries=child_entries,
                    )
                )
            elif item in spec.modality_patterns or item in spec.bids_modalities:
                issues.extend(
                    _validate_modality_dir(
                        item_path,
                        subject_id,
                        None,
                        item,
                        validator,
                        stats,
                        root_dir,
                        run_prism=run_prism,
                        run_bids=run_bids,
                        entries=child_entries,
                    )
                )

    return issues


def validate_subject_only(
    root_dir,
    subject_id,
    *,
    schema_version=None,
    library_path=None,
    modality_versions=None,
    specification: Optional[Specification] = None,
):
    """Validate one sub-* folder in isolation (what a nested-dataset commit changes).

    Same per-subject checks as `validate_dataset`'s subject loop; the cross-subject
    checks (consistency, participants alignment, procedure) need every subject and
    stay with the full validation. Runs under a specification like `validate_dataset`
    (default: the project's pinned schemas with the official rules and terms).
    Returns (issues, stats).
    """
    root_dir = os.path.abspath(root_dir)
    if specification is None:
        schemas, _ = _load_schemas(root_dir, schema_version, modality_versions)
        specification = load_specification(schemas=schemas, project_root=root_dir)
    with project_terms(root_dir), use_specification(specification):
        validator = DatasetValidator(specification.schemas, library_path=library_path)
        stats = DatasetStats()
        issues = _validate_subject(
            os.path.join(root_dir, subject_id),
            subject_id,
            validator,
            stats,
            root_dir,
            run_prism=True,
            run_bids=False,
            need_procedure_tasks=_project_declares_sessions(root_dir),
        )
        return group_unofficial_columns(issues), stats


def _extract_task_from_filename(fname):
    """Extract the BIDS task- entity from a filename, if present."""
    if "_task-" in fname:
        # [^_]+: PRISM task labels can hold hyphens (task-gold-dsi, task-pss-10), as in add_procedure_tasks
        task_match = re.search(r"_task-([^_.]+)", fname)
        if task_match:
            return task_match.group(1)
    return None


def _count_modality_files(filtered_files, entries, subject_id, session_id, modality, stats):
    """Record file counts for a modality directory without running PRISM
    validation checks on it. Used for BIDS-owned modalities (anat/dwi/fmap/...)
    in combined mode, where content validation is left to the BIDS validator
    but the files must still be counted for dataset stats.
    """
    for fname in filtered_files:
        if entries[fname].is_file():
            task = _extract_task_from_filename(fname)
            stats.add_file(subject_id, session_id, modality, task, fname)


def _validate_session(
    session_dir,
    subject_id,
    session_id,
    validator,
    stats,
    root_dir,
    run_prism=True,
    run_bids=False,
    need_procedure_tasks=False,
    entries=None,
):
    spec = current_specification()  # the specification of the run that called this
    issues = []

    if entries is None:
        entries = _scan_dir(session_dir, validator._dir_cache)
    filtered_items = filter_system_files(list(entries))

    for item in filtered_items:
        item_path = os.path.join(session_dir, item)
        if entries[item].is_dir():
            skipped_by_bids = run_bids and item in spec.bids_modalities and item != "func"

            # Read the directory before any modality filtering: procedure
            # validation needs the task files of *every* sub-*/ses-*/<dir>,
            # and dataset stats need every BIDS-owned modality directory
            # (anat/dwi/fmap/...) counted even though this walk otherwise
            # hands their content validation to the BIDS validator.
            # One readdir here replaces a second full tree walk.
            child_entries = _scan_dir(item_path, validator._dir_cache)
            filtered_contents = filter_system_files(list(child_entries))
            if need_procedure_tasks:
                stats.add_procedure_tasks(
                    session_id,
                    [
                        name
                        for name in filtered_contents
                        if child_entries[name].is_file()
                    ],
                )

            if skipped_by_bids:
                _count_modality_files(
                    filtered_contents, child_entries, subject_id, session_id, item, stats
                )
                continue

            if item in RETIRED_FOLDERS:
                if run_prism:
                    issues.append(_retired_folder_issue(item, item_path))
                continue

            if not filtered_contents:
                if run_prism:
                    issues.append(
                        ("ERROR", f"Empty directory found: {item}", item_path)
                    )
                continue

            if item in spec.modality_patterns or item in spec.bids_modalities:
                issues.extend(
                    _validate_modality_dir(
                        item_path,
                        subject_id,
                        session_id,
                        item,
                        validator,
                        stats,
                        root_dir,
                        run_prism=run_prism,
                        run_bids=run_bids,
                        entries=child_entries,
                    )
                )

    return issues


def _validate_modality_dir(
    modality_dir,
    subject_id,
    session_id,
    modality,
    validator,
    stats,
    root_dir,
    run_prism=True,
    run_bids=False,
    entries=None,
):
    spec = current_specification()  # the specification of the run that called this
    issues = []

    def _effective_modality_for_file(dir_modality, filename):
        # In standard BIDS, events live inside func/ as *_events.tsv.
        # Prism extends events metadata requirements via the `events` schema.
        lower = filename.lower()
        if lower.endswith("_events.tsv") or lower.endswith("_events.tsv.gz"):
            return "events"
        return dir_modality

    if entries is None:
        entries = _scan_dir(modality_dir, validator._dir_cache)
    filtered_files = filter_system_files(list(entries))

    for fname in filtered_files:
        file_path = os.path.join(modality_dir, fname)
        # tool-<name> files (e.g. LimeSurvey system variables) are tool
        # exports with their own sidecar layout, not PRISM survey data.
        if "_tool-" in fname:
            continue
        if entries[fname].is_file():
            task = _extract_task_from_filename(fname)

            # Add to stats (acq- extraction happens inside add_file)
            stats.add_file(subject_id, session_id, modality, task, fname)

            # Standard BIDS modalities are fully owned by the BIDS validator
            # in combined mode. Retain PRISM checks for PRISM extensions and
            # events.tsv files nested in func/.
            is_prism_event = _effective_modality_for_file(modality, fname) == "events"
            should_run_prism_checks = run_prism and (
                not run_bids or modality not in spec.bids_modalities or is_prism_event
            )
            if should_run_prism_checks:
                # Validate filename
                filename_issues = validator.validate_filename(
                    fname,
                    modality,
                    subject_id=subject_id,
                    session_id=session_id,
                    file_path=file_path,
                )
                for level, msg in filename_issues:
                    issues.append((level, msg, file_path))

                # Validate sidecar if not JSON file itself
                if not fname.endswith(".json"):
                    sidecar_modality = _effective_modality_for_file(modality, fname)
                    sidecar_issues = validator.validate_sidecar(
                        file_path, sidecar_modality, root_dir
                    )
                    if sidecar_issues:
                        sidecar_issue_path = validator._resolve_sidecar_path_cached(
                            file_path, root_dir
                        )
                        for level, msg in sidecar_issues:
                            issues.append((level, msg, sidecar_issue_path))

                # Extract OriginalName for stats
                description_entity = None
                if task:
                    if modality == "survey":
                        description_entity = "survey"
                    elif modality == "biometrics":
                        description_entity = "biometrics"
                    elif modality in ["physio"]:
                        description_entity = "physio"
                    else:
                        description_entity = "task"

                if description_entity and not stats.get_description(
                    description_entity, task
                ):
                    try:
                        original_name = validator.get_sidecar_original_name(
                            file_path, root_dir
                        )
                        if original_name:
                            stats.add_description(
                                description_entity, task, original_name
                            )
                    except Exception:
                        pass  # Don't fail validation if stats extraction fails

                # Validate tabular/binary data files, not JSON sidecars.
                if not fname.endswith(".json"):
                    content_issues = validator.validate_data_content(
                        file_path, modality, root_dir
                    )
                    for level, msg in content_issues:
                        issues.append((level, msg, file_path))

    return issues
