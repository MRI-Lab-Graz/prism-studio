"""Participants-related prism_tools command handlers."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Mapping, cast

import pandas as pd

from src.participants_backend import (
    apply_participants_merge,
    canonicalize_participants_schema_keys,
    convert_dataset_participants,
    export_participants_merge_conflicts_csv,
    find_identical_value_rows,
    format_identical_rows_warning,
    merge_neurobagel_schema_for_columns,
    merge_survey_selected_participants_schema,
    preview_dataset_participants,
    preview_participants_merge,
    save_participant_mapping,
)
from src.participant_data_checks import find_participant_data_problems
from src.participants_sessions import require_participant_id_column
from src.survey_library_resolution import resolve_survey_library
from src.participants_converter import ParticipantsConverter, load_participant_source
from src.participants_levels import (
    complete_from_template,
    from_limesurvey,
    resolve_limesurvey_sources,
)
from src.eligibility import load_criteria
from src.participants_sessions import find_repeat_conflicts, scope_to_session
from src.session_assignments import load_session_assignments, survey_id_of
from src.session_order import content_session_order
from src.participants_id_selection import resolve_participants_id_selection
from src.participants_paths import participants_mapping_candidates
from src.participant_columns import (
    _filter_participant_relevant_columns,
    _load_project_participant_filter_config,
)
from src.converters.file_reader import (
    expected_delimiter_for_suffix,
    normalize_separator_option,
)


_APP_ROOT = Path(__file__).resolve().parents[3]


def _resolve_project_root(project_arg: str | None) -> Path:
    project_text = str(project_arg or "").strip()
    if not project_text:
        return Path.cwd()

    project_path = Path(project_text).expanduser().resolve()
    if project_path.is_file():
        return project_path.parent
    return project_path


def _emit_json(payload: Mapping[str, object]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def _parse_json_object_option(raw_value: str | None, flag: str) -> dict:
    value = str(raw_value or "").strip()
    if not value:
        return {}
    try:
        payload = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON for {flag}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{flag} must decode to a JSON object")
    return payload


def _parse_neurobagel_schema(raw_value: str | None) -> dict:
    value = str(raw_value or "").strip()
    if not value:
        return {}
    try:
        payload = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON provided for --neurobagel-schema") from exc
    if not isinstance(payload, dict):
        raise ValueError("--neurobagel-schema must decode to a JSON object")
    return payload


def _parse_sheet(value: str | int | None):
    sheet = str(value if value is not None else "0").strip() or "0"
    return int(sheet) if sheet.isdigit() else sheet


def _load_participant_table(
    input_path: Path,
    *,
    sheet,
    separator_option: str,
    sessions_from_date: str | None = None,
    limesurvey: bool = False,
    id_column: str | None = None,
    decisions: dict | None = None,
    order: dict | None = None,
    project_root: Path | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    suffix = input_path.suffix.lower()
    if suffix not in {".xlsx", ".csv", ".tsv", ".lsa"}:
        raise ValueError("Supported formats: .xlsx, .csv, .tsv, .lsa")
    return load_participant_source(
        input_path,
        separator=expected_delimiter_for_suffix(suffix, separator_option),
        sheet=sheet,
        sessions_from_date=sessions_from_date,
        limesurvey=limesurvey,
        id_column=id_column,
        decisions=decisions,
        order=order,
        project_root=project_root,
    )


def _auto_detect_id_column(
    df: pd.DataFrame, suffix: str, explicit: str | None
) -> str | None:
    id_resolution = resolve_participants_id_selection(
        list(df.columns),
        suffix,
        explicit_id_column=explicit,
    )
    resolved = str(id_resolution.get("resolved_id_column") or "").strip()
    if resolved:
        return resolved

    explicit_id = str(explicit or "").strip()
    if not explicit_id and bool(id_resolution.get("id_selection_required")):
        return None

    suggested = str(id_resolution.get("suggested_id_column") or "").strip()
    return suggested or None


def _auto_participant_columns(df, id_column: str, project_root: Path) -> list[str]:
    """The columns Studio imports by default, chosen by the same function."""
    return _filter_participant_relevant_columns(
        df,
        id_column=id_column,
        library_path=resolve_survey_library(project_root, _APP_ROOT.parent),
        participant_filter_config=_load_project_participant_filter_config(project_root),
        include_template_columns=False,
        allow_nonrelevant_fallback=False,
    )


def _build_auto_participant_mapping(
    df: pd.DataFrame, id_column: str, project_root: Path
) -> dict[str, object]:
    mappings = {
        "participant_id": {
            "source_column": id_column,
            "standard_variable": "participant_id",
            "type": "string",
        }
    }
    for col in _auto_participant_columns(df, id_column, project_root):
        if col != id_column and col not in mappings:
            mappings[col] = {
                "source_column": col,
                "standard_variable": col,
                "type": "string",
            }
    return {
        "version": "1.0",
        "description": "Auto-generated participants mapping",
        "mappings": mappings,
    }


def _load_saved_participant_mapping(project_root: Path) -> dict | None:
    converter = ParticipantsConverter(project_root)
    for candidate in participants_mapping_candidates(project_root):
        if not (candidate.exists() and candidate.is_file()):
            continue
        mapping = converter.load_mapping_from_file(candidate)
        if mapping:
            return mapping
    return None


def _resolve_participant_mapping(
    project_root: Path,
    input_path: Path,
    *,
    sheet,
    separator_option: str,
    explicit_id_column: str | None,
    limesurvey: bool = False,
) -> dict[str, object]:
    mapping = _load_saved_participant_mapping(project_root)
    if mapping:
        return mapping

    df, _ = _load_participant_table(
        input_path,
        sheet=sheet,
        separator_option=separator_option,
        limesurvey=limesurvey,
        project_root=project_root,
    )
    id_column = _auto_detect_id_column(
        df,
        input_path.suffix.lower(),
        explicit_id_column,
    )
    if not id_column:
        raise ValueError(
            "Could not determine ID column and no mapping was found. Use --id-column to select it explicitly."
        )
    return _build_auto_participant_mapping(df, id_column, project_root)


def cmd_participants_detect_id(args) -> None:
    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}")
        sys.exit(1)

    separator_option = normalize_separator_option(getattr(args, "separator", None))
    df, _ = _load_participant_table(
        input_path,
        sheet=_parse_sheet(getattr(args, "sheet", 0)),
        separator_option=separator_option,
        limesurvey=getattr(args, "limesurvey", False),
    )
    columns = [str(c) for c in df.columns]
    id_resolution = resolve_participants_id_selection(
        columns, input_path.suffix.lower()
    )
    detected = (
        str(id_resolution.get("resolved_id_column") or "").strip()
        or str(id_resolution.get("suggested_id_column") or "").strip()
        or None
    )

    payload = {
        "id_found": bool(detected),
        "id_column": detected,
        "source_id_column": id_resolution.get("source_id_column"),
        "suggested_id_column": id_resolution.get("suggested_id_column"),
        "participant_id_column": id_resolution.get("participant_id_column"),
        "participant_id_found": bool(id_resolution.get("participant_id_found")),
        "id_selection_required": bool(id_resolution.get("id_selection_required")),
        "columns": columns,
    }
    if bool(getattr(args, "json", False)):
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"Detected ID column: {detected or '<none>'}")
        if payload["id_selection_required"]:
            print("Manual ID selection required (use --id-column).")
        print("Columns:", ", ".join(columns))


def cmd_participants_preview(args) -> None:
    mode = str(getattr(args, "mode", "file") or "file").strip().lower() or "file"
    if mode == "dataset":
        project_text = str(getattr(args, "project", "") or "").strip()
        if not project_text:
            print("Error: --project is required for dataset preview mode.")
            sys.exit(2)

        try:
            payload = preview_dataset_participants(
                _resolve_project_root(project_text),
                extract_from_survey=bool(getattr(args, "extract_from_survey", True)),
                extract_from_biometrics=bool(
                    getattr(args, "extract_from_biometrics", True)
                ),
            )
        except ValueError as exc:
            if bool(getattr(args, "json", False)):
                _emit_json({"error": str(exc)})
            else:
                print(f"Error: {exc}")
            sys.exit(2)

        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            sample_items = payload.get("participants")
            sample_participants = sample_items if isinstance(sample_items, list) else []
            print(f"Project: {project_text}")
            print(f"Participants: {payload['total_participants']}")
            print("Sample: " + ", ".join(str(item) for item in sample_participants))
        return

    if not getattr(args, "input", None):
        print("Error: --input is required for file preview mode.")
        sys.exit(2)

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}")
        sys.exit(1)

    project_root = _resolve_project_root(getattr(args, "project", None))
    separator_option = normalize_separator_option(getattr(args, "separator", None))
    sheet = _parse_sheet(getattr(args, "sheet", 0))
    sessions_from_date = getattr(args, "sessions_from_date", None)
    limesurvey = getattr(args, "limesurvey", False)
    try:
        df, load_warnings = _load_participant_table(
            input_path,
            sheet=sheet,
            separator_option=separator_option,
            sessions_from_date=sessions_from_date,
            limesurvey=limesurvey,
            id_column=getattr(args, "id_column", None),
            decisions=(
                load_session_assignments(project_root, survey_id_of(input_path))
                if sessions_from_date
                else None
            ),
            order=content_session_order(project_root) if sessions_from_date else None,
            project_root=project_root,
        )
        session_candidates, df = scope_to_session(
            df,
            getattr(args, "session_column", None) or "",
            getattr(args, "session", None) or "",
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(2)

    id_column = _auto_detect_id_column(
        df,
        input_path.suffix.lower(),
        getattr(args, "id_column", None),
    )
    if id_column:
        try:
            require_participant_id_column(list(df.columns), id_column, input_path.suffix.lstrip("."))
        except ValueError as exc:
            print(f"Error: {exc}")
            sys.exit(2)
    if not id_column:
        print(
            "Error: Could not determine ID column. Use --id-column to select it explicitly."
        )
        sys.exit(2)

    output_columns = _auto_participant_columns(df, id_column, project_root)

    converter = ParticipantsConverter(project_root)
    mapping = None
    for candidate in participants_mapping_candidates(project_root):
        if candidate.exists() and candidate.is_file():
            mapping = converter.load_mapping_from_file(candidate)
            if mapping:
                break

    if mapping and from_limesurvey(input_path, limesurvey):
        mapping = resolve_limesurvey_sources(mapping, list(df.columns))

    additional_columns: list[str] = []
    if isinstance(mapping, dict) and isinstance(mapping.get("mappings"), dict):
        for map_spec in mapping["mappings"].values():
            if not isinstance(map_spec, dict):
                continue
            source_col = str(map_spec.get("source_column") or "").strip()
            if source_col and source_col in df.columns:
                additional_columns.append(source_col)

    for col in additional_columns:
        if col not in output_columns:
            output_columns.append(col)

    preview_limit = int(getattr(args, "preview_limit", 20) or 20)
    preview_df = df[output_columns].head(preview_limit).astype(object)
    preview_df = preview_df.where(preview_df.notna(), None)

    payload = {
        "status": "success",
        "project_root": str(project_root),
        "input": str(input_path),
        "id_column": id_column,
        "columns": [str(c) for c in output_columns],
        "participant_count": len(df),
        "preview_rows": preview_df.to_dict(orient="records"),
        "session_candidates": session_candidates,
        "repeat_conflicts": find_repeat_conflicts(df, id_column, output_columns),
        "eligibility_criteria": load_criteria(str(project_root)),
    }
    identical_warning = format_identical_rows_warning(
        find_identical_value_rows(df[output_columns], id_column)
    )
    problems = find_participant_data_problems(df, id_column, output_columns)
    payload["data_errors"] = problems["errors"]
    payload["data_warnings"] = (
        load_warnings
        + problems["warnings"]
        + ([identical_warning] if identical_warning else [])
    )
    if bool(getattr(args, "json", False)):
        _emit_json(payload)
    else:
        print(f"Project: {project_root}")
        print(f"Input:   {input_path}")
        print(f"ID col:  {id_column}")
        print(f"Rows:    {len(df)}")
        print(f"Columns: {', '.join(output_columns)}")
        for warning in cast(list, payload["data_warnings"]):
            print(f"Warning: {warning}")
        for error in cast(list, payload["data_errors"]):
            print(f"Error: {error}")


def cmd_participants_convert(args) -> None:
    mode = str(getattr(args, "mode", "file") or "file").strip().lower() or "file"
    if mode == "dataset":
        project_text = str(getattr(args, "project", "") or "").strip()
        if not project_text:
            payload = cast(
                dict[str, object],
                {
                    "error": "--project is required for dataset convert mode.",
                    "log": [],
                },
            )
            if bool(getattr(args, "json", False)):
                _emit_json(payload)
            else:
                print(f"Error: {payload['error']}")
            sys.exit(2)

        project_root = _resolve_project_root(project_text)
        project_root.mkdir(parents=True, exist_ok=True)
        participants_tsv = project_root / "participants.tsv"
        participants_json = project_root / "participants.json"
        existing_files = []
        if participants_tsv.exists():
            existing_files.append(str(participants_tsv))
        if participants_json.exists():
            existing_files.append(str(participants_json))
        if existing_files and not bool(getattr(args, "force", False)):
            payload = cast(
                dict[str, object],
                {
                    "error": "Participant files already exist. Use --force to overwrite them.",
                    "existing_files": existing_files,
                    "log": [],
                },
            )
            if bool(getattr(args, "json", False)):
                _emit_json(payload)
            else:
                print(f"Error: {payload['error']}")
            sys.exit(2)

        log_entries: list[dict[str, str]] = []

        def log_msg(level: str, message: str) -> None:
            log_entries.append({"level": level, "message": message})

        try:
            log_msg("INFO", "Extracting participant data from dataset...")
            payload = convert_dataset_participants(
                project_root,
                neurobagel_schema=_parse_neurobagel_schema(
                    getattr(args, "neurobagel_schema", None)
                ),
                extract_from_survey=bool(getattr(args, "extract_from_survey", True)),
                extract_from_biometrics=bool(
                    getattr(args, "extract_from_biometrics", True)
                ),
                log_callback=log_msg,
            )
            payload["log"] = log_entries
        except ValueError as exc:
            payload = cast(dict[str, object], {"error": str(exc), "log": log_entries})
            if bool(getattr(args, "json", False)):
                _emit_json(payload)
            else:
                print(f"Error: {exc}")
            sys.exit(2)

        if bool(getattr(args, "json", False)):
            _emit_json(cast(dict[str, object], payload))
        else:
            log_items = payload.get("log")
            log_entries = log_items if isinstance(log_items, list) else []
            for entry in log_entries:
                if not isinstance(entry, dict):
                    continue
                message = str(entry.get("message") or "").strip()
                if message:
                    print(message)
        return

    if not getattr(args, "input", None):
        print("Error: --input is required for file convert mode.")
        sys.exit(2)

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}")
        sys.exit(1)

    project_root = _resolve_project_root(getattr(args, "project", None))
    project_root.mkdir(parents=True, exist_ok=True)
    output_path = project_root / "participants.tsv"

    separator_option = normalize_separator_option(getattr(args, "separator", None))
    try:
        mapping = _resolve_participant_mapping(
            project_root,
            input_path,
            sheet=_parse_sheet(getattr(args, "sheet", 0)),
            separator_option=separator_option,
            explicit_id_column=getattr(args, "id_column", None),
            limesurvey=getattr(args, "limesurvey", False),
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(2)

    converter = ParticipantsConverter(project_root)

    if output_path.exists() and not bool(getattr(args, "force", False)):
        print(
            f"Error: {output_path} already exists. Use --force to overwrite.",
        )
        sys.exit(2)

    success, df_out, messages = converter.convert_participant_data(
        input_path,
        mapping,
        output_file=output_path,
        reject_conflicting_repeats=True,
        session_column=getattr(args, "session_column", None),
        session_value=getattr(args, "session", None),
        sessions_from_date=getattr(args, "sessions_from_date", None),
        limesurvey=getattr(args, "limesurvey", False),
        split_sessions=bool(getattr(args, "split_sessions", False)),
    )

    neurobagel_schema = _parse_neurobagel_schema(
        getattr(args, "neurobagel_schema", None)
    )
    participants_json_path = project_root / "participants.json"
    if success and df_out is not None:
        participants_json_data = {
            col: {"Description": f"Participant {col}"} for col in df_out.columns
        }
        if neurobagel_schema:
            participants_json_data, _ = merge_neurobagel_schema_for_columns(
                participants_json_data,
                neurobagel_schema,
                list(df_out.columns),
            )
        complete_from_template(
            participants_json_data,
            input_path,
            project_root,
            df=df_out,
            limesurvey=getattr(args, "limesurvey", False),
        )
        participants_json_path.write_text(
            json.dumps(participants_json_data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    payload = cast(
        dict[str, object],
        {
            "success": bool(success),
            "project_root": str(project_root),
            "output": str(output_path),
            "metadata_output": str(participants_json_path) if success else None,
            "rows": int(len(df_out)) if df_out is not None else 0,
            "messages": messages,
        },
    )
    if bool(getattr(args, "json", False)):
        _emit_json(payload)
    else:
        for message in messages:
            print(message)
        if success:
            print(f"Wrote: {output_path}")
            print(f"Wrote: {participants_json_path}")

    if not success:
        sys.exit(1)


def cmd_participants_merge(args) -> None:
    if not getattr(args, "input", None):
        print("Error: --input is required.")
        sys.exit(2)

    project_text = str(getattr(args, "project", "") or "").strip()
    if not project_text:
        print("Error: --project is required.")
        sys.exit(2)

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}")
        sys.exit(1)

    project_root = _resolve_project_root(project_text)
    separator_option = normalize_separator_option(getattr(args, "separator", None))
    sheet = _parse_sheet(getattr(args, "sheet", 0))
    preview_limit = int(getattr(args, "preview_limit", 20) or 20)
    separator = expected_delimiter_for_suffix(
        input_path.suffix.lower(), separator_option
    )
    export_conflicts_csv = bool(getattr(args, "conflicts_csv", False))
    screening_text = getattr(args, "screening_only", None)
    screening_only_ids = (
        None
        if screening_text is None
        else [part.strip() for part in screening_text.split(",") if part.strip()]
    )

    if export_conflicts_csv and bool(getattr(args, "apply", False)):
        print("Error: --conflicts-csv cannot be combined with --apply.")
        sys.exit(2)

    if export_conflicts_csv and bool(getattr(args, "json", False)):
        print("Error: --conflicts-csv cannot be combined with --json.")
        sys.exit(2)

    try:
        mapping = _resolve_participant_mapping(
            project_root,
            input_path,
            sheet=sheet,
            separator_option=separator_option,
            explicit_id_column=getattr(args, "id_column", None),
            limesurvey=getattr(args, "limesurvey", False),
        )
    except ValueError as exc:
        payload = cast(dict[str, object], {"error": str(exc), "log": []})
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    neurobagel_schema = _parse_neurobagel_schema(
        getattr(args, "neurobagel_schema", None)
    )
    try:
        session_resolution = _parse_json_object_option(
            getattr(args, "session_resolution", None), "--session-resolution"
        )
        harmonization = _parse_json_object_option(
            getattr(args, "harmonization", None), "--harmonization"
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(2)

    if export_conflicts_csv:
        try:
            csv_text = export_participants_merge_conflicts_csv(
                project_root,
                input_path,
                mapping,
                separator=separator,
                sheet=sheet,
                preview_limit=preview_limit,
                neurobagel_schema=neurobagel_schema,
                session_resolution_decisions=session_resolution,
                sessions_from_date=getattr(args, "sessions_from_date", None),
                limesurvey=getattr(args, "limesurvey", False),
                harmonization_decisions=harmonization,
            )
        except ValueError as exc:
            print(f"Error: {exc}")
            sys.exit(2)

        sys.stdout.write(csv_text)
        return

    try:
        preview_payload = preview_participants_merge(
            project_root,
            input_path,
            mapping,
            separator=separator,
            sheet=sheet,
            preview_limit=preview_limit,
            neurobagel_schema=neurobagel_schema,
            session_resolution_decisions=session_resolution,
            sessions_from_date=getattr(args, "sessions_from_date", None),
            limesurvey=getattr(args, "limesurvey", False),
            harmonization_decisions=harmonization,
            screening_only_ids=screening_only_ids,
        )
    except ValueError as exc:
        payload = cast(dict[str, object], {"error": str(exc), "log": []})
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    if not bool(getattr(args, "apply", False)):
        if bool(getattr(args, "json", False)):
            _emit_json(preview_payload)
        else:
            print(f"Project: {project_root}")
            print(f"Input:   {input_path}")
            print(
                "Matched participants: "
                + str(preview_payload.get("matched_participant_count", 0))
            )
            print(
                "New participants:     "
                + str(preview_payload.get("new_participant_count", 0))
            )
            print(
                "Existing-only:        "
                + str(preview_payload.get("existing_only_participant_count", 0))
            )
            print(
                "Fillable values:      "
                + str(preview_payload.get("fillable_value_count", 0))
            )
            print(
                "Conflicts:            " + str(preview_payload.get("conflict_count", 0))
            )
            new_columns = preview_payload.get("new_columns", [])
            if new_columns:
                print(
                    "New columns:          "
                    + ", ".join(str(col) for col in new_columns)
                )
            for conflict in cast(
                list[dict[str, object]], preview_payload.get("conflicts", [])
            ):
                print(
                    "Conflict: "
                    + f"{conflict.get('participant_id')} {conflict.get('column')} "
                    + f"existing={conflict.get('existing_value')} incoming={conflict.get('incoming_value')}"
                )
        return

    if not bool(preview_payload.get("can_apply")):
        error_payload = dict(preview_payload)
        error_payload["error"] = (
            "Merge preview contains conflicting values. Resolve them before applying."
        )
        if bool(getattr(args, "json", False)):
            _emit_json(cast(dict[str, object], error_payload))
        else:
            print(f"Error: {error_payload['error']}")
            for conflict in cast(
                list[dict[str, object]], error_payload.get("conflicts", [])
            ):
                print(
                    "Conflict: "
                    + f"{conflict.get('participant_id')} {conflict.get('column')} "
                    + f"existing={conflict.get('existing_value')} incoming={conflict.get('incoming_value')}"
                )
        sys.exit(2)

    try:
        apply_payload = apply_participants_merge(
            project_root,
            input_path,
            mapping,
            separator=separator,
            sheet=sheet,
            preview_limit=preview_limit,
            neurobagel_schema=neurobagel_schema,
            session_resolution_decisions=session_resolution,
            sessions_from_date=getattr(args, "sessions_from_date", None),
            limesurvey=getattr(args, "limesurvey", False),
            harmonization_decisions=harmonization,
            screening_only_ids=screening_only_ids,
        )
    except ValueError as exc:
        payload = cast(dict[str, object], {"error": str(exc), "log": []})
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    if bool(getattr(args, "json", False)):
        _emit_json(apply_payload)
    else:
        print(f"Project: {project_root}")
        print(f"Input:   {input_path}")
        print("Merged participants.tsv successfully.")
        print(
            "Participants: "
            + str(apply_payload.get("merged_participant_count", 0))
            + " total"
        )
        backup_files = cast(list[str], apply_payload.get("backup_files", []))
        for backup_file in backup_files:
            print(f"Backup: {backup_file}")


def cmd_participants_copies(args) -> None:
    from src.subject_copies import find_subject_copies

    result = find_subject_copies(_resolve_project_root(getattr(args, "project", None)))
    if bool(getattr(args, "json", False)):
        _emit_json(result)
        return
    for pair in result["pairs"]:
        print(
            f"{pair['subject']} = {pair['same_as']}: {pair['similarity']:.0%} of {pair['shared']} shared answers "
            f"agree ({', '.join(pair['compared'])})"
        )
    print(f"{len(result['pairs'])} suspected copy(ies) among {result['subjects']} subject(s). "
          "A copy, or a coincidence: please check the source data.")


def cmd_participants_save_mapping(args) -> None:
    mapping_text = str(getattr(args, "mapping_json", "") or "").strip()
    if not mapping_text:
        payload = cast(
            dict[str, object], {"error": "--mapping-json is required.", "log": []}
        )
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    try:
        mapping = json.loads(mapping_text)
    except json.JSONDecodeError as exc:
        payload = cast(
            dict[str, object],
            {
                "error": f"Invalid JSON provided for --mapping-json: {exc}",
                "log": [],
            },
        )
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    if not isinstance(mapping, dict):
        payload = cast(
            dict[str, object],
            {"error": "--mapping-json must decode to a JSON object.", "log": []},
        )
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    project_text = str(getattr(args, "project", "") or "").strip()
    library_text = str(getattr(args, "library_path", "") or "").strip()

    try:
        result = save_participant_mapping(
            mapping,
            project_root=_resolve_project_root(project_text) if project_text else None,
            library_path=library_text or None,
        )
    except ValueError as exc:
        payload = cast(dict[str, object], {"error": str(exc), "log": []})
        if bool(getattr(args, "json", False)):
            _emit_json(payload)
        else:
            print(f"Error: {payload['error']}")
        sys.exit(2)

    payload = cast(
        dict[str, object],
        {
            "status": "success",
            "file_path": str(result["mapping_file"]),
            "library_source": str(result["library_source"]),
            "message": (
                f"Saved {Path(cast(str | Path, result['mapping_file'])).name}. "
                "This mapping is applied when you run Extract & Convert."
            ),
        },
    )
    if bool(getattr(args, "json", False)):
        _emit_json(payload)
    else:
        print(payload["message"])
        print(f"Wrote: {payload['file_path']}")


def cmd_participants_neurobagel_schema(args) -> None:
    """Fetch the Neurobagel controlled vocabulary and sample local
    participants.tsv columns — the CLI equivalent of the value the Studio
    GUI's Neurobagel widget adds beyond a raw --neurobagel-schema
    passthrough (audit item P2,
    docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md). The output is meant to
    inform hand-building a --neurobagel-schema payload for `participants
    convert`/`merge`/`save-mapping`, not to be passed to them directly."""
    from src.neurobagel import (
        augment_neurobagel_data,
        fetch_neurobagel_participants,
        sample_local_participant_columns,
    )

    project_root = Path(args.project).resolve()
    if not project_root.is_dir():
        print(f"Error: --project is not a directory: {project_root}")
        sys.exit(1)

    raw_vocab = fetch_neurobagel_participants()
    vocabulary = augment_neurobagel_data(raw_vocab)

    tsv_path = project_root / "participants.tsv"
    local_columns = sample_local_participant_columns(str(tsv_path))

    payload = {"vocabulary": vocabulary, "local_columns": local_columns}

    output_path = getattr(args, "output", None)
    if output_path:
        Path(output_path).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if not bool(getattr(args, "json", False)):
            print(f"✅ Wrote Neurobagel schema data to {output_path}")
            print(
                f"   Local columns found: {', '.join(sorted(local_columns)) or '(none)'}"
            )
        return

    if bool(getattr(args, "json", False)):
        _emit_json(payload)
        return

    print(f"Local participants.tsv columns: {', '.join(sorted(local_columns)) or '(none)'}")
    print(f"Vocabulary properties: {', '.join(sorted(vocabulary.get('properties', {})))}")
    print("Use --output to write the full JSON, or --json for machine-readable output.")


def cmd_participants_save_schema(args) -> None:
    """Save a participants.json schema into a project, canonicalizing
    participant-ID-like fields into one 'participant_id' key — the CLI
    equivalent of the Studio GUI's Neurobagel widget "Save Annotations"
    action (audit item P2,
    docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md)."""
    as_json = bool(getattr(args, "json", False))
    project_root = Path(args.project).resolve()
    if not project_root.is_dir():
        print(f"Error: --project is not a directory: {project_root}")
        sys.exit(1)

    participants_path = project_root / "participants.json"

    survey_selected_path = getattr(args, "survey_selected_schema", None)
    if survey_selected_path:
        schema_path = Path(survey_selected_path).resolve()
        if not schema_path.exists():
            print(f"Error: --survey-selected-schema not found: {schema_path}")
            sys.exit(1)
        try:
            selected_schema = json.loads(schema_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"Error: --survey-selected-schema is not valid JSON: {exc}")
            sys.exit(1)
        if not isinstance(selected_schema, dict):
            print("Error: --survey-selected-schema must decode to a JSON object")
            sys.exit(1)

        existing_schema: dict = {}
        if participants_path.exists():
            try:
                existing_schema = json.loads(
                    participants_path.read_text(encoding="utf-8")
                )
            except json.JSONDecodeError as exc:
                print(f"Error: could not read existing participants.json: {exc}")
                sys.exit(1)
            if not isinstance(existing_schema, dict):
                existing_schema = {}

        schema = merge_survey_selected_participants_schema(
            existing_schema=existing_schema,
            selected_schema=selected_schema,
        )
    else:
        schema_path_raw = getattr(args, "schema_json", None)
        if not schema_path_raw:
            print("Error: either --schema-json or --survey-selected-schema is required")
            sys.exit(1)
        schema_path = Path(schema_path_raw).resolve()
        if not schema_path.exists():
            print(f"Error: --schema-json not found: {schema_path}")
            sys.exit(1)
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"Error: --schema-json is not valid JSON: {exc}")
            sys.exit(1)
        if not isinstance(schema, dict):
            print("Error: --schema-json must decode to a JSON object")
            sys.exit(1)

    schema = canonicalize_participants_schema_keys(schema)

    if "participant_id" not in schema:
        schema = {
            "participant_id": {"Description": "Unique participant identifier"},
            **schema,
        }
    elif isinstance(schema.get("participant_id"), dict):
        description = str(schema["participant_id"].get("Description") or "").strip()
        if not description:
            schema["participant_id"]["Description"] = "Unique participant identifier"

    participants_path.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if as_json:
        _emit_json(
            {
                "success": True,
                "path": str(participants_path),
                "fields": list(schema.keys()),
            }
        )
        return

    print(f"✅ Saved {participants_path}")
    print(f"   Fields: {', '.join(schema.keys())}")


def cmd_participants_fix_bids(args) -> None:
    """Make a participants.tsv BIDS-friendly (numeric columns, numeric sex codes
    to M/F/O), matching the Studio GUI's 'Fix participants.tsv for BIDS' action."""
    from src.participants_bids_fix import fix_participants_tsv

    as_json = bool(getattr(args, "json", False))
    try:
        result = fix_participants_tsv(args.file, dry_run=bool(getattr(args, "dry_run", False)))
    except (OSError, ValueError) as error:
        if as_json:
            _emit_json({"success": False, "error": str(error)})
        else:
            print(f"Error: {error}")
        sys.exit(1)

    if as_json:
        _emit_json(result)
        return
    print(result["message"])
    for change in result["changes"]:
        print(f"  - {change['column']}: {change['type']}")
