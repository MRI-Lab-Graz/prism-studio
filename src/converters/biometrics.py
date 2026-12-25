"""Biometrics data conversion helpers.

This module converts a tabular biometrics export (CSV/XLSX) into a minimal
PRISM/BIDS-style dataset structure that remains compatible with BIDS tools.

Assumptions (kept intentionally simple):
- Input data is "wide": one row per participant (optionally with a session column)
  and one column per biometrics variable.
- Biometrics templates exist in a library folder as `biometrics-<task>.json`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import re
import unicodedata


from src.cross_platform import describe_case_insensitive_id_collisions
from src.dataset_description import write_dataset_description
from src.converters.file_reader import (
    infer_tabular_kind as _infer_tabular_kind,
    read_tabular_file as _read_tabular_file,
)
from src.entity_rules import load_entity_rules
from src.participants_sessions import session_label
from src.code_maps import ProjectCodeMaps
from src.run_map import ImportRuns
from src.session_map import resolve_import_session
from src.subject_id_matching import build_subject_id_matcher
from src.text_sanitizer import trim_id_decimal
from src.utils.io import (
    project_name_keywords as _project_name_keywords,
    read_json as _read_json,
    write_json as _write_json,
)
from src.utils.naming import norm_key as _norm_key

# Sourced from app/schemas/stable/entities.schema.json (see src/entity_rules.py)
# rather than hardcoded here. Frozen at import on purpose: the suffix of an official modality, written by a
# converter that runs without a project.
_BIOMETRICS_SUFFIX = load_entity_rules().primary_suffix("biometrics")

_NON_ITEM_TOPLEVEL_KEYS: set[str] = {
    "Technical",
    "Study",
    "Metadata",
    "I18n",
    "LimeSurvey",
    "Scoring",
    "Normative",
}


@dataclass
class BiometricsConvertResult:
    id_column: str
    session_column: str | None
    tasks_included: list[str]
    unknown_columns: list[str]
    detected_sessions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # skipped rows and cleaned labels, for the preview/log


def _norm_col(s: str) -> str:
    return _norm_key(s)


def _find_col(df: "Any", candidates: set[str]) -> str | None:
    wanted = {_norm_col(c) for c in candidates}
    for c in list(df.columns):
        if _norm_col(c) in wanted:
            return str(c)
    return None


def _refuse_repeated_measurements(df, sub_ids, sessions, runs, task_to_items) -> None:
    """One file per participant, session, run and task: two rows with values for it would overwrite each other."""
    columns = {_norm_col(c): c for c in df.columns}
    repeated: list[str] = []
    for task, items in task_to_items.items():
        cells = df[[columns[_norm_col(i)] for i in items if _norm_col(i) in columns]]
        seen: set[tuple] = set()
        for sub_id, ses_id, run, row in zip(sub_ids, sessions, runs, cells.itertuples(index=False)):
            if not sub_id or all(str(v).strip().lower() in {"", "nan", "<na>"} for v in row):
                continue
            key = (sub_id, ses_id, run)
            if key in seen:
                repeated.append(f"{sub_id} {ses_id}{f' run-{run}' if run else ''} {task}")
            seen.add(key)
    if repeated:
        raise ValueError(
            f"More than one row for the same measurement: {', '.join(repeated[:5])}"
            f"{f' (and {len(repeated) - 5} more)' if len(repeated) > 5 else ''}. Keep one row each."
        )


def _normalize_sub_id(pid: str) -> str:
    pid = trim_id_decimal(pid)
    if not pid:
        return ""
    if pid.lower() == "nan":
        return ""
    # Normalize to NFC before stripping non-ASCII chars so a name like
    # "José" sanitizes the same way regardless of which Unicode
    # normalization form the source system used (see
    # ParticipantsConverter._normalize_participant_id for the full
    # rationale).
    pid = unicodedata.normalize("NFC", pid)
    label = pid[4:] if pid[:4].lower() == "sub-" else pid
    label = re.sub(r"[^A-Za-z0-9]+", "", label)
    if not label:
        return ""
    return f"sub-{label}"


def _normalize_ses_id(value: Any, *, default_session: str = "ses-1") -> str:
    ses = str(value).strip() if value is not None else ""
    if not ses or ses.lower() == "nan":
        return default_session
    label = ses[4:] if ses[:4].lower() == "ses-" else ses
    label = re.sub(r"[^A-Za-z0-9]+", "", label)
    if not label:
        return default_session
    return f"ses-{label}"


def _read_table_as_dataframe(
    *, input_path: Path, sheet: str | int | None = None
) -> "Any":
    kind = _infer_tabular_kind(input_path)
    if kind not in {"csv", "tsv", "xlsx", "sav", "rds", "rdata"}:
        raise ValueError(
            "Supported formats: .csv, .xlsx, .tsv, .sav, .rds, .rdata, .rda"
        )
    resolved_sheet: str | int = sheet if sheet is not None else 0
    result = _read_tabular_file(input_path, kind=kind, sheet=resolved_sheet)
    for w in result.warnings:
        import logging

        logging.getLogger(__name__).warning(w)
    return result.df


def _load_biometrics_library(
    library_dir: Path,
) -> tuple[dict[str, list[str]], dict[str, dict[str, Any]]]:
    """Return (task->items, task->template_json)."""
    task_to_items: dict[str, list[str]] = {}
    task_to_template: dict[str, dict[str, Any]] = {}

    for p in sorted(library_dir.glob("biometrics-*.json")):
        task = p.stem[len("biometrics-") :]
        if not task:
            continue
        try:
            data = _read_json(p)
        except Exception:
            continue

        items = [k for k in data.keys() if k not in _NON_ITEM_TOPLEVEL_KEYS]
        if not items:
            continue
        task_to_items[task] = items
        task_to_template[task] = data

    return task_to_items, task_to_template


def detect_biometrics_in_table(
    *,
    input_path: str | Path,
    library_dir: str | Path,
    sheet: str | int | None = None,
) -> list[str]:
    """Detect which biometrics tasks are present in the input table."""
    input_path = Path(input_path).resolve()
    library_dir = Path(library_dir).resolve()

    df = _read_table_as_dataframe(input_path=input_path, sheet=sheet)
    task_to_items, _ = _load_biometrics_library(library_dir)

    df_cols_norm = {_norm_col(c) for c in df.columns}

    detected_tasks: list[str] = []
    for task, items in task_to_items.items():
        # A task is detected if at least one of its items is present in the table (case-insensitive)
        if any(_norm_col(item) in df_cols_norm for item in items):
            detected_tasks.append(task)

    return sorted(detected_tasks)


def _project_session_ids(
    project_root: Path, labels: list[str], default_session: str
) -> tuple[dict[str, str], list[str]]:
    """Session folder per source label under the project's Timepoints rule (single: ses-1,
    multiple: the session map, raises for an unmapped label); without a project.json
    the label is only cleaned, as before. Also returns the warnings to report."""
    ids: dict[str, str] = {}
    warnings: list[str] = []
    for label in dict.fromkeys(labels):
        target, warning = resolve_import_session(project_root, label)
        ids[label] = f"ses-{target}" if target is not None else _normalize_ses_id(label, default_session=default_session)
        if warning:
            warnings.append(warning)
    return ids, warnings


def _run_column_names(df, task_items) -> set[str]:
    """The headers that may be the run column: not a measurement of this table ("run" can be a running time).

    The table's tasks are those with another of their items in it; without any, every template counts."""
    names = ("run", "run_id", "run_number", "run_nr")
    run_like = {_norm_col(n) for n in names}
    columns = {_norm_col(str(c)) for c in df.columns}
    items = [{_norm_col(i) for i in task} for task in task_items.values()]
    present = [task for task in items if (task - run_like) & columns] or items
    return {n for n in names if not any(_norm_col(n) in task for task in present)}


def _value_notes(df, participant_ids, task_to_template: dict, task_to_items: dict) -> list[str]:
    """Warnings for values the template does not allow (999, a comma decimal, text); they are imported as they are."""
    from src.cleaning_notes import shown_examples

    columns = {_norm_col(c): c for c in df.columns}
    out_of_range: list[str] = []
    not_numbers: list[str] = []
    for task, items in task_to_items.items():
        for item in items:
            definition = task_to_template[task].get(item)
            column = columns.get(_norm_col(item))
            if column is None or not isinstance(definition, dict):
                continue
            low, high = (_as_number(definition.get(key)) for key in ("MinValue", "MaxValue"))
            if low is None and high is None:
                continue  # the template does not say the item is a number
            for participant, value in zip(participant_ids, df[column]):
                text = str(value).strip()
                if not participant or text.lower() in {"", "n/a", "na", "nan", "none", "<na>"}:
                    continue
                number = _as_number(text)
                if number is None:
                    not_numbers.append(f"{participant} {item}={text}")
                elif (low is not None and number < low) or (high is not None and number > high):
                    out_of_range.append(f"{participant} {item}={text}")
    notes = []
    if out_of_range:
        notes.append(f"{len(out_of_range)} value(s) are outside the range of the template: {shown_examples(out_of_range)}. They are imported as they are.")
    if not_numbers:
        notes.append(f"{len(not_numbers)} value(s) are not a number (use a decimal point): {shown_examples(not_numbers)}. They are imported as they are.")
    return notes


def _as_number(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def convert_biometrics_table_to_prism_dataset(
    *,
    input_path: str | Path,
    library_dir: str | Path,
    output_root: str | Path,
    id_column: str | None = None,
    session_column: str | None = None,
    run_column: str | None = None,
    session: str | None = None,
    sheet: str | int | None = None,
    unknown: str = "warn",
    force: bool = False,
    name: str | None = None,
    authors: list[str] | None = None,
    default_session: str = "ses-1",
    tasks_to_export: list[str] | None = None,
    skip_participants: bool = False,
    existing_participant_ids: set[str] | None = None,
    id_overrides: dict[str, str] | None = None,
    project_root: str | Path | None = None,
) -> BiometricsConvertResult:
    """Convert biometrics CSV/XLSX (wide format) into a PRISM/BIDS-style dataset.

    Writes:
    - dataset_description.json
    - participants.tsv (optional, can be skipped with skip_participants=True)
    - task-<task>_biometrics.json (inherited sidecar, copied from library template)
    - sub-*/ses-*/biometrics/sub-*_ses-*_task-<task>_biometrics.tsv

    Args:
        project_root: The PRISM project the data belongs to (its session rule and code
            maps apply); default: ``output_root``. Give it when converting into a staging folder.
        skip_participants: If True, do not build participants.tsv from the data table (default: False); the converted subjects are listed in it either way
        existing_participant_ids: Canonical participant_id values already
            present in the target project's own participants.tsv (the
            ground truth). When a raw incoming id numerically matches
            exactly one of these after stripping leading zeros, the
            existing canonical id is used instead of building a new,
            differently-formatted subject folder for the same person.
            Unmatched ids fall back to the normal (uncoerced) id-building
            behavior -- this never invents padding for a participant that
            isn't already known to the project.

    unknown:
      - 'ignore': ignore unmapped columns
      - 'warn': collect unmapped columns in result
      - 'error': raise on any unmapped columns
    """

    input_path = Path(input_path).resolve()
    library_dir = Path(library_dir).resolve()
    output_root = Path(output_root).resolve()
    project_root = Path(project_root).resolve() if project_root else output_root

    if input_path.suffix.lower() not in {".csv", ".xlsx", ".tsv"}:
        raise ValueError("Biometrics input must be a .csv, .xlsx, or .tsv file")

    if not library_dir.exists() or not library_dir.is_dir():
        raise ValueError(f"Biometrics library path is not a directory: {library_dir}")

    if output_root.exists() and any(output_root.iterdir()):
        if not force:
            raise ValueError(f"Output directory is not empty: {output_root}")

    df = _read_table_as_dataframe(input_path=input_path, sheet=sheet)

    task_to_items, task_to_template = _load_biometrics_library(library_dir)
    if not task_to_items:
        raise ValueError(f"No biometrics-*.json templates found in: {library_dir}")

    all_task_items = task_to_items  # one row is one person, also for tasks not exported

    # Filter tasks if requested
    if tasks_to_export is not None:
        task_to_items = {t: i for t, i in task_to_items.items() if t in tasks_to_export}
        task_to_template = {
            t: temp for t, temp in task_to_template.items() if t in tasks_to_export
        }

    from src.cleaning_notes import refuse_repeated_columns

    refuse_repeated_columns(df.columns, [item for items in task_to_items.values() for item in items])

    # Detect columns
    col_pid = id_column or _find_col(
        df, {"participant_id", "participant", "subject", "sub"}
    )
    if not col_pid:
        raise ValueError(
            "Missing participant id column. Provide --id-column or include 'participant_id'."
        )

    col_ses = session_column or _find_col(df, {"session", "ses", "visit", "timepoint"})
    col_run = run_column or _find_col(df, _run_column_names(df, all_task_items))

    # Build mapping of known item columns (case-insensitive)
    all_item_cols_norm: dict[str, str] = {}
    for items in task_to_items.values():
        for item in items:
            all_item_cols_norm[_norm_col(item)] = item

    if not any(_norm_col(c) in all_item_cols_norm for c in df.columns):
        raise ValueError("No column matches an item of a biometrics template; nothing would be imported.")

    unknown_cols: list[str] = []
    for c in list(df.columns):
        c_str = str(c)
        c_norm = _norm_col(c_str)

        if c_str == col_pid or (col_ses and c_str == col_ses) or (col_run and c_str == col_run):
            continue
        if _norm_col(col_pid) == c_norm or any(c and _norm_col(c) == c_norm for c in (col_ses, col_run)):
            continue

        if c_norm in all_item_cols_norm:
            continue

        # Also ignore reserved keys
        if any(_norm_col(k) == c_norm for k in _NON_ITEM_TOPLEVEL_KEYS):
            continue
        unknown_cols.append(c_str)

    if unknown_cols and unknown == "error":
        raise ValueError(
            "Unmapped columns (not found in any biometrics template): "
            + ", ".join(unknown_cols)
        )

    effective_session = (
        None if session and str(session).strip().lower() == "all" else session
    )

    if effective_session:
        row_labels = [session_label(effective_session)]
    elif col_ses:
        row_labels = [session_label(v) for v in df[col_ses]]
    else:
        row_labels = [""]
    session_ids, session_warnings = _project_session_ids(project_root, row_labels, default_session)

    labels = row_labels if len(row_labels) == len(df) else row_labels[:1] * len(df)
    runs = ImportRuns(project_root)
    row_runs = [
        runs.resolve(value, session_ids[label].removeprefix("ses-"))
        for value, label in zip(df[col_run] if col_run else [None] * len(df), labels)
    ]
    runs.check()

    maps = ProjectCodeMaps.open(project_root, "biometrics", known_tasks=set(all_task_items))
    map_notes: list[str] = []
    if maps:
        columns = {_norm_col(c) for c in df.columns}
        file_tasks = [t for t, items in all_task_items.items() if any(_norm_col(i) in columns for i in items)]
        has_id = df[col_pid].notna() & df[col_pid].astype(str).str.strip().ne("")
        df.loc[has_id, col_pid] = maps.resolve_all(
            [
                (raw, file_tasks, session_ids[label], run)
                for raw, label, run, given in zip(df[col_pid], labels, row_runs, has_id)
                if given
            ]
        )
        map_notes = maps.notes()

    # A mapped participant is final; otherwise match the project's existing spelling.
    subject_id_match = build_subject_id_matcher(set() if maps else existing_participant_ids or set())

    def _resolve_sub_id(raw_value) -> str:
        normalized = _normalize_sub_id(raw_value)
        if not normalized:
            return normalized
        return subject_id_match(normalized) or normalized

    # Two participant ids differing only by case (e.g. 'sub-Ab'/'sub-ab')
    # would resolve to the identical on-disk directory on a case-insensitive
    # filesystem (default macOS/Windows): the second one written silently
    # overwrites the first's biometrics files with no error. Fail fast,
    # before any output is written, rather than allow that.
    normalized_ids = df[col_pid].astype(str).map(_resolve_sub_id)
    collision_message = describe_case_insensitive_id_collisions(
        [sid for sid in normalized_ids if sid]
    )
    if collision_message:
        raise ValueError(collision_message)

    from src.cleaning_notes import cleaning_note, missing_id_note

    raw_ids = list(df[col_pid])
    shown_ids = [(raw, sid) for raw, sid in zip(raw_ids, normalized_ids) if sid]
    raw_sessions = (
        [effective_session]
        if effective_session
        else [v for v in (df[col_ses] if col_ses else []) if str(v).strip() and str(v).strip().lower() != "nan"]
    )
    notes = [
        missing_id_note([n for n, sid in enumerate(normalized_ids, 1) if not sid]),
        cleaning_note([r for r, _ in shown_ids], [_normalize_sub_id(r) for r, _ in shown_ids], "participant ID", "sub-"),
        cleaning_note(raw_sessions, [session_ids[session_label(v)] for v in raw_sessions], "session label", "ses-"),
        *session_warnings,
        *map_notes,
        *_value_notes(df, normalized_ids, task_to_template, task_to_items),
    ]
    notes = [note for note in notes if note]

    row_sessions = [
        session_ids[row_labels[0] if effective_session or not col_ses else session_label(value)]
        for value in (df[col_ses] if col_ses else df[col_pid])
    ]
    _refuse_repeated_measurements(df, normalized_ids, row_sessions, row_runs, task_to_items)

    # Root files
    output_root.mkdir(parents=True, exist_ok=True)
    project_name, project_keywords = _project_name_keywords(output_root)
    dataset_description = {
        "Name": name or project_name or "PRISM Biometrics Dataset",
        "BIDSVersion": "1.8.0",
        "DatasetType": "raw",
        "Authors": authors or ["prism-studio"],
        "Keywords": project_keywords or ["psychology", "biometrics", "PRISM"],
        "GeneratedBy": [
            {
                "Name": "PRISM Biometrics Converter",
            }
        ],
    }
    # mirror=False: the default name above is a placeholder, not the project's name
    write_dataset_description(output_root, dataset_description, mirror=False)

    try:
        import pandas as pd
    except Exception as e:  # pragma: no cover
        raise RuntimeError("pandas is required for biometrics conversion") from e

    # participants.tsv (optional)
    if not skip_participants:
        participants = (
            df[col_pid]
            .astype(str)
            .map(_resolve_sub_id)
            .loc[lambda s: s.astype(str).str.len() > 0]
            .drop_duplicates()
            .sort_values()
        )
        pd.DataFrame({"participant_id": participants}).to_csv(
            output_root / "participants.tsv", sep="\t", index=False
        )

    tasks_included: list[str] = []
    sessions_written: list[str] = []

    # "all" is a sentinel meaning "auto-detect per row" (same convention as the
    # survey converter), not a literal session label.

    # Write inherited sidecars (dataset-level)
    for task, template in task_to_template.items():
        sidecar_path = output_root / f"task-{task}_{_BIOMETRICS_SUFFIX}.json"
        _write_json(sidecar_path, template)

    # Write per-row TSVs
    written: set[Path] = set()
    for row_number, (_, row) in enumerate(df.iterrows()):
        pid_raw = row.get(col_pid)
        sub_id = _resolve_sub_id(pid_raw)
        if not sub_id:
            continue

        ses_id = row_sessions[row_number]
        if ses_id not in sessions_written:
            sessions_written.append(ses_id)

        # Map dataframe columns to normalized names for easier lookup
        df_col_map = {_norm_col(c): c for c in df.columns}

        for task, items in task_to_items.items():
            values: dict[str, Any] = {}
            any_present = False
            for item in items:
                item_norm = _norm_col(item)
                if item_norm in df_col_map:
                    real_col = df_col_map[item_norm]
                    v = row.get(real_col)
                    if v is None or pd.isna(v):
                        values[item] = "n/a"
                    else:
                        values[item] = v
                        if str(v).strip() and str(v).lower() != "nan":
                            any_present = True
                else:
                    values[item] = "n/a"

            # If this task has no columns in the input at all, skip writing.
            if not any_present and not any(
                _norm_col(item) in df_col_map for item in items
            ):
                continue

            modality_dir = output_root / sub_id / ses_id / "biometrics"
            modality_dir.mkdir(parents=True, exist_ok=True)
            run_part = f"_run-{row_runs[row_number]}" if row_runs[row_number] else ""
            stem = f"{sub_id}_{ses_id}_task-{task}{run_part}_{_BIOMETRICS_SUFFIX}"
            out_tsv = modality_dir / f"{stem}.tsv"
            if not any_present and out_tsv in written:
                continue  # this row is about another task; keep the values already written
            written.add(out_tsv)
            pd.DataFrame([values], columns=items).to_csv(out_tsv, sep="\t", index=False)

            if task not in tasks_included:
                tasks_included.append(task)

    from src.modality_versions import pin_after_import
    from src.utils.io import register_subjects

    pin_after_import(output_root)
    register_subjects(output_root, normalized_ids)
    return BiometricsConvertResult(
        id_column=col_pid,
        session_column=col_ses,
        tasks_included=sorted(tasks_included),
        unknown_columns=(unknown_cols if unknown == "warn" else []),
        detected_sessions=sorted(sessions_written),
        notes=notes,
    )
