"""Dataset-related prism_tools command handlers."""

from __future__ import annotations

import json
import shutil
import sys
import re
import unicodedata
from pathlib import Path

from src.converters.file_reader import read_tabular_file
from src.converters.excel_to_biometrics import process_excel_biometrics
from src.cross_platform import describe_case_insensitive_id_collisions
from src.maintenance.project_metadata_cleanup import (
    cleanup_project_metadata,
    cleanup_project_metadata_tree,
)
from src.bids_entity_rewriter import BidsEntityRewriter
from src.repo_rewrite_datalad_runner import (
    RewriteCancelledError,
    TrackedRewriteError,
    apply_entity_rewrite,
    apply_run_renumbering,
    apply_session_rewrite,
    apply_subject_rewrite,
    undo_last_operation,
)
from src.run_renumberer import RunRenumberer
from src.session_code_rewriter import SessionCodeRewriter
from src.subject_code_rewriter import SubjectCodeRewriter
from src.undo_log import UndoLog
from src.utils.io import ensure_dir as _ensure_dir
from src.utils.io import read_json as _read_json
from src.utils.io import write_json as _write_json
from typing import NoReturn


_REWRITE_LOG_PREFIXES = {
    "error": "✗",
    "warning": "⚠",
    "success": "✓",
    "step": "→",
}


def _exit_with_error(as_json: bool, message: str, code: int = 1, **extra) -> NoReturn:
    if as_json:
        print(json.dumps({"success": False, "error": message, **extra}, indent=2))
    else:
        print(f"Error: {message}")
    sys.exit(code)


def _confirmed(args, as_json: bool, question: str) -> bool:
    if getattr(args, "yes", False) or as_json:
        return True
    return input(f"{question} [y/N] ").strip().lower() in {"y", "yes"}


def _rewrite_logger(as_json: bool):
    def on_log(message: str, level: str) -> None:
        if not as_json:
            print(f"{_REWRITE_LOG_PREFIXES.get(level, ' ')} {message}")

    return on_log


def _run_tracked_rewrite(as_json: bool, apply, *apply_args, **apply_kwargs) -> dict:
    try:
        return apply(*apply_args, **apply_kwargs)
    except RewriteCancelledError as error:
        _exit_with_error(as_json, str(error), code=130, cancelled=True)
    except TrackedRewriteError as error:
        _exit_with_error(as_json, str(error), log=error.log)
    except ValueError as error:
        _exit_with_error(as_json, str(error))


def cmd_dataset_rename_sessions(args) -> None:
    """Rename session labels across a dataset (DataLad-aware), matching the
    Studio GUI's File Management session rewrite. Labels are rewritten only by
    the given rule, never zero-padded or otherwise normalized."""
    as_json = bool(getattr(args, "json", False))
    project_root = Path(args.project).resolve()
    rule = dict(
        example_session=args.example_session,
        keep_fragment=args.keep_fragment,
        add_text=args.add_text,
        add_position=args.add_position,
        allow_many_to_one=args.allow_many_to_one,
    )

    try:
        preview = SessionCodeRewriter(project_root).preview(**rule)
    except ValueError as error:
        _exit_with_error(as_json, str(error))

    if preview.get("conflicts"):
        if not as_json:
            print("Cannot proceed — conflicts detected:")
            for conflict in preview["conflicts"]:
                print(f"  - {conflict}")
        _exit_with_error(as_json, "Session rewrite has conflicts", conflicts=preview["conflicts"])

    mapping_count = int(preview.get("mapping_count") or 0)
    if mapping_count == 0 or getattr(args, "dry_run", False):
        if as_json:
            print(json.dumps({"success": True, "applied": False, **preview}, indent=2))
        elif mapping_count == 0:
            print(f"No session labels require renaming in {project_root}.")
        else:
            print("Dry run — no changes applied. Mapping:")
            for old_session, new_session in sorted(preview.get("mapping", {}).items()):
                print(f"  {old_session} -> {new_session}")
        return

    if not _confirmed(args, as_json, f"Apply this rename to {mapping_count} session label(s) in {project_root}?"):
        print("Aborted.")
        return

    result = _run_tracked_rewrite(
        as_json, apply_session_rewrite, project_root, **rule, on_log=_rewrite_logger(as_json)
    )
    if as_json:
        print(json.dumps({"success": True, **result}, indent=2))
    else:
        print(f"Done: {result.get('mapping_count', mapping_count)} session mapping(s) applied.")


def cmd_dataset_renumber_runs(args) -> None:
    """Close gaps in run-XX sequences (e.g. run-01, run-03 -> run-01, run-02),
    DataLad-aware, matching the Studio GUI's File Management run renumbering."""
    as_json = bool(getattr(args, "json", False))
    project_root = Path(args.project).resolve()

    try:
        preview = RunRenumberer(project_root).preview()
    except ValueError as error:
        _exit_with_error(as_json, str(error))

    renames = [rename for group in preview["groups"] for rename in group["renames"]]
    if not renames or getattr(args, "dry_run", False):
        if as_json:
            print(json.dumps({"success": True, **preview}, indent=2))
        elif not renames:
            print(f"No run gaps found in {project_root}.")
        else:
            print("Dry run — no changes applied. Renames:")
            for rename in renames:
                print(f"  {rename['from']} -> {rename['to']}")
        return

    if not _confirmed(args, as_json, f"Rename {len(renames)} file(s) in {project_root}?"):
        print("Aborted.")
        return

    result = _run_tracked_rewrite(
        as_json, apply_run_renumbering, project_root, on_log=_rewrite_logger(as_json)
    )
    if as_json:
        print(json.dumps({"success": True, **result}, indent=2))
    else:
        print(f"Done: {len(renames)} file(s) renamed.")


def cmd_dataset_undo(args) -> None:
    """Reverse the most recent undoable File Management operation, matching the
    Studio GUI's 'Undo Last Operation'."""
    as_json = bool(getattr(args, "json", False))
    project_root = Path(args.project).resolve()

    entry = UndoLog(project_root).peek_last()
    if entry is None:
        _exit_with_error(as_json, "Nothing to undo.")

    description = entry.get("description") or entry.get("kind")
    if getattr(args, "dry_run", False):
        if as_json:
            print(json.dumps({"success": True, "applied": False, "last_operation": entry}, indent=2))
        else:
            print(f"Would undo: {description}")
        return

    if not _confirmed(args, as_json, f"Undo '{description}' in {project_root}?"):
        print("Aborted.")
        return

    result = _run_tracked_rewrite(
        as_json, undo_last_operation, project_root, on_log=_rewrite_logger(as_json)
    )
    if as_json:
        print(json.dumps({"success": True, **result}, indent=2))
    else:
        print(f"Done: undid {description}.")


def cmd_dataset_rename_subjects(args) -> None:
    """Rename subject IDs across a dataset: DataLad-aware (one commit per
    subject when tracked), with live progress instead of one opaque batch."""
    as_json = bool(getattr(args, "json", False))
    project_root = Path(args.project).resolve()
    rewriter = SubjectCodeRewriter(project_root)

    try:
        preview = rewriter.preview(
            mode=args.mode,
            example_subject=args.example_subject,
            keep_fragment=args.keep_fragment,
            add_text=args.add_text,
            add_position=args.add_position,
            allow_many_to_one=args.allow_many_to_one,
        )
    except ValueError as error:
        if as_json:
            print(json.dumps({"success": False, "error": str(error)}, indent=2))
        else:
            print(f"Error: {error}")
        sys.exit(1)

    if preview.get("conflicts"):
        if as_json:
            print(json.dumps({"success": False, **preview}, indent=2))
        else:
            print("Cannot proceed — conflicts detected:")
            for conflict in preview["conflicts"]:
                print(f"  - {conflict}")
        sys.exit(1)

    mapping_count = int(preview.get("mapping_count") or 0)
    if mapping_count == 0:
        if as_json:
            print(json.dumps({"success": True, "applied": False, **preview}, indent=2))
        else:
            print(f"No subject IDs require renaming in {project_root}.")
        return

    if not as_json:
        rule = preview.get("rule")
        if rule:
            print(f"Rule: {rule}")
        print(
            f"{mapping_count} subject mapping(s), "
            f"{preview.get('directory_rename_count', 0)} folder rename(s), "
            f"{preview.get('file_rename_count', 0)} filename rename(s), "
            f"{preview.get('text_update_count', 0)} metadata text update(s)."
        )

    if getattr(args, "dry_run", False):
        if as_json:
            print(json.dumps({"success": True, "applied": False, **preview}, indent=2))
        else:
            print("Dry run — no changes applied. Mapping:")
            for old_subject, new_subject in sorted(preview.get("mapping", {}).items()):
                print(f"  {old_subject} -> {new_subject}")
        return

    if not getattr(args, "yes", False) and not as_json:
        confirmation = input(
            f"Apply this rename to {mapping_count} subject(s) in {project_root}? [y/N] "
        ).strip().lower()
        if confirmation not in {"y", "yes"}:
            print("Aborted.")
            return

    def on_log(message: str, level: str) -> None:
        if as_json:
            return
        prefix = _REWRITE_LOG_PREFIXES.get(level, " ")
        print(f"{prefix} {message}")

    def on_subject_progress(done: int, total: int) -> None:
        if as_json:
            return
        print(f"[{done}/{total}] subject group(s) complete")

    try:
        result = apply_subject_rewrite(
            project_root,
            mode=args.mode,
            example_subject=args.example_subject,
            keep_fragment=args.keep_fragment,
            add_text=args.add_text,
            add_position=args.add_position,
            allow_many_to_one=args.allow_many_to_one,
            on_log=on_log,
            on_subject_progress=on_subject_progress,
        )
    except RewriteCancelledError as error:
        if as_json:
            print(json.dumps({"success": False, "cancelled": True, "error": str(error)}, indent=2))
        else:
            print(f"Cancelled: {error}")
        sys.exit(130)
    except TrackedRewriteError as error:
        if as_json:
            print(json.dumps({"success": False, "error": str(error), "log": error.log}, indent=2))
        else:
            print(f"Error: {error}")
        sys.exit(1)

    if as_json:
        print(json.dumps({"success": True, **result}, indent=2))
    else:
        print(
            f"Done: {result.get('mapping_count', 0)} subject mapping(s), "
            f"{result.get('directory_rename_count', 0)} folder rename(s), "
            f"{result.get('file_rename_count', 0)} filename rename(s) applied."
        )


def cmd_dataset_rewrite_entities(args) -> None:
    """Rename or delete a non-subject BIDS entity (task/acq/run/ses/etc.)
    across a dataset's filenames — DataLad-aware, mirroring the Studio
    GUI's File Management -> "Edit BIDS Filename Parts" action (previously
    only reachable from the GUI; see
    docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md, P1-7). Renaming the
    `sub` entity is intentionally not supported here — use `dataset
    rename-subjects` for that."""
    as_json = bool(getattr(args, "json", False))
    project_root = Path(args.project).resolve()
    rewriter = BidsEntityRewriter(project_root)

    if getattr(args, "list_modalities", False):
        modalities = rewriter.list_modalities()
        if as_json:
            print(json.dumps({"success": True, "available_modalities": modalities}, indent=2))
        else:
            print("Available modalities:")
            for modality in modalities:
                print(f"  - {modality}")
        return

    if getattr(args, "list_entities", False):
        if not args.modality:
            print("Error: --modality is required with --list-entities")
            sys.exit(1)
        entities = rewriter.list_entities(args.modality)
        entity_values = rewriter.list_entity_values(args.modality)
        if as_json:
            print(
                json.dumps(
                    {
                        "success": True,
                        "modality": args.modality,
                        "available_entities": entities,
                        "entity_values": entity_values,
                    },
                    indent=2,
                )
            )
        else:
            print(f"Available entities for modality '{args.modality}':")
            for entity in entities:
                values = entity_values.get(f"_{entity}", [])
                print(f"  - _{entity}: {', '.join(values) if values else '(no values found)'}")
        return

    if not args.modality or not args.entity:
        print("Error: --modality and --entity are required (or use --list-modalities/--list-entities)")
        sys.exit(1)

    try:
        preview = rewriter.preview(
            modality=args.modality,
            entity=args.entity,
            operation=args.operation,
            current_value=args.current_value,
            replacement=args.replacement,
        )
    except ValueError as error:
        if as_json:
            print(json.dumps({"success": False, "error": str(error)}, indent=2))
        else:
            print(f"Error: {error}")
        sys.exit(1)

    if preview.get("conflicts"):
        if as_json:
            print(json.dumps({"success": False, **preview}, indent=2))
        else:
            print("Cannot proceed — conflicts detected:")
            for conflict in preview["conflicts"]:
                print(f"  - {conflict}")
        sys.exit(1)

    rename_count = int(preview.get("rename_count") or 0)
    if rename_count == 0:
        if as_json:
            print(json.dumps({"success": True, "applied": False, **preview}, indent=2))
        else:
            print(f"No files match {preview.get('entity')} in {project_root}.")
        return

    if not as_json:
        print(
            f"{rename_count} filename rename(s), "
            f"{preview.get('text_update_count', 0)} metadata text update(s)."
        )

    if getattr(args, "dry_run", False):
        if as_json:
            print(json.dumps({"success": True, "applied": False, **preview}, indent=2))
        else:
            print("Dry run — no changes applied. Renames:")
            for entry in preview.get("renames", []):
                print(f"  {entry['from']} -> {entry['to']}")
        return

    if not getattr(args, "yes", False) and not as_json:
        confirmation = (
            input(
                f"Apply this rewrite to {rename_count} file(s) in {project_root}? [y/N] "
            )
            .strip()
            .lower()
        )
        if confirmation not in {"y", "yes"}:
            print("Aborted.")
            return

    def on_log(message: str, level: str) -> None:
        if as_json:
            return
        prefix = _REWRITE_LOG_PREFIXES.get(level, " ")
        print(f"{prefix} {message}")

    try:
        result = apply_entity_rewrite(
            project_root,
            modality=args.modality,
            entity=args.entity,
            operation=args.operation,
            current_value=args.current_value,
            replacement=args.replacement,
            on_log=on_log,
        )
    except RewriteCancelledError as error:
        if as_json:
            print(json.dumps({"success": False, "cancelled": True, "error": str(error)}, indent=2))
        else:
            print(f"Cancelled: {error}")
        sys.exit(130)
    except TrackedRewriteError as error:
        if as_json:
            print(json.dumps({"success": False, "error": str(error), "log": error.log}, indent=2))
        else:
            print(f"Error: {error}")
        sys.exit(1)
    except ValueError as error:
        if as_json:
            print(json.dumps({"success": False, "error": str(error)}, indent=2))
        else:
            print(f"Error: {error}")
        sys.exit(1)

    if as_json:
        print(json.dumps({"success": True, **result}, indent=2))
    else:
        print(
            f"Done: {result.get('rename_count', 0)} filename rename(s), "
            f"{result.get('text_update_count', 0)} metadata text update(s) applied."
        )


def cmd_dataset_cleanup_project_metadata(args) -> None:
    """Remove legacy converter-written session metadata from project.json."""
    dry_run = bool(getattr(args, "dry_run", False))
    recursive = bool(getattr(args, "recursive", False))
    drop_task_definitions = bool(getattr(args, "drop_task_definitions", False))

    if recursive:
        try:
            batch_report = cleanup_project_metadata_tree(
                args.project,
                dry_run=dry_run,
                drop_task_definitions=drop_task_definitions,
            )
        except (FileNotFoundError, ValueError) as error:
            if getattr(args, "json", False):
                print(json.dumps({"success": False, "error": str(error)}, indent=2))
            else:
                print(f"Error: {error}")
            sys.exit(1)

        result = {
            "success": True,
            "dry_run": dry_run,
            "recursive": recursive,
            **batch_report.to_dict(),
        }

        if getattr(args, "json", False):
            print(json.dumps(result, indent=2))
            return

        if batch_report.changed_projects == 0:
            print(f"No legacy session metadata found under {batch_report.root_path}")
            return

        action = "Would remove" if dry_run else "Removed"
        print(f"{action} legacy session metadata under {batch_report.root_path}")
        print(f"Projects processed: {batch_report.processed_projects}")
        print(f"Projects changed: {batch_report.changed_projects}")
        print(f"Sessions removed: {batch_report.removed_sessions}")
        print(f"Task entries removed: {batch_report.removed_task_entries}")
        print(f"Source entries removed: {batch_report.removed_source_entries}")
        if drop_task_definitions:
            print(f"TaskDefinitions removed: {batch_report.removed_task_definitions}")
        else:
            print(f"TaskDefinitions kept: {batch_report.kept_task_definitions}")
        return

    try:
        single_report = cleanup_project_metadata(
            args.project,
            dry_run=dry_run,
            drop_task_definitions=drop_task_definitions,
        )
    except (FileNotFoundError, ValueError) as error:
        if getattr(args, "json", False):
            print(json.dumps({"success": False, "error": str(error)}, indent=2))
        else:
            print(f"Error: {error}")
        sys.exit(1)

    result = {
        "success": True,
        "dry_run": dry_run,
        "recursive": recursive,
        **single_report.to_dict(),
    }

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2))
        return

    if not single_report.changed:
        print(f"No legacy session metadata found in {single_report.project_json_path}")
        return

    action = "Would remove" if dry_run else "Removed"
    print(f"{action} legacy session metadata in {single_report.project_json_path}")
    print(f"Sessions removed: {single_report.removed_sessions}")
    print(f"Task entries removed: {single_report.removed_task_entries}")
    print(f"Source entries removed: {single_report.removed_source_entries}")
    if drop_task_definitions:
        print(f"TaskDefinitions removed: {single_report.removed_task_definitions}")
    else:
        print(f"TaskDefinitions kept: {single_report.kept_task_definitions}")


def cmd_dataset_build_biometrics_smoketest(args) -> None:
    """Generate a small PRISM-valid dataset from a biometrics codebook and dummy CSV."""
    import numpy as np
    import pandas as pd

    def _norm_col(s: str) -> str:
        return str(s).strip().lower().replace(" ", "").replace("_", "")

    def _find_col(df: "pd.DataFrame", candidates: set[str]) -> str | None:
        wanted = {_norm_col(c) for c in candidates}
        for c in df.columns:
            if _norm_col(c) in wanted:
                return c
        return None

    def _normalize_sub_id(pid: str) -> str:
        pid = str(pid).strip()
        if not pid:
            return ""
        if pid.lower() == "nan":
            return ""
        # Normalize to NFC before stripping non-ASCII chars so a name like
        # "José" sanitizes the same way regardless of which Unicode
        # normalization form the source system used.
        pid = unicodedata.normalize("NFC", pid)
        label = pid[4:] if pid[:4].lower() == "sub-" else pid
        label = re.sub(r"[^A-Za-z0-9]+", "", label)
        if not label:
            return ""
        return f"sub-{label}"

    def _normalize_ses_id(ses: str) -> str:
        ses = str(ses).strip()
        if not ses or ses.lower() == "nan":
            return args.session
        label = ses[4:] if ses[:4].lower() == "ses-" else ses
        label = re.sub(r"[^A-Za-z0-9]+", "", label)
        if not label:
            return args.session
        return f"ses-{label}"

    output_root = Path(args.output).resolve()
    if output_root.exists() and any(output_root.iterdir()):
        print(f"Error: Output directory is not empty: {output_root}")
        sys.exit(1)

    library_root = Path(args.library_root).resolve()
    biometrics_library = _ensure_dir(library_root / "biometrics")

    # 1) Generate biometrics templates into the library
    sheet = (
        int(args.sheet)
        if isinstance(args.sheet, str) and args.sheet.isdigit()
        else args.sheet
    )
    process_excel_biometrics(
        args.codebook,
        str(biometrics_library),
        sheet_name=sheet,
        equipment=args.equipment,
        supervisor=args.supervisor,
    )

    # 2) Load codebook to map item_id -> group
    df_codebook = read_tabular_file(
        args.codebook,
        kind="xlsx",
        sheet=sheet,
    ).df
    if "item_id" not in df_codebook.columns:
        print("Error: codebook must contain an 'item_id' column")
        sys.exit(1)
    if "group" not in df_codebook.columns:
        print("Error: codebook must contain a 'group' column")
        sys.exit(1)

    item_to_group: dict[str, str] = {}
    for _, row in df_codebook.iterrows():
        item_id = str(row.get("item_id", "")).strip()
        if not item_id or item_id.lower() == "nan":
            continue
        grp = row.get("group", "biometrics")
        if grp is None or (isinstance(grp, float) and np.isnan(grp)):
            grp = "biometrics"
        grp_s = str(grp).strip().lower() or "biometrics"
        if grp_s in {"disable", "skip", "omit", "ignore"}:
            continue
        item_to_group[item_id] = grp_s

    # Ignore participant-only variables for biometrics TSV creation
    participant_groups = {"participant", "participants"}

    group_to_items: dict[str, list[str]] = {}
    for item_id, grp in item_to_group.items():
        if grp in participant_groups:
            continue
        group_to_items.setdefault(grp, []).append(item_id)

    # 3) Load dummy data (wide or long)
    df_data = read_tabular_file(args.data).df

    col_pid = _find_col(df_data, {"participant_id", "participant", "subject", "sub"})
    if not col_pid:
        print(
            "Error: dummy data must include a participant id column (e.g., 'participant_id')"
        )
        sys.exit(1)

    col_ses = _find_col(df_data, {"session", "ses", "visit", "timepoint"})
    col_item = _find_col(df_data, {"item_id", "item", "variable", "id", "code"})
    col_val = _find_col(df_data, {"value", "val", "measurement", "data"})
    col_group = _find_col(df_data, {"group", "task", "test", "instrument"})
    col_instance = _find_col(df_data, {"instance", "trial", "repeat", "rep", "run"})

    is_long = bool(col_item and col_val)

    # Two participant ids differing only by case (e.g. 'sub-Ab'/'sub-ab')
    # resolve to the identical on-disk directory on a case-insensitive
    # filesystem (default macOS/Windows): the second one written would
    # silently overwrite the first's biometrics files with no error. Fail
    # fast, before any output is written, rather than allow that.
    collision_message = describe_case_insensitive_id_collisions(
        [
            sid
            for sid in df_data[col_pid].astype(str).map(_normalize_sub_id)
            if sid
        ]
    )
    if collision_message:
        print(f"Error: {collision_message}")
        sys.exit(1)

    # 4) Create dataset root files
    _ensure_dir(output_root)
    dataset_description = {
        "Name": args.name,
        "BIDSVersion": "1.8.0",
        "DatasetType": "raw",
        "Authors": args.authors or [],
    }
    _write_json(output_root / "dataset_description.json", dataset_description)

    # participants.tsv (+ optional participants.json from library if present)
    df_part = pd.DataFrame(
        {"participant_id": df_data[col_pid].astype(str).map(_normalize_sub_id)}
    )
    df_part.to_csv(output_root / "participants.tsv", sep="\t", index=False)
    participants_json = biometrics_library / "participants.json"
    if participants_json.exists():
        shutil.copy(participants_json, output_root / "participants.json")

    def _ensure_inherited_sidecar(grp: str, add_instance_meta: bool) -> None:
        """Write an inherited (dataset-level) sidecar for this biometrics task.

        Uses BIDS inheritance: `task-<grp>_biometrics.json` in the dataset root.
        """
        sidecar_path = output_root / f"task-{grp}_biometrics.json"
        if sidecar_path.exists():
            # If we later discover that we need instance metadata, patch it in.
            if add_instance_meta:
                try:
                    sidecar = _read_json(sidecar_path)
                    if "instance" not in sidecar:
                        sidecar["instance"] = {
                            "Description": "Instance index (e.g., trial/repetition)",
                            "Units": "n/a",
                            "DataType": "integer",
                        }
                        _write_json(sidecar_path, sidecar)
                except Exception:
                    pass
            return

        template_path = biometrics_library / f"biometrics-{grp}.json"
        if not template_path.exists():
            print(
                f"Warning: Missing biometrics template for group '{grp}': {template_path}"
            )
            return
        sidecar = _read_json(template_path)
        if add_instance_meta and "instance" not in sidecar:
            sidecar["instance"] = {
                "Description": "Instance index (e.g., trial/repetition)",
                "Units": "n/a",
                "DataType": "integer",
            }
        _write_json(sidecar_path, sidecar)

    def _write_task_files(
        sub_id: str, ses_id: str, grp: str, df_out: "pd.DataFrame"
    ) -> None:
        if df_out is None or df_out.empty:
            return

        modality_dir = _ensure_dir(output_root / sub_id / ses_id / "biometrics")
        stem = f"{sub_id}_{ses_id}_task-{grp}_biometrics"
        tsv_path = modality_dir / f"{stem}.tsv"
        df_out.to_csv(tsv_path, sep="\t", index=False)

    # 5) Generate per-subject biometrics TSVs + matching sidecars
    if is_long:
        # Expected columns: participant_id, session, item_id, value (+ optional group/instance)
        df_long = df_data.copy()
        df_long = df_long.rename(
            columns={
                col_pid: "participant_id",
                (col_ses or ""): "session",
                col_item: "item_id",
                col_val: "value",
                (col_group or ""): "group",
                (col_instance or ""): "instance",
            }
        )

        df_long["participant_id"] = (
            df_long["participant_id"].astype(str).map(_normalize_sub_id)
        )
        if "session" not in df_long.columns or not col_ses:
            df_long["session"] = args.session
        df_long["session"] = df_long["session"].astype(str).map(_normalize_ses_id)

        df_long["item_id"] = df_long["item_id"].astype(str).str.strip()
        df_long = df_long[df_long["item_id"].astype(str).str.len() > 0]

        # Determine group per row
        if "group" in df_long.columns and col_group:
            df_long["group"] = df_long["group"].astype(str).str.strip().str.lower()
        else:
            df_long["group"] = df_long["item_id"].map(item_to_group)

        df_long = df_long[df_long["group"].notna()]
        df_long = df_long[~df_long["group"].isin(participant_groups)]

        # Optional instance -> multi-row TSV
        has_instance = "instance" in df_long.columns and col_instance is not None
        if has_instance:
            df_long["instance"] = pd.to_numeric(df_long["instance"], errors="coerce")
            df_long = df_long[df_long["instance"].notna()]
            df_long["instance"] = df_long["instance"].astype(int)

        # Ensure dataset-level inherited sidecars (one per biometrics task)
        for grp in group_to_items.keys():
            _ensure_inherited_sidecar(grp, add_instance_meta=has_instance)

        for (sub_id, ses_id), df_ps in df_long.groupby(
            ["participant_id", "session"], dropna=True
        ):
            for grp, items in group_to_items.items():
                df_grp = df_ps[df_ps["group"] == grp]
                if df_grp.empty:
                    continue

                if has_instance:
                    wide = df_grp.pivot_table(
                        index="instance",
                        columns="item_id",
                        values="value",
                        aggfunc="first",
                    ).reset_index()
                    # Ensure full column set and stable order
                    for col in items:
                        if col not in wide.columns:
                            wide[col] = "n/a"
                    wide = wide[["instance"] + items]
                    _write_task_files(sub_id, ses_id, grp, wide)
                else:
                    values = {col: "n/a" for col in items}
                    for col in items:
                        s = df_grp.loc[df_grp["item_id"] == col, "value"]
                        if len(s) > 0:
                            values[col] = s.iloc[0]
                    df_out = pd.DataFrame([values], columns=items)
                    _write_task_files(sub_id, ses_id, grp, df_out)

    else:
        # Wide: one row per subject (optionally with session column)

        # Ensure dataset-level inherited sidecars (one per biometrics task)
        for grp in group_to_items.keys():
            _ensure_inherited_sidecar(grp, add_instance_meta=False)

        for _, row in df_data.iterrows():
            pid = str(row[col_pid]).strip()
            if not pid:
                continue
            sub_id = _normalize_sub_id(pid)
            ses_id = _normalize_ses_id(row[col_ses]) if col_ses else args.session

            for grp, items in group_to_items.items():
                # Write single-row TSV
                values = {}
                for col in items:
                    if col in df_data.columns:
                        v = row[col]
                        if v is None or (isinstance(v, float) and np.isnan(v)):
                            values[col] = "n/a"
                        else:
                            values[col] = v
                    else:
                        values[col] = "n/a"
                df_out = pd.DataFrame([values], columns=items)
                _write_task_files(sub_id, ses_id, grp, df_out)

    print(f"✅ Created dataset: {output_root}")
    print(f"✅ Biometrics library: {biometrics_library}")
