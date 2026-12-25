"""
Project export functionality with anonymization support.

This module provides utilities for exporting entire PRISM projects
with optional anonymization of participant IDs and copyright-protected content.
"""

import os
import json
import re
import zipfile
import gzip
import io
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Set

from src.anonymizer import replace_participant_ids_in_text
from src.survey_dates import (
    IMPORT_LEDGER_PARTS,
    SURVEY_DATE_COLUMN,
    drop_survey_date_sidecar,
    drop_survey_date_tsv,
    has_survey_date,
    strip_survey_dates_in_tree,
)
from src.code_maps import find_code_map_files, is_code_map, left_out_message
from src.git_exclude import SENSITIVE_PATHS, ensure_git_excluded
from src.cross_platform import describe_case_insensitive_id_collisions, remove_tree
from src.project_export_helpers import (
    _extract_export_task_label,
    _matches_excluded_acq_label,
)
from src.survey_scale_inference import get_survey_item_map


VERSION_CONTROL_METADATA_DIRS = frozenset({".git", ".datalad"})
VERSION_CONTROL_METADATA_FILES = frozenset(
    {".gitattributes", ".gitignore", ".gitmodules", "CHANGES"}
)
MRI_SUFFIX_LABEL_MODALITIES = frozenset({"anat", "dwi", "fmap", "perf"})


def _resolve_export_subject_scope(
    rel_parts: tuple[str, ...], *, subject_name: str | None, is_dir: bool
) -> tuple[str | None, str | None, str | None]:
    """Resolve subject/session/modality scope for raw and nested export trees."""
    subject_label = None
    part_index = 0

    if subject_name:
        subject_label = subject_name
    else:
        subject_index = next(
            (index for index, part in enumerate(rel_parts) if str(part).startswith("sub-")),
            None,
        )
        if subject_index is None:
            return None, None, None
        subject_label = rel_parts[subject_index]
        part_index = subject_index + 1

    session_label = None
    if part_index < len(rel_parts) and rel_parts[part_index].startswith("ses-"):
        session_label = rel_parts[part_index]
        part_index += 1

    modality_limit = len(rel_parts) if is_dir else len(rel_parts) - 1
    if part_index >= modality_limit:
        return subject_label, session_label, None

    return subject_label, session_label, rel_parts[part_index]


def _is_version_control_metadata_path(path_parts: tuple[str, ...]) -> bool:
    """Return True when a relative export path points at VCS/DataLad metadata."""
    normalized_parts = tuple(str(part) for part in path_parts if str(part))
    if not normalized_parts:
        return False

    if any(part in VERSION_CONTROL_METADATA_DIRS for part in normalized_parts):
        return True

    return normalized_parts[-1] in VERSION_CONTROL_METADATA_FILES


def _masked_like(value: Any, masked_text: str) -> Any:
    if isinstance(value, dict):
        masked = {str(key): masked_text for key in value.keys() if isinstance(key, str)}
        return masked or {"en": masked_text}
    return masked_text


def _mask_question_text(data: Dict[str, Any]) -> None:
    for question_num, item in enumerate(get_survey_item_map(data).values(), start=1):
        if not isinstance(item, dict):
            continue
        if "Description" in item:
            item["Description"] = _masked_like(item.get("Description"), f"Question {question_num}")
        if "QuestionText" in item:
            item["QuestionText"] = _masked_like(item.get("QuestionText"), "[MASKED]")


# Per-participant tabular files PRISM cannot rewrite: with anonymisation on they
# are left out of the ZIP (and reported) instead of shipping real IDs.
_UNANONYMIZABLE_EXTS = (".xlsx", ".xls", ".ods", ".sav", ".zsav", ".rds", ".rdata", ".parquet", ".feather")
_TEXT_EXTS = (".csv", ".txt", ".log", ".r", ".md", ".jsonl", ".yaml", ".yml")


def _full_ids(mapping: Dict[str, str]) -> Dict[str, str]:
    """The IDs that can be replaced anywhere: a bare ID such as ``1`` is also an answer, a run or a level."""
    return {original: new for original, new in mapping.items() if original.startswith("sub-")}


def anonymize_filename(filename: str, mapping: Dict[str, str]) -> str:
    """
    Replace participant IDs in filenames using the mapping.

    Args:
        filename: Original filename (e.g., "sub-001_ses-01_task-stroop_eeg.tsv")
        mapping: Dict mapping original_id → random_id

    Returns:
        Anonymized filename
    """
    return replace_participant_ids_in_text(filename, _full_ids(mapping))

    return replace_participant_ids_in_text(filename, mapping)


def collect_participant_ids(project_path: Path) -> Set[str]:
    """
    Collect all participant IDs from a project.

    Args:
        project_path: Path to PRISM project

    Returns:
        Set of participant IDs
    """
    participant_ids = set()

    # Check participants.tsv at project root
    participants_file = project_path / "participants.tsv"
    if participants_file.exists():
        import csv

        with open(participants_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                pid = row.get("participant_id", "")
                if pid:
                    participant_ids.add(pid)

    for item in project_path.iterdir():
        if item.is_dir() and item.name.startswith("sub-"):
            participant_ids.add(item.name)

    return participant_ids


def refuse_destination_inside_project(project_path: Path, destination: Path) -> None:
    """Raise ValueError when an export would be written into the project it copies (it would pack itself).

    ``samefile``, not a path comparison: macOS and Windows ignore case, and either side may be a symlink."""
    target = Path(destination).expanduser().resolve()
    if any(folder.exists() and folder.samefile(project_path) for folder in (target, *target.parents)):
        raise ValueError(f"The export destination is inside the project ({target}). Choose a folder outside it.")

_ID_COLUMNS = ("participant_id", "subject_id", "sub", "subject")


def is_private_file(rel_parts: tuple[str, ...]) -> bool:
    """A file no export contains: the pseudonym key, code maps, the import ledger (dates, tokens, answers) and session
    logs (absolute paths, user names). ``rel_parts`` is the path from the project root."""
    return (
        rel_parts[-1] in ("participants_mapping.json", "anonymization_map.json")
        or is_code_map(rel_parts)
        or rel_parts == IMPORT_LEDGER_PARTS
        or rel_parts[:2] == ("code", "logs")
    )


def _json_bytes(
    source_file: Path, participant_mapping: Dict[str, str], mask_questions: bool,
    scrub_mri_json: bool = False, scrub_mri_json_groups: Optional[Set[str]] = None,
) -> bytes:
    from src.anonymizer import update_intendedfor_paths

    try:
        data = json.loads(source_file.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise ValueError(f"{source_file} is not valid JSON: {exc}") from exc
    if participant_mapping:
        data = update_intendedfor_paths(data, _full_ids(participant_mapping))
    if scrub_mri_json:
        from src.mri_json_scrubber import detect_modality_from_path, is_mri_json_sidecar, scrub_sensitive_json_fields

        if is_mri_json_sidecar(source_file):
            data, _removed = scrub_sensitive_json_fields(
                data, modality=detect_modality_from_path(source_file), selected_groups=scrub_mri_json_groups
            )
    if isinstance(data, dict):
        drop_survey_date_sidecar(data)  # dates identify people; never exported
        if mask_questions:
            _mask_question_text(data)
    return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")


def _tsv_bytes(source_file: Path, participant_mapping: Dict[str, str]) -> bytes:
    # Line by line, not with a CSV reader: an open quote or an extra cell must not change the rest of the file.
    raw = source_file.read_bytes()
    try:
        text, encoding = drop_survey_date_tsv(raw.decode("utf-8")), "utf-8"
    except UnicodeDecodeError:
        text, encoding = raw.decode("latin-1"), "latin-1"
    # IDs also hide in other cells (e.g. scans.tsv `filename`).
    lines = replace_participant_ids_in_text(text, _full_ids(participant_mapping)).split("\n")
    bare = {
        original.removeprefix("sub-"): new.removeprefix("sub-")
        for original, new in sorted(participant_mapping.items(), key=lambda pair: pair[0].startswith("sub-"))
    }
    header = lines[0].rstrip("\r").split("\t")
    for column in (i for i, name in enumerate(header) if name in _ID_COLUMNS):
        for number, line in enumerate(lines[1:], start=1):
            cells = line.split("\t")
            if column < len(cells) and (label := cells[column].rstrip("\r")) in bare:
                cells[column] = cells[column].replace(label, bare[label], 1)
                lines[number] = "\t".join(cells)
    return "\n".join(lines).encode(encoding)


def _text_bytes(source_file: Path, participant_mapping: Dict[str, str]) -> Optional[bytes]:
    """The file with participant IDs replaced; ``None`` when it is not text."""
    ids = _full_ids(participant_mapping)
    known_text = source_file.name.lower().endswith(_TEXT_EXTS)
    if not known_text:
        with open(source_file, "rb") as f:
            if b"\0" in f.read(8192):
                return None
    raw = source_file.read_bytes()
    try:
        return replace_participant_ids_in_text(raw.decode("utf-8"), ids).encode("utf-8")
    except UnicodeDecodeError:
        if not known_text:
            return None  # binary: a replacement of another length would damage it
        return replace_participant_ids_in_text(raw.decode("latin-1"), ids).encode("latin-1")


def shareable_bytes(
    source_file: Path, participant_mapping: Dict[str, str], *, mask_questions: bool,
    scrub_mri_json: bool = False, scrub_mri_json_groups: Optional[Set[str]] = None,
) -> Optional[bytes]:
    """What an export writes instead of ``source_file``: IDs replaced, question texts masked, survey dates dropped.

    ``None``: the file is copied as it is. The ZIP, the folder and Git LFS exports and ``anonymize`` all ask here."""
    if source_file.name.endswith(".json"):
        return _json_bytes(source_file, participant_mapping, mask_questions, scrub_mri_json, scrub_mri_json_groups)
    if source_file.name.endswith(".tsv") and (participant_mapping or has_survey_date(source_file)):
        return _tsv_bytes(source_file, participant_mapping)
    return _text_bytes(source_file, participant_mapping) if participant_mapping else None


def names_a_participant(content: Optional[bytes], source_file: Path, participant_mapping: Dict[str, str]) -> bool:
    """Whether an exported file still shows a real ID: a label without ``sub-``, or an ID in a binary file's header.

    ponytail: only labels with letters and digits, 4+ characters (``01`` is everywhere), and 8 KB of a binary file."""
    if not participant_mapping:
        return False
    if content is None:
        with open(source_file, "rb") as f:
            content = f.read(8192)
    labels = [pid.removeprefix("sub-") for pid in participant_mapping]
    wanted = [label for label in labels if len(label) >= 4 and re.search("[A-Za-z]", label) and re.search("[0-9]", label)]
    names = [*_full_ids(participant_mapping), *wanted]
    if not names:
        return False
    pattern = "|".join(map(re.escape, names))
    return bool(re.search(rf"(?<![A-Za-z0-9])(?:{pattern})(?![A-Za-z0-9])".encode(), content))


def anonymize_folder(
    folder: Path, participant_mapping: Dict[str, str], *, mask_questions: bool,
    scrub_mri_json: bool = False, scrub_mri_json_groups: Optional[Set[str]] = None,
) -> Dict[str, list[str]]:
    """Turn an exported copy into a shareable one, in place; returns the files left out and those to check by hand."""
    folder = Path(folder)
    found: Dict[str, list[str]] = {"unanonymizable_files_skipped": [], "files_still_naming_participants": []}
    for root, dirs, files in os.walk(folder, topdown=False):
        for name in files:
            path = Path(root) / name
            if participant_mapping and name.lower().endswith(_UNANONYMIZABLE_EXTS):
                path.unlink()
                found["unanonymizable_files_skipped"].append(path.relative_to(folder).as_posix())
                continue
            content = shareable_bytes(
                path, participant_mapping, mask_questions=mask_questions,
                scrub_mri_json=scrub_mri_json, scrub_mri_json_groups=scrub_mri_json_groups,
            )
            if names_a_participant(content, path, participant_mapping):
                found["files_still_naming_participants"].append(
                    anonymize_filename(path.relative_to(folder).as_posix(), participant_mapping)  # its name from now on
                )
            if content is not None:
                path.chmod(0o644)  # git-annex content is copied read-only
                path.write_bytes(content)
        for name in (*files, *dirs):
            new_name = anonymize_filename(name, participant_mapping)
            if new_name != name and (Path(root) / name).exists():
                (Path(root) / name).rename(Path(root) / new_name)
    return {key: sorted(paths) for key, paths in found.items()}


def make_copy_shareable(
    project_path: Path, copy: Path, *, anonymize: bool, mask_questions: bool,
    scrub_mri_json: bool = False, scrub_mri_json_groups: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Make an exported ``copy`` of a project fit for sharing, in place; a copy that fails half-way is removed."""
    from src.anonymizer import create_participant_mapping, project_mapping_path

    result: Dict[str, Any] = {}
    try:
        strip_survey_dates_in_tree(copy)  # survey dates identify people
        if not (anonymize or mask_questions or scrub_mri_json):
            return {}
        mapping: Dict[str, str] = {}
        if anonymize and (participant_ids := collect_participant_ids(project_path)):
            mapping_file = project_mapping_path(project_path)
            mapping = create_participant_mapping(list(participant_ids), mapping_file, id_length=8)
            result["mapping_file"] = str(mapping_file)
        return {**result, **anonymize_folder(
            copy, mapping, mask_questions=mask_questions, scrub_mri_json=scrub_mri_json, scrub_mri_json_groups=scrub_mri_json_groups
        )}
    except BaseException as exc:  # also Ctrl+C: the copy still has real IDs
        remove_tree(copy, ignore_errors=True)
        if not isinstance(exc, Exception):
            raise
        raise ValueError(f"Could not anonymize the exported folder, so it was removed: {exc}") from exc


def anonymization_notes(stats: Dict[str, Any]) -> list[str]:
    """What the user must know about an anonymized export, in words."""
    notes = []
    if left_out := stats.get("unanonymizable_files_skipped"):
        more = f" (and {len(left_out) - 5} more)" if len(left_out) > 5 else ""
        notes.append(
            f"[WARN]  Left out {len(left_out)} file(s) that cannot be anonymized (.xlsx/.sav/...): "
            f"{', '.join(left_out[:5])}{more}. Convert them to .csv/.tsv, or export with anonymization off."
        )
    if naming := stats.get("files_still_naming_participants"):
        more = f" (and {len(naming) - 5} more)" if len(naming) > 5 else ""
        notes.append(
            f"[WARN]  {len(naming)} file(s) may still name a participant, check them before sharing: "
            f"{', '.join(naming[:5])}{more}"
        )
    return notes


def leaves_project(path: Path, project_root: Path) -> bool:
    """A link whose target is outside the project: an export would pack a file that is not part of the study.

    git-annex content is not outside (a nested project's lives in the parent's ``.git``), and a folder linked
    directly at the project root as ``sourcedata``, ``derivatives`` or ``sub-*`` is where the project keeps it."""
    path, root = Path(path), Path(project_root)
    if not path.is_symlink():
        return False
    if path.parent == root and path.is_dir() and (path.name in {"sourcedata", "derivatives"} or path.name.startswith("sub-")):
        return False
    target = path.resolve()
    if target.is_relative_to(root.resolve()):
        return False
    parts = target.parts
    if not (".git" in parts and "annex" in parts and "objects" in parts):
        return True
    owner = Path(*parts[: parts.index(".git")])  # only this project's or a parent dataset's annex
    return not root.resolve().is_relative_to(owner)


def outside_links(project_root: Path) -> list[str]:
    """Project-relative paths of the links that no export copies."""
    root = Path(project_root)
    found: list[str] = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {".git", ".datalad"}]
        found += [
            (Path(folder) / name).relative_to(root).as_posix()
            for name in (*dirs, *files)
            if leaves_project(Path(folder) / name, root)
        ]
    return sorted(found)


def outside_links_message(links: list[str]) -> str:
    more = f" (and {len(links) - 5} more)" if len(links) > 5 else ""
    return f"[WARN]  Never copied, because these links point outside the project: {', '.join(links[:5])}{more}"


def export_project(
    project_path: Path,
    output_zip: Path,
    anonymize: bool = True,
    mask_questions: bool = True,
    id_length: int = 8,
    deterministic: bool = True,
    include_derivatives: bool = True,
    include_sourcedata: bool = False,
    include_code: bool = True,
    include_analysis: bool = False,
    exclude_subjects: Optional[Set[str]] = None,
    exclude_sessions: Optional[Set[str]] = None,
    exclude_modalities: Optional[Set[str]] = None,
    exclude_acq: Optional[Dict[str, Set[str]]] = None,
    exclude_tasks: Optional[Dict[str, Set[str]]] = None,
    exclude_version_control_metadata: bool = False,
    scrub_mri_json: bool = False,
    scrub_mri_json_groups: Optional[Set[str]] = None,
    deface_anatomical_scans: bool = False,
    defacing_selected_variants: Optional[Set[str]] = None,
    clean_nifti_gzip_headers: bool = False,
    export_phenotype_bridge: bool = False,
    progress_callback=None,
    cancelled_flag=None,
) -> Dict[str, Any]:
    """
    Export a PRISM project as a ZIP file with optional anonymization.

    Args:
        project_path: Path to PRISM project
        output_zip: Path for output ZIP file
        anonymize: Whether to randomize participant IDs
        mask_questions: Whether to mask copyrighted question text
        id_length: Length of random ID part
        deterministic: Use deterministic random ID generation
        include_derivatives: Include derivatives/ folder
        include_sourcedata: Include sourcedata/ folder
        include_code: Include code/ folder
        include_analysis: Include analysis/ folder
        exclude_subjects: Exclude selected subject directories (for example, {"sub-002"})
        exclude_version_control_metadata: Strip Git/DataLad metadata from ZIP
        deface_anatomical_scans: Deface selected anatomical scans in an export-only copy
            before writing them into the ZIP archive.
        defacing_selected_variants: Optional anatomical variant filter for export-only
            defacing.
        clean_nifti_gzip_headers: Normalize .nii.gz GZIP headers (mtime/FNAME)
            in exported copies for privacy-safe sharing.
        export_phenotype_bridge: Additionally aggregate survey/ data into a
            vanilla BIDS phenotype/ directory in the export. This is a
            compatibility escape hatch, not PRISM's native format - it is
            lossy (instrument metadata like scale definitions is dropped).
        progress_callback: Optional callable(percent, message) for progress updates
        cancelled_flag: Optional threading.Event; set it to request cancellation

    Returns:
        Dict with export statistics
    """
    from src.anonymizer import create_participant_mapping, project_mapping_path

    def _report(percent: int, message: str) -> None:
        if progress_callback:
            progress_callback(percent, message)

    def _check_cancelled() -> None:
        if cancelled_flag and cancelled_flag.is_set():
            raise InterruptedError("Export cancelled by user")

    refuse_destination_inside_project(project_path, output_zip)
    ensure_git_excluded(project_path, *SENSITIVE_PATHS)
    _report(5, "Collecting participants...")
    _check_cancelled()

    if not anonymize:
        # Anonymized ids are always pure uppercase+digits (see
        # create_participant_mapping/generate_random_id below), so they
        # can never collide by case — this only matters for real ids
        # shipped as-is. A zip with real subject directories that differ
        # only by case (e.g. from a dataset created on a case-sensitive
        # filesystem, or via an importer that predates this check) is
        # internally consistent (zip entries are case-sensitive) but is a
        # time bomb for whoever extracts it on the case-insensitive
        # filesystem most desktops use by default — one directory would
        # silently overwrite the other on extraction with no error.
        normalized_exclusions_for_collision_check = {
            str(label).strip() for label in (exclude_subjects or set()) if str(label).strip()
        }
        ids_after_exclusion = collect_participant_ids(project_path) - normalized_exclusions_for_collision_check
        collision_message = describe_case_insensitive_id_collisions(ids_after_exclusion)
        if collision_message:
            raise ValueError(collision_message)

    participant_mapping = {}
    _saved_mapping_file: Optional[Path] = None
    if anonymize:
        participant_ids = collect_participant_ids(project_path)
        if participant_ids:
            # Save mapping to project's code/ directory (protected — not in ZIP).
            # create_participant_mapping() creates the parent directory automatically.
            _saved_mapping_file = project_mapping_path(project_path)
            participant_mapping = create_participant_mapping(
                list(participant_ids),
                _saved_mapping_file,
                id_length=id_length,
                deterministic=deterministic,
            )
            print(
                f"✓ Created anonymization mapping for {len(participant_mapping)} participants"
            )
            print(f"  Mapping saved to: {_saved_mapping_file}")
            print("  ⚠️  KEEP THIS FILE SECURE! It allows re-identification.")

    _report(10, "Scanning files...")
    _check_cancelled()

    # Decide which top-level folders to include
    folders_to_copy = {
        "derivatives": include_derivatives,
        "sourcedata": include_sourcedata,
        "code": include_code,
        "analysis": include_analysis,
    }

    normalized_exclude_subjects = {
        str(label).strip()
        for label in (exclude_subjects or set())
        if str(label).strip()
    }

    export_tree_root = project_path
    defacing_overlay_root: Optional[Path] = None
    defacing_workspace_root: Optional[Path] = None
    defacing_result: Optional[Dict[str, Any]] = None

    if deface_anatomical_scans:
        from src.datalad_execution import is_datalad_dataset
        from src.mri_json_scrubber import (
            deface_anatomical_scans as run_export_defacing,
            prepare_defacing_export_copy,
        )

        _report(12, "Preparing export-only MRI defacing...")
        _check_cancelled()

        defacing_workspace_root = Path(
            tempfile.mkdtemp(prefix="prism_export_defacing_")
        )
        use_full_export_copy = not exclude_version_control_metadata

        if use_full_export_copy and is_datalad_dataset(project_path):
            copy_summary = prepare_defacing_export_copy(
                project_path,
                defacing_workspace_root,
                selected_variants=defacing_selected_variants,
                excluded_subjects=exclude_subjects,
                excluded_sessions=exclude_sessions,
                preserve_datalad_metadata=True,
            )
            if not copy_summary.get("success"):
                raise RuntimeError(
                    str(
                        copy_summary.get("error")
                        or "Could not prepare DataLad-preserving export defacing copy."
                    )
                )
            export_tree_root = Path(
                str(copy_summary.get("target_path") or "")
            ).resolve(strict=False)
        elif use_full_export_copy:
            export_tree_root = defacing_workspace_root / project_path.name
            shutil.copytree(
                project_path,
                export_tree_root,
                symlinks=False,
                ignore=lambda folder, names: [n for n in names if leaves_project(Path(folder) / n, project_path)],
            )
        else:
            copy_summary = prepare_defacing_export_copy(
                project_path,
                defacing_workspace_root,
                selected_variants=defacing_selected_variants,
                excluded_subjects=exclude_subjects,
                excluded_sessions=exclude_sessions,
                preserve_datalad_metadata=False,
            )
            if not copy_summary.get("success"):
                raise RuntimeError(
                    str(
                        copy_summary.get("error")
                        or "Could not prepare export defacing overlay."
                    )
                )
            defacing_overlay_root = Path(
                str(copy_summary.get("target_path") or "")
            ).resolve(strict=False)

        defacing_target_root = export_tree_root if use_full_export_copy else defacing_overlay_root
        if defacing_target_root is None:
            raise RuntimeError("Export defacing target could not be prepared.")

        defacing_result = run_export_defacing(
            defacing_target_root,
            selected_variants=defacing_selected_variants,
            excluded_subjects=exclude_subjects,
            excluded_sessions=exclude_sessions,
        )
        if not defacing_result.get("success"):
            raise RuntimeError(
                str(
                    defacing_result.get("error")
                    or defacing_result.get("message")
                    or "Export-only MRI defacing failed."
                )
            )

    def _count_exportable_files(source_root: Path) -> int:
        total = 0
        for root, dirs, files in os.walk(source_root):
            rel_parts = Path(root).relative_to(source_root).parts
            if exclude_version_control_metadata:
                dirs[:] = [
                    dirname
                    for dirname in dirs
                    if not _is_version_control_metadata_path(rel_parts + (dirname,))
                ]
                files = [
                    filename
                    for filename in files
                    if not _is_version_control_metadata_path(rel_parts + (filename,))
                ]
            total += len(files)
        return total

    # Pre-count total files for accurate progress
    total_files = sum(
        _count_exportable_files(export_tree_root / folder_name)
        for folder_name, should_include in folders_to_copy.items()
        if should_include and (export_tree_root / folder_name).exists()
    )
    total_files += sum(
        _count_exportable_files(item)
        for item in export_tree_root.iterdir()
        if (
            item.is_dir()
            and item.name.startswith("sub-")
            and item.name not in normalized_exclude_subjects
        )
    )
    total_files = max(total_files, 1)

    stats: Dict[str, Any] = {
        "files_processed": 0,
        "files_anonymized": 0,
        "files_skipped_unfetched": 0,
        "unfetched_files": [],
        "unanonymizable_files_skipped": [],
        "files_still_naming_participants": [],
        "participant_count": len(participant_ids) if participant_mapping else 0,
        "mapping_file": str(_saved_mapping_file) if _saved_mapping_file else None,
    }
    if defacing_result is not None:
        stats["defacing"] = defacing_result

    def _resolve_export_source_file(source_file: Path) -> Path:
        if defacing_overlay_root is None:
            return source_file

        try:
            rel_path = source_file.relative_to(project_path)
        except ValueError:
            return source_file

        overlay_candidate = defacing_overlay_root / rel_path
        return overlay_candidate if overlay_candidate.exists() else source_file

    def _anon_arc_path(rel_parts: list) -> str:
        """Apply participant-ID replacement to every component of an arc path."""
        if not (anonymize and participant_mapping):
            return str(Path(*rel_parts))
        parts = [anonymize_filename(p, participant_mapping) for p in rel_parts]
        return str(Path(*parts))

    def _shareable(source_file: Path, arcname: str) -> Optional[bytes]:
        content = shareable_bytes(
            source_file, participant_mapping, mask_questions=mask_questions,
            scrub_mri_json=scrub_mri_json, scrub_mri_json_groups=scrub_mri_json_groups,
        )
        if names_a_participant(content, source_file, participant_mapping):
            stats["files_still_naming_participants"].append(Path(arcname).as_posix())
        return content

    def _fmt_size(path: Path) -> str:
        """Return human-readable size of a file, or empty string if unavailable."""
        try:
            b = path.stat().st_size
            if b >= 1_073_741_824:
                return f"{b / 1_073_741_824:.1f} GB"
            if b >= 1_048_576:
                return f"{b / 1_048_576:.1f} MB"
            return f"{b / 1024:.0f} KB"
        except OSError:
            return ""

    def _clean_nifti_gzip_bytes(source_file: Path) -> bytes:
        """Return .nii.gz payload with scrubbed GZIP header metadata.

        Sets mtime to 0 and removes embedded original filename (FNAME).
        If recompression fails, fall back to original file bytes.
        """
        try:
            with gzip.open(source_file, "rb") as gz_in:
                payload = gz_in.read()

            out_buffer = io.BytesIO()
            with gzip.GzipFile(
                filename="",
                mode="wb",
                fileobj=out_buffer,
                mtime=0,
            ) as gz_out:
                gz_out.write(payload)
            return out_buffer.getvalue()
        except Exception:
            return source_file.read_bytes()

    def _add_tree(
        zipf: zipfile.ZipFile,
        source_root: Path,
        arc_prefix: str,
        skip_subjects: Optional[Set[str]] = None,
        skip_sessions: Optional[Set[str]] = None,
        skip_modalities: Optional[Set[str]] = None,
        skip_acq: Optional[Dict[str, Set[str]]] = None,
        skip_tasks: Optional[Dict[str, Set[str]]] = None,
        subject_name: Optional[str] = None,
    ) -> None:
        """Walk source_root and write every file directly into zipf."""
        for root, _dirs, files in os.walk(source_root):
            _check_cancelled()
            rel_root = Path(root).relative_to(source_root)
            # Check if this path is under an excluded session or modality
            rel_parts = rel_root.parts
            current_subject, current_session, current_modality = _resolve_export_subject_scope(
                rel_parts,
                subject_name=subject_name,
                is_dir=True,
            )
            if exclude_version_control_metadata:
                _dirs[:] = [
                    dirname
                    for dirname in _dirs
                    if not _is_version_control_metadata_path(rel_parts + (dirname,))
                ]
                files = [
                    filename
                    for filename in files
                    if not _is_version_control_metadata_path(rel_parts + (filename,))
                ]
            if skip_subjects and current_subject and current_subject in skip_subjects:
                _dirs[:] = []
                continue
            if skip_sessions and current_session and current_session in skip_sessions:
                _dirs[:] = []  # prune subtree
                continue
            if skip_modalities and current_modality and current_modality in skip_modalities:
                _dirs[:] = []
                continue
            for filename in files:
                if is_private_file(Path(arc_prefix, *rel_parts, filename).parts):
                    continue
                _file_subject, _file_session, _cur_modality = _resolve_export_subject_scope(
                    rel_parts + (filename,),
                    subject_name=subject_name,
                    is_dir=False,
                )
                if skip_subjects and _file_subject and _file_subject in skip_subjects:
                    continue
                if skip_sessions and _file_session and _file_session in skip_sessions:
                    continue
                if skip_modalities and _cur_modality and _cur_modality in skip_modalities:
                    continue
                # Filter by acq- label if requested
                if skip_acq and _cur_modality and _cur_modality in skip_acq:
                    if _matches_excluded_acq_label(filename, skip_acq[_cur_modality]):
                        continue
                if skip_tasks and _cur_modality and _cur_modality in skip_tasks:
                    task_label = _extract_export_task_label(filename, _cur_modality)
                    if task_label and task_label in skip_tasks[_cur_modality]:
                        continue
                source_file = Path(root) / filename
                if leaves_project(source_file, export_tree_root):
                    continue
                resolved_source_file = _resolve_export_source_file(source_file)

                # DataLad-tracked projects can have git-annex symlinks whose
                # content was never `datalad get`-fetched locally (a broken
                # symlink). os.stat()/zipf.write() raise an unhandled,
                # uninformative FileNotFoundError on these — skip with a
                # clear record instead of crashing the whole export.
                if not resolved_source_file.exists():
                    stats["files_skipped_unfetched"] += 1
                    if len(stats["unfetched_files"]) < 50:
                        stats["unfetched_files"].append(
                            str((Path(rel_root) / filename).as_posix())
                        )
                    continue

                anonymizing = bool(anonymize and participant_mapping)
                if anonymizing and filename.lower().endswith(_UNANONYMIZABLE_EXTS):
                    stats["unanonymizable_files_skipped"].append(
                        Path(arc_prefix, rel_root, filename).as_posix()
                    )
                    continue

                stats["files_processed"] += 1

                # Build archive path with optional anonymisation
                parts = list(rel_parts) + [filename]
                arc_rel = _anon_arc_path(parts)
                arcname = f"{arc_prefix}/{arc_rel}" if arc_prefix else arc_rel

                anon_filename = (
                    anonymize_filename(filename, participant_mapping)
                    if (anonymize and participant_mapping)
                    else filename
                )
                if anon_filename != filename:
                    stats["files_anonymized"] += 1

                # Progress (10–85% range)
                done = stats["files_processed"]
                pct = 10 + int(75 * done / total_files)
                if done % 20 == 0:
                    size_str = _fmt_size(output_zip)
                    size_part = f" — {size_str}" if size_str else ""
                    _report(
                        min(pct, 84),
                        f"Exporting files... ({done} of {total_files}){size_part}",
                    )

                # Write to ZIP (no staging copy for binary files)
                content = _shareable(resolved_source_file, arcname)
                if content is not None:
                    zipf.writestr(arcname, content)
                    stats["files_anonymized"] += 1
                elif (
                    filename.lower().endswith(".nii.gz")
                    and clean_nifti_gzip_headers
                ):
                    zipf.writestr(
                        arcname, _clean_nifti_gzip_bytes(resolved_source_file)
                    )
                    stats["files_anonymized"] += 1
                else:
                    zipf.write(resolved_source_file, arcname)

    try:
        _report(15, "Building ZIP archive...")
        _check_cancelled()

        with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as zipf:

            # Optional folders (derivatives, code, analysis)
            for folder_name, should_include in folders_to_copy.items():
                if not should_include:
                    continue
                source_folder = export_tree_root / folder_name
                if not source_folder.exists() or leaves_project(source_folder, export_tree_root):
                    continue
                _report(15, f"Adding {folder_name}/...")
                _check_cancelled()
                _add_tree(
                    zipf,
                    source_folder,
                    folder_name,
                    skip_subjects=normalized_exclude_subjects or None,
                    skip_sessions=exclude_sessions or None,
                    skip_modalities=exclude_modalities or None,
                    skip_acq=exclude_acq or None,
                    skip_tasks=exclude_tasks or None,
                )

            # BIDS subject folders
            for item in sorted(export_tree_root.iterdir()):
                if not (item.is_dir() and item.name.startswith("sub-")):
                    continue
                if item.name in normalized_exclude_subjects:
                    continue
                arc_name = (
                    anonymize_filename(item.name, participant_mapping)
                    if (anonymize and participant_mapping)
                    else item.name
                )
                if arc_name != item.name:
                    stats["files_anonymized"] += 1
                _check_cancelled()
                _add_tree(
                    zipf,
                    item,
                    arc_name,
                    skip_subjects=normalized_exclude_subjects or None,
                    skip_sessions=exclude_sessions or None,
                    skip_modalities=exclude_modalities or None,
                    skip_acq=exclude_acq or None,
                    skip_tasks=exclude_tasks or None,
                    subject_name=item.name,
                )

            if export_phenotype_bridge:
                _report(87, "Building phenotype/ compatibility bridge...")
                _check_cancelled()
                from src.converters.phenotype_export import collect_phenotype_bridge_files

                phenotype_result = collect_phenotype_bridge_files(
                    export_tree_root,
                    exclude_subjects=normalized_exclude_subjects or None,
                    exclude_sessions=exclude_sessions or None,
                )
                for warning in phenotype_result.warnings:
                    print(f"  [phenotype export] {warning}")
                for phenotype_file in phenotype_result.files:
                    out_df = phenotype_file.dataframe.copy()
                    if anonymize and participant_mapping and "participant_id" in out_df.columns:
                        out_df["participant_id"] = out_df["participant_id"].map(
                            lambda v: participant_mapping.get(v, v)
                        )
                    tsv_bytes = out_df.to_csv(
                        sep="\t", index=False, lineterminator="\n"
                    ).encode("utf-8")
                    zipf.writestr(f"phenotype/{phenotype_file.name}.tsv", tsv_bytes)

                    sidecar = phenotype_file.sidecar
                    if mask_questions:
                        sidecar = json.loads(json.dumps(sidecar))
                        for column_name, item in sidecar.items():
                            if column_name in ("participant_id", "session_id"):
                                continue
                            if not isinstance(item, dict) or "Description" not in item:
                                continue
                            item["Description"] = _masked_like(
                                item.get("Description"), f"Question ({column_name})"
                            )
                    zipf.writestr(
                        f"phenotype/{phenotype_file.name}.json",
                        json.dumps(sidecar, indent=2, ensure_ascii=False).encode("utf-8"),
                    )
                    stats["files_processed"] += 2

            _report(88, "Adding root files...")
            _check_cancelled()

            # Root-level files: include all files so PRISM metadata/config is complete
            # (e.g., dataset_description.json, .prismrc.json, task-*_survey.json).
            for source_file in sorted(export_tree_root.iterdir()):
                if not source_file.is_file():
                    continue
                if exclude_version_control_metadata and _is_version_control_metadata_path(
                    (source_file.name,)
                ):
                    continue
                if is_private_file((source_file.name,)):
                    continue
                if leaves_project(source_file, export_tree_root):
                    continue
                # Avoid embedding the output archive when user writes into project root.
                if source_file.resolve() == output_zip.resolve():
                    continue
                filename = source_file.name
                if exclude_tasks and "survey" in exclude_tasks:
                    task_label = _extract_export_task_label(filename, "survey")
                    if task_label and task_label in exclude_tasks["survey"]:
                        continue
                if participant_mapping and filename.lower().endswith(_UNANONYMIZABLE_EXTS):
                    stats["unanonymizable_files_skipped"].append(filename)
                    continue
                arcname = anonymize_filename(filename, participant_mapping)
                content = _shareable(source_file, arcname)
                if content is not None:
                    zipf.writestr(arcname, content)
                elif filename.lower().endswith(".nii.gz") and clean_nifti_gzip_headers:
                    zipf.writestr(arcname, _clean_nifti_gzip_bytes(source_file))
                else:
                    zipf.write(source_file, arcname)
                stats["files_processed"] += 1

        final_size = _fmt_size(output_zip)
        size_part = f" ({final_size})" if final_size else ""
        stats["code_maps_left_out"] = find_code_map_files(project_path) if include_code else []
        if stats["code_maps_left_out"]:
            _report(99, left_out_message(stats["code_maps_left_out"]))
            print(left_out_message(stats["code_maps_left_out"]))
        stats["outside_links_left_out"] = outside_links(project_path)
        if stats["outside_links_left_out"]:
            _report(99, outside_links_message(stats["outside_links_left_out"]))
            print(outside_links_message(stats["outside_links_left_out"]))
        notes = anonymization_notes(stats)
        for note in notes:
            _report(99, note)
        _report(100, f"Export complete{size_part}")
        print(f"✓ Export complete: {output_zip}")
        print(f"  Processed {stats['files_processed']} files")
        for note in notes:
            print(f"  {note}")
        if anonymize:
            print(f"  Anonymized {stats['files_anonymized']} files/folders")
            if stats["mapping_file"]:
                print(f"  🔒 Mapping saved to: {stats['mapping_file']} (not in ZIP)")
            else:
                print("  🔒 No participants found; no mapping file written")

        return stats
    finally:
        if defacing_workspace_root is not None:
            remove_tree(defacing_workspace_root, ignore_errors=True)
