"""Parser construction helpers for prism_tools CLI."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.entity_rules import load_entity_rules


_LINK_HELP = "Link the new term to an external vocabulary as VOCABULARY=URL, for example loinc=https://loinc.org/2276-4 (repeatable); the proposal then carries a mappings file"

def add_export_filter_flags(parser) -> None:
    """The export's scope flags (what comes along, what is left out); the export commands share them."""
    parser.add_argument("--include-sourcedata", action="store_true", help="Also export sourcedata/")
    parser.add_argument("--include-derivatives", action="store_true", help="Also export derivatives/")
    parser.add_argument("--include-code", action="store_true", help="Also export code/")
    # the default since 2026-12; accepted so that existing scripts keep working
    parser.add_argument("--no-derivatives", dest="include_derivatives", action="store_false", help=argparse.SUPPRESS)
    parser.add_argument("--no-code", dest="include_code", action="store_false", help=argparse.SUPPRESS)
    parser.set_defaults(include_derivatives=False, include_code=False)
    parser.add_argument("--include-analysis", action="store_true", help="Also export the analysis folder")
    parser.add_argument("--exclude-subject", action="append", metavar="SUB", help="Leave out a subject (repeatable)")
    parser.add_argument("--where", action="append", metavar="TERM", help="Export only these subjects, by a participants.tsv column: column=value[,value], or column<number (<=, >, >=) for a number column; quote it. Repeatable; all terms must match")
    parser.add_argument("--exclude-session", action="append", metavar="SES", help="Leave out a session (repeatable)")
    parser.add_argument("--exclude-modality", action="append", metavar="MODALITY", help="Leave out a modality (repeatable)")
    parser.add_argument("--exclude-acq", action="append", metavar="MODALITY=LABEL", help="Leave out an acq label of a modality (repeatable)")
    parser.add_argument("--exclude-task", action="append", metavar="MODALITY=TASK", help="Leave out a task of a modality (repeatable)")


def build_parser() -> argparse.ArgumentParser:
    """Create a base parser for prism_tools."""
    return argparse.ArgumentParser(
        description="Prism Tools: Utilities for PRISM/BIDS datasets"
    )


def build_prism_tools_parsers(
    project_root: Path,
) -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    """Build full prism_tools parser tree and return key parser handles for dispatch."""
    parser = build_parser()
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    parser_convert = subparsers.add_parser(
        "convert", help="Convert raw data to BIDS format"
    )
    convert_subparsers = parser_convert.add_subparsers(
        dest="modality", help="Modality to convert"
    )

    _rules = load_entity_rules()  # official rules at import: argparse choices exist before any project
    _physio_suffix = _rules.primary_suffix("physio")
    _default_recording = dict(_rules.modalities["physio"].optional_entity_values)[
        "recording"
    ].enum[0]

    parser_physio = convert_subparsers.add_parser(
        "physio", help="Convert physiological data (Varioport)"
    )
    parser_physio.add_argument(
        "--input",
        required=True,
        help="Path to a sourcedata directory or a single .raw/.vpd file",
    )
    parser_physio.add_argument(
        "--output", required=True, help="Path to output directory"
    )
    parser_physio.add_argument(
        "--task",
        help="Task name (optional). Without it files go to physio/ without a task- "
        "entity; with it --destination is required for a directory input",
    )
    parser_physio.add_argument(
        "--destination",
        choices=["beh", "func", "eeg"],
        help="Folder for physio files that have a task (written as BIDS .tsv.gz)",
    )
    parser_physio.add_argument(
        "--suffix",
        default=_physio_suffix,
        help=(
            f"Output suffix. '{_physio_suffix}' is normalized to "
            f"'recording-{_default_recording}_{_physio_suffix}' for BIDS-like naming."
        ),
    )
    parser_physio.add_argument(
        "--sampling-rate", type=float, help="Override sampling rate (e.g. 256)"
    )

    parser_wide_to_long = subparsers.add_parser(
        "wide-to-long",
        help="Convert a wide table with session-coded columns into long format",
    )
    parser_wide_to_long.add_argument(
        "--input",
        required=True,
        help="Path to the input table (.csv, .tsv, or .xlsx)",
    )
    parser_wide_to_long.add_argument(
        "--output",
        help="Optional output path (.csv, .tsv, .xlsx). Default: <input>_long.csv",
    )
    parser_wide_to_long.add_argument(
        "--session-column",
        default="session",
        help="Output column name for the session label (default: session)",
    )
    parser_wide_to_long.add_argument(
        "--id-column",
        help=(
            "Column used for early uniqueness checks before conversion. "
            "If omitted, participant_id is preferred and other IDs require manual selection."
        ),
    )
    parser_wide_to_long.add_argument(
        "--session-indicators",
        default="",
        help="Comma-separated exact indicators to match anywhere in a column name, e.g. T1_,T2_,T3_ or _pre,_post",
    )
    parser_wide_to_long.add_argument(
        "--session-map",
        default="",
        help="Optional indicator-to-session mapping like T1_:pre,T2_:post",
    )
    parser_wide_to_long.add_argument(
        "--sheet",
        default="0",
        help="Sheet name or index for Excel input (default: 0)",
    )
    parser_wide_to_long.add_argument(
        "--preview-limit",
        type=int,
        default=12,
        help="How many rename or ambiguity preview lines to print (default: 12)",
    )
    parser_wide_to_long.add_argument(
        "--inspect-only",
        action="store_true",
        help="Inspect matches and rename preview without writing an output file",
    )
    parser_wide_to_long.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output for backend integrations",
    )
    parser_wide_to_long.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing output file",
    )
    parser_wide_to_long.add_argument(
        "--drop-empty-rows",
        action="store_true",
        help=(
            "Exclude participants whose session-coded columns are all empty "
            "(e.g. a dropout row with only an ID/group) from the long output. "
            "Without this flag, such rows are kept but reported as a warning."
        ),
    )

    parser_participants = subparsers.add_parser(
        "participants",
        help="Participants conversion utilities (detect ID, preview, convert)",
    )
    participants_subparsers = parser_participants.add_subparsers(
        dest="action", help="Action"
    )

    parser_participants_detect = participants_subparsers.add_parser(
        "detect-id", help="Detect participant ID column in a table"
    )
    parser_participants_detect.add_argument(
        "--limesurvey",
        action="store_true",
        help="CSV/Excel data exported by LimeSurvey: give template columns their names "
        "and answer codes back (a .lsa does this by itself)",
    )
    parser_participants_detect.add_argument(
        "--input", required=True, help="Path to input file (.xlsx/.csv/.tsv/.lsa)"
    )
    parser_participants_detect.add_argument(
        "--sheet", default="0", help="Sheet name/index for Excel input (default: 0)"
    )
    parser_participants_detect.add_argument(
        "--separator",
        default="auto",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter override for CSV/TSV (default: auto)",
    )
    parser_participants_detect.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_preview = participants_subparsers.add_parser(
        "preview",
        help="Preview participant-relevant columns and rows from an input file",
    )
    parser_participants_preview.add_argument(
        "--limesurvey",
        action="store_true",
        help="CSV/Excel data exported by LimeSurvey: give template columns their names "
        "and answer codes back (a .lsa does this by itself)",
    )
    parser_participants_preview.add_argument(
        "--mode",
        choices=["file", "dataset"],
        default="file",
        help="Preview from an uploaded file or from an existing dataset (default: file)",
    )
    parser_participants_preview.add_argument(
        "--input",
        help="Path to input file (.xlsx/.csv/.tsv/.lsa); required for --mode file",
    )
    parser_participants_preview.add_argument(
        "--project",
        help="Project root or project.json path used to resolve mappings or scan an existing dataset",
    )
    parser_participants_preview.add_argument(
        "--sheet", default="0", help="Sheet name/index for Excel input (default: 0)"
    )
    parser_participants_preview.add_argument(
        "--id-column", help="Explicit participant ID column (default: auto-detect)"
    )
    parser_participants_preview.add_argument(
        "--session-column",
        help="Longitudinal file: column holding the session label (use with --session)",
    )
    parser_participants_preview.add_argument(
        "--session",
        help="Longitudinal file: keep only the rows of this one session (exact label)",
    )
    parser_participants_preview.add_argument(
        "--sessions-from-date",
        nargs="?",
        const="startdate",
        default=None,
        metavar="COLUMN",
        help="Repeated IDs without a session column (LimeSurvey): number each ID's rows "
        "1, 2, ... by this date column (default: startdate)",
    )
    parser_participants_preview.add_argument(
        "--separator",
        default="auto",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter override for CSV/TSV (default: auto)",
    )
    parser_participants_preview.add_argument(
        "--preview-limit", type=int, default=20, help="Number of rows to preview"
    )
    parser_participants_preview.add_argument(
        "--extract-from-survey",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Include participant IDs discovered from survey files in dataset mode",
    )
    parser_participants_preview.add_argument(
        "--extract-from-biometrics",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Include participant IDs discovered from biometrics files in dataset mode",
    )
    parser_participants_preview.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_convert = participants_subparsers.add_parser(
        "convert", help="Convert participant table to participants.tsv"
    )
    parser_participants_convert.add_argument(
        "--limesurvey",
        action="store_true",
        help="CSV/Excel data exported by LimeSurvey: give template columns their names "
        "and answer codes back (a .lsa does this by itself)",
    )
    parser_participants_convert.add_argument(
        "--mode",
        choices=["file", "dataset"],
        default="file",
        help="Convert from an uploaded file or derive participants from an existing dataset (default: file)",
    )
    parser_participants_convert.add_argument(
        "--input",
        help="Path to input file (.xlsx/.csv/.tsv/.lsa); required for --mode file",
    )
    parser_participants_convert.add_argument(
        "--project",
        help="Project root or project.json path; output is <project>/participants.tsv",
    )
    parser_participants_convert.add_argument(
        "--sheet", default="0", help="Sheet name/index for Excel input (default: 0)"
    )
    parser_participants_convert.add_argument(
        "--id-column", help="Explicit participant ID column for auto-mapping"
    )
    parser_participants_convert.add_argument(
        "--session-column",
        help="Longitudinal file: column holding the session label (use with --session)",
    )
    parser_participants_convert.add_argument(
        "--session",
        help="Longitudinal file: keep only the rows of this one session (exact label)",
    )
    parser_participants_convert.add_argument(
        "--split-sessions",
        action="store_true",
        help="Longitudinal file (with --session-column, without --session): values that "
        "differ between sessions become one column per session (age@ses-1, age@ses-2)",
    )
    parser_participants_convert.add_argument(
        "--sessions-from-date",
        nargs="?",
        const="startdate",
        default=None,
        metavar="COLUMN",
        help="Repeated IDs without a session column (LimeSurvey): number each ID's rows "
        "1, 2, ... by this date column (default: startdate)",
    )
    parser_participants_convert.add_argument(
        "--separator",
        default="auto",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter override for CSV/TSV (default: auto)",
    )
    parser_participants_convert.add_argument(
        "--force", action="store_true", help="Overwrite existing participants.tsv"
    )
    parser_participants_convert.add_argument(
        "--extract-from-survey",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Include participant IDs discovered from survey files in dataset mode",
    )
    parser_participants_convert.add_argument(
        "--extract-from-biometrics",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Include participant IDs discovered from biometrics files in dataset mode",
    )
    parser_participants_convert.add_argument(
        "--neurobagel-schema",
        help="Optional NeuroBagel schema JSON string to merge into participants.json",
    )
    parser_participants_convert.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_merge = participants_subparsers.add_parser(
        "merge",
        help="Preview or apply a safe merge into an existing participants.tsv",
    )
    parser_participants_merge.add_argument(
        "--limesurvey",
        action="store_true",
        help="CSV/Excel data exported by LimeSurvey: give template columns their names "
        "and answer codes back (a .lsa does this by itself)",
    )
    parser_participants_merge.add_argument(
        "--input",
        required=True,
        help="Path to input file (.xlsx/.csv/.tsv/.lsa) that should be merged",
    )
    parser_participants_merge.add_argument(
        "--project",
        required=True,
        help="Project root or project.json path containing the existing participants.tsv",
    )
    parser_participants_merge.add_argument(
        "--sheet", default="0", help="Sheet name/index for Excel input (default: 0)"
    )
    parser_participants_merge.add_argument(
        "--id-column", help="Explicit participant ID column for auto-mapping"
    )
    parser_participants_merge.add_argument(
        "--sessions-from-date",
        nargs="?",
        const="startdate",
        default=None,
        metavar="COLUMN",
        help="Repeated IDs without a session column (LimeSurvey): number each ID's rows "
        "1, 2, ... by this date column (default: startdate)",
    )
    parser_participants_merge.add_argument(
        "--separator",
        default="auto",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter override for CSV/TSV (default: auto)",
    )
    parser_participants_merge.add_argument(
        "--preview-limit",
        type=int,
        default=20,
        help="How many conflicts/fill actions/rows to include in preview output",
    )
    parser_participants_merge.add_argument(
        "--apply",
        action="store_true",
        help="Write the merged participants.tsv/json if the preview has no conflicts",
    )
    parser_participants_merge.add_argument(
        "--conflicts-csv",
        action="store_true",
        help="Emit the full merge conflict report as CSV to stdout",
    )
    parser_participants_merge.add_argument(
        "--neurobagel-schema",
        help="Optional NeuroBagel schema JSON string to merge into participants.json",
    )
    parser_participants_merge.add_argument(
        "--session-resolution",
        help=(
            "Longitudinal file: JSON object answering the merge 'Session Resolution' "
            "per column, e.g. '{\"age\": {\"action\": \"pick_session\", \"session\": "
            "\"baseline\", \"session_column\": \"session\"}}'. Actions: pick_session, "
            "pick_latest_session, split_sessions. The merge preview lists the candidates."
        ),
    )
    parser_participants_merge.add_argument(
        "--harmonization",
        help=(
            "JSON object answering the merge 'Harmonization Decisions' per column, e.g. "
            "'{\"sex\": {\"action\": \"use_incoming\"}}' or "
            "'{\"sex\": {\"action\": \"keep_both\", \"new_column\": \"sex_v2\"}}'. "
            "Actions: keep_existing (default), use_incoming, keep_both. "
            "The merge preview lists the columns that need a decision."
        ),
    )
    parser_participants_merge.add_argument(
        "--screening-only",
        help=(
            "Comma-separated participant ids (as in participants.tsv, e.g. sub-007) "
            "to put in the screening-only group; they stay in participants.tsv. "
            "Source ids not listed are released from that group; pass an empty "
            "string to release all. Omit the flag to leave the group column alone."
        ),
    )
    parser_participants_merge.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_copies = participants_subparsers.add_parser(
        "copies",
        help="Find subjects whose participants row and survey answers copy another subject's (only the ID changed)",
    )
    parser_participants_copies.add_argument("--project", help="Project root (default: current directory)")
    parser_participants_copies.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_participants_save_mapping = participants_subparsers.add_parser(
        "save-mapping",
        help="Save participants_mapping.json into the project or a library directory",
    )
    parser_participants_save_mapping.add_argument(
        "--mapping-json",
        required=True,
        help="Mapping JSON object to save",
    )
    parser_participants_save_mapping.add_argument(
        "--project",
        help="Project root or project.json path; preferred target is <project>/code/library",
    )
    parser_participants_save_mapping.add_argument(
        "--library-path",
        help="Fallback library directory when no project is loaded",
    )
    parser_participants_save_mapping.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_neurobagel_schema = participants_subparsers.add_parser(
        "neurobagel-schema",
        help="Fetch the Neurobagel controlled vocabulary and sample local "
        "participants.tsv columns, to inform building a --neurobagel-schema "
        "payload. Matches the value the Studio GUI's Neurobagel widget adds "
        "beyond a raw --neurobagel-schema passthrough.",
    )
    parser_participants_neurobagel_schema.add_argument(
        "--project", required=True, help="Project root containing participants.tsv"
    )
    parser_participants_neurobagel_schema.add_argument(
        "--output", default=None, help="Path to write the combined JSON (optional)"
    )
    parser_participants_neurobagel_schema.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_fix_bids = participants_subparsers.add_parser(
        "fix-bids",
        help="Make a participants.tsv BIDS-friendly (numeric columns, numeric sex codes "
        "to M/F/O). Matches the Studio GUI's 'Fix participants.tsv for BIDS' action.",
    )
    parser_participants_fix_bids.add_argument(
        "--file", required=True, help="Path to participants.tsv"
    )
    parser_participants_fix_bids.add_argument(
        "--dry-run", action="store_true", help="Report fixes without writing the file"
    )
    parser_participants_fix_bids.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_participants_save_schema = participants_subparsers.add_parser(
        "save-schema",
        help="Save a participants.json schema into a project, canonicalizing "
        "participant-ID-like fields into one 'participant_id' key. Matches the "
        "Studio GUI's Neurobagel widget 'Save Annotations' action.",
    )
    parser_participants_save_schema.add_argument(
        "--project", required=True, help="Project root (participants.json target)"
    )
    parser_participants_save_schema.add_argument(
        "--schema-json",
        default=None,
        help="Path to the full schema JSON to save (mutually exclusive with "
        "--survey-selected-schema)",
    )
    parser_participants_save_schema.add_argument(
        "--survey-selected-schema",
        default=None,
        help="Path to a survey-selected-fields schema JSON to merge into the "
        "existing participants.json (mutually exclusive with --schema-json)",
    )
    parser_participants_save_schema.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    from src.settings_update import SETTINGS as _SETTINGS

    parser_settings = subparsers.add_parser(
        "settings", help="Studio's settings (the Settings page): library folders, terminal, monitoring"
    )
    settings_subparsers = parser_settings.add_subparsers(dest="action", help="Action")
    parser_settings_show = settings_subparsers.add_parser("show", help="Show the current settings")
    parser_settings_show.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_settings_set = settings_subparsers.add_parser(
        "set", help="Change settings (give one or more; an empty value clears a folder)"
    )
    for _name, _setting in _SETTINGS.items():
        parser_settings_set.add_argument("--" + _name.replace("_", "-"), dest=_name, default=None, help=_setting.help)

    parser_export = subparsers.add_parser("export", help="Export a project (Studio's export page): zip, defacing, repositories")
    export_subparsers = parser_export.add_subparsers(dest="action", help="Action")
    parser_export_project = export_subparsers.add_parser(
        "project", help="Export the project to a ZIP: anonymized and scoped as chosen, after a validation gate"
    )
    parser_export_project.add_argument("--project", required=True, help="Project root or project.json path")
    parser_export_project.add_argument("--output-folder", default=None, help="Folder for the ZIP (default: next to the project)")
    parser_export_project.add_argument("--preset", choices=["standard", "upload_ready"], default="standard",
                                       help="upload_ready: data only (no derivatives, sourcedata, code, analysis), version control stripped")
    parser_export_project.add_argument("--no-anonymize", action="store_true", help="Keep the real participant IDs")
    parser_export_project.add_argument("--no-mask-questions", action="store_true", help="Keep copyrighted question texts")
    add_export_filter_flags(parser_export_project)
    parser_export_project.add_argument("--scrub-mri-json", action="store_true", help="Scrub identifying fields from MRI JSON sidecars and clean NIfTI headers")
    parser_export_project.add_argument("--scrub-group", action="append", metavar="GROUP", help="With --scrub-mri-json: only this field group (repeatable)")
    parser_export_project.add_argument("--phenotype-bridge", action="store_true", help="Also write the phenotype/ bridge")
    parser_export_project.add_argument("--repository-mode", choices=["datalad_free", "datalad_preserving", "git_lfs"], default=None,
                                       help="datalad_preserving keeps Git/DataLad metadata, the others strip it")
    parser_export_project.add_argument("--validation-mode", choices=["both", "bids", "prism", "ignore"], default="both",
                                       help="Validation that must pass before exporting (default: both)")

    parser_export_folder = export_subparsers.add_parser(
        "folder", help="Export the project to a plain folder without Git/DataLad metadata"
    )
    parser_export_folder.add_argument("--project", required=True, help="Project root or project.json path")
    parser_export_folder.add_argument("--output-folder", default=None, help="Folder to export into (default: next to the project)")
    parser_export_folder.add_argument("--preset", choices=["standard", "upload_ready"], default="standard",
                                       help="upload_ready: data only (no derivatives, sourcedata, code, analysis), version control stripped")
    parser_export_folder.add_argument("--no-anonymize", action="store_true", help="Keep the real participant IDs")
    parser_export_folder.add_argument("--no-mask-questions", action="store_true", help="Keep copyrighted question texts")
    add_export_filter_flags(parser_export_folder)
    parser_export_folder.add_argument("--scrub-mri-json", action="store_true", help="Scrub identifying fields from MRI JSON sidecars and clean NIfTI headers")
    parser_export_folder.add_argument("--scrub-group", action="append", metavar="GROUP", help="With --scrub-mri-json: only this field group (repeatable)")
    parser_export_folder.add_argument("--phenotype-bridge", action="store_true", help="Also write the phenotype/ bridge")
    parser_export_folder.add_argument("--materialize-annex-content", action="store_true", help="Fetch git-annex content so the files are real, not links")
    parser_export_folder.add_argument("--repository-mode", choices=["datalad_free", "datalad_preserving", "git_lfs"], default=None,
                                       help="datalad_preserving keeps Git/DataLad metadata, the others strip it")
    parser_export_folder.add_argument("--validation-mode", choices=["both", "bids", "prism", "ignore"], default="both",
                                       help="Validation that must pass before exporting (default: both)")


    parser_export_git_lfs = export_subparsers.add_parser(
        "git-lfs", help="One-way Git LFS export snapshot: a folder and, by default, an initialized repository"
    )
    parser_export_git_lfs.add_argument("--project", required=True, help="Project root or project.json path")
    parser_export_git_lfs.add_argument("--output-folder", default=None, help="Folder to export into (default: next to the project)")
    add_export_filter_flags(parser_export_git_lfs)
    parser_export_git_lfs.add_argument("--no-anonymize", action="store_true", help="Keep the real participant IDs")
    parser_export_git_lfs.add_argument("--no-mask-questions", action="store_true", help="Keep copyrighted question texts")
    parser_export_git_lfs.add_argument("--validation-mode", choices=["both", "bids", "prism", "ignore"], default="both",
                                       help="Validation that must pass before exporting (default: both)")
    parser_export_git_lfs.add_argument("--scrub-mri-json", action="store_true", help="Scrub identifying fields from MRI JSON sidecars and clean NIfTI headers")
    parser_export_git_lfs.add_argument("--scrub-group", action="append", metavar="GROUP", help="With --scrub-mri-json: only this field group (repeatable)")
    parser_export_git_lfs.add_argument("--phenotype-bridge", action="store_true", help="Also write the phenotype/ bridge")
    parser_export_git_lfs.add_argument("--no-init-repo", action="store_true", help="Only write the folder; do not initialize a Git LFS repository")
    parser_export_annex_availability = export_subparsers.add_parser(
        "annex-availability", help="Which files of the export scope are not available locally (git-annex)"
    )
    parser_export_annex_availability.add_argument("--project", required=True, help="Project root or project.json path")
    add_export_filter_flags(parser_export_annex_availability)
    parser_export_annex_availability.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_export_structure = export_subparsers.add_parser("structure", help="The sessions and modalities an export can be scoped to (JSON)")
    parser_export_structure.add_argument("--project", required=True, help="Project root or project.json path")
    parser_export_structure.add_argument("--json", action="store_true", help="(output is always JSON)")

    def _defacing_flags(parser, *, run=False):
        parser.add_argument("--project", required=True, help="Project root or project.json path")
        parser.add_argument("--selected-variant", action="append", metavar="VARIANT", help="Only this scan variant, e.g. T1w (repeatable)")
        parser.add_argument("--exclude-subject", action="append", metavar="SUB", help="Leave out a subject (repeatable)")
        parser.add_argument("--exclude-session", action="append", metavar="SES", help="Leave out a session (repeatable)")
        if run:
            parser.add_argument("--repository-mode", choices=["datalad_free", "datalad_preserving"], default=None,
                                help="datalad_preserving: the copy is a DataLad clone, defaced through datalad run")
            parser.add_argument("--output-folder", default=None, help="Where the defaced copy goes (default: next to the project)")
            parser.add_argument("--force", action="store_true", help="Deface scans that already look defaced")

    parser_export_deface_report = export_subparsers.add_parser("deface-report", help="Defacing status of every anatomical scan (JSON)")
    _defacing_flags(parser_export_deface_report)
    parser_export_deface_preflight = export_subparsers.add_parser("deface-preflight", help="Whether defacing can run here (JSON)")
    parser_export_deface_preflight.add_argument("--project", required=True, help="Project root or project.json path")
    parser_export_deface = export_subparsers.add_parser("deface", help="Deface an export COPY of the project; the project itself is never changed")
    _defacing_flags(parser_export_deface, run=True)

    parser_export_anc = export_subparsers.add_parser("anc", help="Export to the ANC (Austrian NeuroCloud) layout")
    parser_export_anc.add_argument("--project", required=True, help="Project root or project.json path")
    parser_export_anc.add_argument("--no-anonymize", action="store_true", help="Keep the real participant IDs, and sourcedata/")
    parser_export_anc.add_argument("--no-mask-questions", action="store_true", help="Keep copyrighted question texts")
    parser_export_anc.add_argument("--scrub-mri-json", action="store_true", help="Scrub identifying fields from MRI JSON sidecars")
    parser_export_anc.add_argument("--scrub-group", action="append", metavar="GROUP", help="With --scrub-mri-json: only this field group (repeatable)")
    parser_export_anc.add_argument("--validation-mode", choices=["both", "bids", "prism", "ignore"], default="both",
                                   help="Validation that must pass before exporting (default: both)")
    parser_export_anc.add_argument("--convert-to-git-lfs", action="store_true", help="Convert the data to Git LFS")
    parser_export_anc.add_argument("--include-ci-examples", action="store_true", help="Add CI example files")
    parser_export_anc.add_argument("--metadata", action="append", metavar="KEY=VALUE",
                                   help="README/CITATION fields, e.g. DATASET_NAME, CONTACT_EMAIL, AUTHOR_GIVEN_NAME, AUTHOR_FAMILY_NAME, DATASET_ABSTRACT (repeatable)")
    parser_export_anc.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_rawdata = subparsers.add_parser(
        "rawdata", help="Close or reopen the rawdata of a project (RawData in project.json)"
    )
    rawdata_subparsers = parser_rawdata.add_subparsers(dest="action", help="Action")
    parser_rawdata_close = rawdata_subparsers.add_parser(
        "close", help="Close the rawdata: all data is in, work continues in derivatives"
    )
    parser_rawdata_close.add_argument("--project", required=True, help="Project root or project.json path")
    parser_rawdata_close.add_argument(
        "--no-missing-data",
        action="store_true",
        help="Declare that nothing is missing and nobody dropped out or was excluded "
        "(otherwise Missing Files of the project page is the declaration)",
    )
    parser_rawdata_close.add_argument("--deviations", help="Deviations from the protocol (text)")
    parser_rawdata_close.add_argument(
        "--no-deviations", action="store_true", help="Declare that there were no deviations"
    )
    parser_rawdata_close.add_argument(
        "--yes", action="store_true", help="Close although the validator reports warnings"
    )
    parser_rawdata_reopen = rawdata_subparsers.add_parser("reopen", help="Reopen closed rawdata")
    parser_rawdata_reopen.add_argument("--project", required=True, help="Project root or project.json path")
    parser_rawdata_reopen.add_argument("--reason", required=True, help="Why the rawdata is reopened")
    parser_rawdata_status = rawdata_subparsers.add_parser("status", help="Show whether the rawdata is open or closed")
    parser_rawdata_status.add_argument("--project", required=True, help="Project root or project.json path")
    parser_rawdata_status.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_rawdata_methods = rawdata_subparsers.add_parser(
        "methods", help="Regenerate code/methods.md from the data and the declared missing data"
    )
    parser_rawdata_methods.add_argument("--project", required=True, help="Project root or project.json path")

    parser_mapping = subparsers.add_parser(
        "mapping", help="Mapping files of a project (code/mapping/: sessions, runs, participant codes)"
    )
    mapping_subparsers = parser_mapping.add_subparsers(dest="action", help="Action")
    parser_mapping_migrate = mapping_subparsers.add_parser(
        "migrate", help="Move session_map.json and *_code_map files from code/ into code/mapping/"
    )
    parser_mapping_migrate.add_argument("--project", required=True, help="Project root or project.json path")
    parser_mapping_migrate.add_argument("--dry-run", action="store_true", help="Only list the files that would move")

    parser_run_map = subparsers.add_parser(
        "run-map", help="Run map: source run labels -> written run names (code/mapping/runs.json)"
    )
    run_map_subparsers = parser_run_map.add_subparsers(dest="action", help="Action")
    for _name, _help in (
        ("show", "Show the run map"),
        ("set", "Map one source run label to a run name"),
        ("unset", "Remove one source run label (exact match)"),
    ):
        _p = run_map_subparsers.add_parser(_name, help=_help)
        _p.add_argument("--project", required=True, help="Project root or project.json path")
        if _name == "show":
            _p.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
            continue
        _p.add_argument("--label", required=True, help="Source label exactly as it appears in the data")
        if _name == "set":
            _p.add_argument("--target", required=True, help="Run name to write (letters and digits)")
        _p.add_argument(
            "--session",
            help="Only for this written session (e.g. 3 for ses-3); without it the entry applies to every session",
        )

    parser_session_map = subparsers.add_parser(
        "session-map",
        help="Session map for longitudinal projects (code/mapping/sessions.json)",
    )
    session_map_subparsers = parser_session_map.add_subparsers(
        dest="action", help="Action"
    )

    parser_session_map_show = session_map_subparsers.add_parser(
        "show", help="Show the project's timepoint declaration and session map"
    )
    parser_session_map_show.add_argument(
        "--project", required=True, help="Project root or project.json path"
    )
    parser_session_map_show.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_session_map_set = session_map_subparsers.add_parser(
        "set", help="Map one source session label to a session name"
    )
    parser_session_map_set.add_argument(
        "--project", required=True, help="Project root or project.json path"
    )
    parser_session_map_set.add_argument(
        "--label",
        required=True,
        help="Source label exactly as it appears in the data",
    )
    parser_session_map_set.add_argument(
        "--target", required=True, help="Session name to write (letters and digits)"
    )

    parser_session_map_unset = session_map_subparsers.add_parser(
        "unset", help="Remove one source label from the session map (exact match)"
    )
    parser_session_map_unset.add_argument(
        "--project", required=True, help="Project root or project.json path"
    )
    parser_session_map_unset.add_argument(
        "--label", required=True, help="Source label to remove, exactly as mapped"
    )

    parser_session_map_suggest = session_map_subparsers.add_parser(
        "suggest",
        help="Propose defaults 1, 2, 3 for source labels without an entry",
    )
    parser_session_map_suggest.add_argument(
        "--project", required=True, help="Project root or project.json path"
    )
    parser_session_map_suggest.add_argument(
        "--label",
        action="append",
        required=True,
        help="Source label exactly as in the data (repeat for each label)",
    )
    parser_session_map_suggest.add_argument(
        "--apply", action="store_true", help="Save the proposal to the session map"
    )
    parser_session_map_suggest.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_session_order = subparsers.add_parser(
        "session-order",
        help="Per-participant session order for content projects (code/session_order.tsv)",
        description=(
            "Content projects (StudyDesign.SessionLabels = content) name sessions after "
            "conditions whose order differs per participant (ses-rested, not ses-2). Record "
            "each participant's order here; participant IDs are the ones in the survey data."
        ),
    )
    session_order_subparsers = parser_session_order.add_subparsers(dest="action", help="Action")
    parser_session_order_show = session_order_subparsers.add_parser(
        "show", help="Show the project's SessionLabels declaration and session order"
    )
    parser_session_order_show.add_argument("--project", required=True, help="Project root or project.json path")
    parser_session_order_show.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_session_order_set = session_order_subparsers.add_parser(
        "set", help="Name one numbered session of one participant"
    )
    parser_session_order_set.add_argument("--project", required=True, help="Project root or project.json path")
    parser_session_order_set.add_argument("--participant", required=True, help="Participant ID as in the survey data (e.g. the token)")
    parser_session_order_set.add_argument("--number", required=True, help="Session number by date: 1, 2, ...")
    parser_session_order_set.add_argument("--session", required=True, help="Session name to write (letters and digits)")
    parser_session_order_unset = session_order_subparsers.add_parser(
        "unset", help="Remove a participant, or one numbered session of theirs"
    )
    parser_session_order_unset.add_argument("--project", required=True, help="Project root or project.json path")
    parser_session_order_unset.add_argument("--participant", required=True, help="Participant ID, exactly as recorded")
    parser_session_order_unset.add_argument("--number", help="Only this session number (default: the whole participant)")
    parser_session_order_import = session_order_subparsers.add_parser(
        "import", help="Read a prepared .tsv/.csv/.xlsx with participant_id, session_number, session"
    )
    parser_session_order_import.add_argument("--project", required=True, help="Project root or project.json path")
    parser_session_order_import.add_argument("--file", required=True, help="The prepared order file")
    parser_session_order_import.add_argument("--replace", action="store_true", help="Replace the recorded order instead of merging")

    parser_preregistration = subparsers.add_parser(
        "preregistration",
        help="Preregistration draft from project.json (AsPredicted question order)",
    )
    preregistration_subparsers = parser_preregistration.add_subparsers(
        dest="action", help="Action"
    )
    parser_preregistration_draft = preregistration_subparsers.add_parser(
        "draft", help="Write a Markdown preregistration draft (not a registration)"
    )
    parser_preregistration_draft.add_argument(
        "--project", required=True, help="Project root or project.json path"
    )
    parser_preregistration_draft.add_argument(
        "--output", help="Write the draft to this file instead of printing it"
    )
    parser_preregistration_draft.add_argument(
        "--format",
        choices=("md", "html", "docx", "tex"),
        default="md",
        help="Output format (docx needs --output and python-docx)",
    )

    parser_project = subparsers.add_parser("project", help="Project files written from its metadata")
    project_subparsers = parser_project.add_subparsers(dest="action", help="Action")
    for action, help_text in (
        ("generate-readme", "Write README.md from project.json"),
        ("regenerate-citation", "Write CITATION.cff from the project's metadata"),
    ):
        project_subparsers.add_parser(action, help=help_text).add_argument(
            "--project", required=True, help="Project root or project.json path"
        )
    parser_project_schema = project_subparsers.add_parser(
        "set-schema-version", help="Choose the schema version the project is validated against"
    )
    parser_project_schema.add_argument("--project", required=True, help="Project root or project.json path")
    parser_project_schema.add_argument("--version", required=True, help="Schema version, e.g. stable")
    parser_project_fixable = project_subparsers.add_parser(
        "fixable", help="List what 'project fix' can repair (missing dataset_description, .bidsignore, sidecar stubs)"
    )
    parser_project_mark = project_subparsers.add_parser(
        "mark", help="Add the PRISM marker to older projects (project.json says: this is PRISM)"
    )
    mark_target = parser_project_mark.add_mutually_exclusive_group(required=True)
    mark_target.add_argument("--project", help="Project root or project.json path")
    mark_target.add_argument("--recent", action="store_true", help="Every reachable project of the recent list")
    parser_project_delete = project_subparsers.add_parser(
        "delete", help="Delete a project folder from disk (irreversible; the name must be echoed)"
    )
    parser_project_delete.add_argument("--project", required=True, help="Project root or project.json path")
    parser_project_delete.add_argument("--confirm-name", required=True, help="The project's exact name")
    parser_project_fix = project_subparsers.add_parser("fix", help="Repair the fixable issues of a project")
    parser_project_fix.add_argument("--codes", help="Comma-separated issue codes to fix (default: all), e.g. PRISM001,PRISM501")
    for parser_with_json in (parser_project_fixable, parser_project_fix):
        parser_with_json.add_argument("--project", required=True, help="Project root or project.json path")
        parser_with_json.add_argument("--json", action="store_true", help="Print the result as JSON")

    parser_rsync = subparsers.add_parser("rsync", help="Copy a project to a remote folder with rsync (no DataLad)")
    rsync_subparsers = parser_rsync.add_subparsers(dest="action", help="Action")
    for action, help_text in (
        ("config", "Save the project's remote target, label and exclude patterns"),
        ("sync", "Copy the project to its remote target"),
    ):
        sub_rsync = rsync_subparsers.add_parser(action, help=help_text)
        sub_rsync.add_argument("--project", required=True, help="Project root")
        sub_rsync.add_argument("--remote-target", help="user@host:/path or a local/mounted folder (sync: default is the saved one)")
        sub_rsync.add_argument("--remote-label", help="Label shown for the target")
        sub_rsync.add_argument("--exclude", action="append", default=[], help="rsync exclude pattern; repeat for several")
        if action == "sync":
            sub_rsync.add_argument("--verify", action="store_true", help="Also verify checksums afterwards (slower)")
            sub_rsync.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_methods = subparsers.add_parser(
        "methods", help="Methods section from project metadata"
    )
    methods_subparsers = parser_methods.add_subparsers(dest="action", help="Action")
    parser_methods_generate = methods_subparsers.add_parser(
        "generate", help="Generate the methods section"
    )
    parser_methods_generate.add_argument(
        "--project", required=True, help="Project root or project.json path"
    )
    parser_methods_generate.add_argument(
        "--detail", choices=("brief", "standard", "detailed"), default="standard"
    )
    parser_methods_generate.add_argument(
        "--format",
        choices=("md", "html", "docx", "tex", "bib"),
        default="md",
        help="Output format (docx needs --output and python-docx)",
    )
    parser_methods_generate.add_argument(
        "--output", help="Write to this file instead of printing"
    )

    parser_sessions = subparsers.add_parser(
        "sessions",
        help="Review how repeated survey responses map to sessions (code/session_assignments.json)",
    )
    sessions_subparsers = parser_sessions.add_subparsers(dest="action", help="Action")

    parser_sessions_review = sessions_subparsers.add_parser(
        "review", help="List every response with the session it gets (completed responses only)"
    )
    parser_sessions_review.add_argument("--input", required=True, help="Survey data file (.lsa/.csv/.tsv/.xlsx)")
    parser_sessions_review.add_argument("--id-column", required=True, help="Participant ID column (e.g. token)")
    parser_sessions_review.add_argument("--date-column", default="startdate", help="Date column (default: startdate, falls back to datestamp)")
    parser_sessions_review.add_argument("--project", help="Project root or project.json path (applies its saved decisions)")
    parser_sessions_review.add_argument("--skip-existing", action="store_true", help="Leave out responses already imported into --project")
    parser_sessions_review.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_sessions_set = sessions_subparsers.add_parser(
        "set", help="Skip a response, include an incomplete one, or give it an exact session label"
    )
    parser_sessions_set.add_argument("--project", required=True, help="Project root or project.json path")
    parser_sessions_set.add_argument("--response", required=True, help="LimeSurvey response id (the 'id' column)")
    parser_sessions_set.add_argument("--survey", default="default", help="Survey id the response belongs to (shown by 'sessions review'; default: default)")
    parser_sessions_set.add_argument("--skip", action="store_true", help="Leave this response out")
    parser_sessions_set.add_argument("--include", action="store_true", help="Take this incomplete response anyway (numbered by date like a completed one)")
    parser_sessions_set.add_argument("--session", help="Session label to use for this response (exact string)")

    parser_sessions_unset = sessions_subparsers.add_parser(
        "unset", help="Remove the saved decision for one response"
    )
    parser_sessions_unset.add_argument("--project", required=True, help="Project root or project.json path")
    parser_sessions_unset.add_argument("--response", required=True, help="LimeSurvey response id")
    parser_sessions_unset.add_argument("--survey", default="default", help="Survey id the response belongs to (shown by 'sessions review'; default: default)")

    parser_sessions_forget = sessions_subparsers.add_parser(
        "forget-import",
        help="Forget imported responses (code/survey_imports.json) so a re-import treats them as new; files stay",
    )
    parser_sessions_forget.add_argument("--project", required=True, help="Project root or project.json path")
    parser_sessions_forget.add_argument("--subject", help="Subject to forget, e.g. sub-12 (all its sessions unless --session)")
    parser_sessions_forget.add_argument("--session", help="Only this session of --subject, e.g. ses-2 (exact string)")
    parser_sessions_forget.add_argument("--survey", default="default", help="Survey id of the --response ids (default: default)")
    parser_sessions_forget.add_argument("--response", action="append", default=[], help="Reviewed response id to forget (repeatable)")

    parser_merge_versions = subparsers.add_parser(
        "merge-versions",
        help="Merge a new version of a survey instrument (JSON or Excel) into an existing template",
    )
    parser_merge_versions.add_argument("template", help="Path to the existing survey template JSON file")
    parser_merge_versions.add_argument(
        "new_items", help="Path to the new version: a survey template JSON or an Excel (.xlsx) file"
    )
    parser_merge_versions.add_argument(
        "--new-version", metavar="NAME", help="Version name for the items being merged in (auto-detected if omitted)"
    )
    parser_merge_versions.add_argument(
        "--existing-version", metavar="NAME", help="Version name for the existing template items (auto-detected if omitted)"
    )
    parser_merge_versions.add_argument(
        "--dry-run", action="store_true", help="Preview the merge result without writing changes to disk"
    )
    parser_merge_versions.add_argument(
        "--output", metavar="PATH", help="Write the merged template to this path instead of overwriting the original"
    )

    parser_save_gate = subparsers.add_parser(
        "save-gate",
        help="Save gate: commits are allowed only on valid datasets (git pre-commit hook)",
    )
    parser_save_gate.add_argument("--project", required=True, help="Dataset root")
    parser_save_gate.add_argument("--check", action="store_true", help="Validate; exit 1 if the commit must be refused (used by the hook)")
    parser_save_gate.add_argument("--install-hooks", action="store_true", help="Install the pre-commit hook in the project and every nested dataset")
    parser_save_gate.add_argument("--status", action="store_true", help="Show which datasets have the hook")
    parser_save_gate.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_datalad = subparsers.add_parser(
        "datalad", help="Check and set up DataLad, git-annex and SSH access to a server"
    )
    datalad_subparsers = parser_datalad.add_subparsers(dest="action", help="Action")
    parser_datalad_doctor = datalad_subparsers.add_parser(
        "doctor", help="Check tools and (optionally) server login"
    )
    parser_datalad_doctor.add_argument(
        "--url", help="Server URL to test (user@host:path or ssh://user@host/path)"
    )
    parser_datalad_doctor.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_datalad_identity = datalad_subparsers.add_parser(
        "identity", help="Show or set the name and email git signs your saved changes with"
    )
    parser_datalad_identity.add_argument("--name", help="Your name (sets git user.name)")
    parser_datalad_identity.add_argument("--email", help="Your email (sets git user.email)")
    parser_datalad_identity.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_datalad_enable = datalad_subparsers.add_parser(
        "enable", help="Make the project a DataLad dataset and save a first snapshot"
    )
    parser_datalad_enable.add_argument("--project", required=True, help="Project root")
    parser_datalad_enable.add_argument("--message", help="Commit message of the first snapshot")
    parser_datalad_enable.add_argument("--yes", action="store_true", help="Confirm: this changes the project in place (required)")
    parser_datalad_enable.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_datalad_save = datalad_subparsers.add_parser(
        "save", help="Save the project's changes as a DataLad snapshot"
    )
    parser_datalad_save.add_argument("--project", required=True, help="Project root")
    parser_datalad_save.add_argument("--message", help="Commit message (default: Save PRISM project changes)")
    parser_datalad_save.add_argument(
        "--allow-invalid", action="store_true",
        help="Save even if the dataset has PRISM validation errors (default: refuse)",
    )
    parser_datalad_save.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_datalad_status = datalad_subparsers.add_parser(
        "status", help="Show the DataLad state, the unsaved changes and the next step"
    )
    parser_datalad_status.add_argument("--project", required=True, help="Project root")
    parser_datalad_status.add_argument(
        "--check-nested", action="store_true",
        help="Also count subject datasets not registered yet; then the next step is to finish enabling (slower)",
    )
    parser_datalad_status.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_environment = subparsers.add_parser(
        "environment",
        help="Environment conversion utilities (preview)",
    )
    environment_subparsers = parser_environment.add_subparsers(
        dest="action", help="Action"
    )

    parser_environment_scan_mri = environment_subparsers.add_parser(
        "scan-mri",
        help="Scan a project's rawdata for MRI acquisition timestamps/location and "
        "write a TSV usable with 'environment convert --input'. Matches the Studio "
        "GUI's Environment/MRI tab 'Scan Project MRI Data' action.",
    )
    parser_environment_scan_mri.add_argument(
        "--project", required=True, help="Project root folder"
    )
    parser_environment_scan_mri.add_argument(
        "--output", required=True, help="Path to write the scanned TSV"
    )
    parser_environment_scan_mri.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_environment_preview = environment_subparsers.add_parser(
        "preview",
        help="Preview environment-compatible columns and sample rows from an input file",
    )
    parser_environment_preview.add_argument(
        "--input", required=True, help="Path to input file (.xlsx/.csv/.tsv)"
    )
    parser_environment_preview.add_argument(
        "--separator",
        default="auto",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter override for CSV/TSV (default: auto)",
    )
    parser_environment_preview.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_environment_convert = environment_subparsers.add_parser(
        "convert",
        help="Convert an environment source table into project environment outputs",
    )
    parser_environment_convert.add_argument(
        "--input", required=True, help="Path to input file (.xlsx/.csv/.tsv)"
    )
    parser_environment_convert.add_argument(
        "--project",
        required=True,
        help="Project root or project.json path receiving environment outputs",
    )
    parser_environment_convert.add_argument(
        "--separator",
        default="auto",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter override for CSV/TSV (default: auto)",
    )
    parser_environment_convert.add_argument(
        "--timestamp-col", required=True, help="Timestamp column name"
    )
    parser_environment_convert.add_argument(
        "--participant-col", help="Participant ID column name"
    )
    parser_environment_convert.add_argument(
        "--participant-override", help="Manual participant ID fallback"
    )
    parser_environment_convert.add_argument("--session-col", help="Session column name")
    parser_environment_convert.add_argument(
        "--session-override", help="Manual session fallback"
    )
    parser_environment_convert.add_argument(
        "--run",
        help="Run label of this import as it is in the data (must be in code/mapping/runs.json; see `run-map`)",
    )
    parser_environment_convert.add_argument(
        "--location-col", help="Location label column name"
    )
    parser_environment_convert.add_argument("--lat-col", help="Latitude column name")
    parser_environment_convert.add_argument("--lon-col", help="Longitude column name")
    parser_environment_convert.add_argument(
        "--location-label", help="Manual location label fallback"
    )
    parser_environment_convert.add_argument("--lat", help="Global fallback latitude")
    parser_environment_convert.add_argument("--lon", help="Global fallback longitude")
    parser_environment_convert.add_argument(
        "--window",
        action="append",
        default=[],
        metavar="VAR:DURATION:STAT",
        help="Add a column with a statistic (mean|min|max|sum|count) over an ISO 8601 duration "
        "before the session, e.g. temp_c:P3D:max (repeatable)",
    )
    parser_environment_convert.add_argument(
        "--pilot-random-subject",
        action="store_true",
        help="Run pilot conversion for one random subject and estimate full runtime",
    )
    parser_environment_convert.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )
    parser_environment_convert.add_argument("--log-file", help=argparse.SUPPRESS)
    parser_environment_convert.add_argument("--result-file", help=argparse.SUPPRESS)
    parser_environment_convert.add_argument("--cancel-file", help=argparse.SUPPRESS)

    parser_demo = subparsers.add_parser("demo", help="Demo dataset operations")
    demo_subparsers = parser_demo.add_subparsers(dest="action", help="Action")

    parser_demo_create = demo_subparsers.add_parser(
        "create", help="Create a demo dataset"
    )
    parser_demo_create.add_argument(
        "--output",
        default="archive/prism_demo_copy",
        help="Output path for the demo dataset",
    )

    parser_survey = subparsers.add_parser("survey", help="Survey library operations")
    survey_subparsers = parser_survey.add_subparsers(dest="action", help="Action")

    parser_survey_excel = survey_subparsers.add_parser(
        "import-excel", help="Import survey library from Excel"
    )
    parser_survey_excel.add_argument(
        "--excel", required=True, help="Path to Excel file"
    )
    parser_survey_excel.add_argument(
        "--output", default="survey_library", help="Output directory"
    )
    parser_survey_excel.add_argument(
        "--library-root",
        dest="library_root",
        help="If set, writes to <library-root>/survey instead of --output.",
    )

    parser_survey_convert = survey_subparsers.add_parser(
        "convert",
        help="Convert a wide survey data file (.xlsx or .lsa) into a PRISM/BIDS survey dataset",
    )
    parser_survey_convert.add_argument(
        "--input",
        required=True,
        help="Path to the survey data file (.xlsx or LimeSurvey .lsa)",
    )
    parser_survey_convert.add_argument(
        "--library",
        default=argparse.SUPPRESS,
        help=(
            "Path to survey template library folder (contains survey-*.json). "
            "If omitted, auto-selects library/survey_<lang>, then library/survey_i18n (compiled), then library/survey."
        ),
    )
    parser_survey_convert.add_argument(
        "--lang",
        default=None,
        help="Language to write multilingual templates in (default: the template's own; 'auto' takes an .lsa's)",
    )
    parser_survey_convert.add_argument(
        "--output",
        required=True,
        help="Output dataset root folder (will be created if missing)",
    )
    parser_survey_convert.add_argument(
        "--survey",
        help="Comma-separated list of surveys to include (e.g., 'ads,psqi'). Default: auto-detect from headers.",
    )
    parser_survey_convert.add_argument(
        "--id-column",
        dest="id_column",
        help="Column name containing participant IDs (default: auto-detect)",
    )
    parser_survey_convert.add_argument(
        "--session-column",
        dest="session_column",
        help="Optional column name for session labels (default: auto-detect; otherwise ses-1)",
    )
    parser_survey_convert.add_argument(
        "--session",
        default=None,
        help=(
            "Session label exactly as it appears in the data: with a session column, "
            "import only that session's rows; without one, label every row with it. "
            "Longitudinal projects: the label must be in code/mapping/sessions.json"
        ),
    )
    parser_survey_convert.add_argument(
        "--run-column",
        dest="run_column",
        default=None,
        help="Optional column name for run labels (default: auto-detect column named 'run' or similar)",
    )
    parser_survey_convert.add_argument(
        "--sheet", default=0, help="Excel sheet name or index (default: 0)"
    )
    parser_survey_convert.add_argument(
        "--unknown",
        choices=["error", "warn", "ignore"],
        default="warn",
        help="How to handle unmapped columns not found in any survey template (default: warn)",
    )
    parser_survey_convert.add_argument(
        "--duplicate-handling",
        choices=["error", "keep_first", "keep_last", "sessions"],
        default="error",
        help=(
            "Repeated participant IDs: error (default), keep the first/last row, or "
            "'sessions' = number each ID's rows 1, 2, ... by startdate/datestamp"
        ),
    )
    parser_survey_convert.add_argument(
        "--skip-existing",
        action="store_true",
        help=(
            "Only import what is new: skip responses already in the output "
            "project (matched by their record in code/survey_imports.json: LimeSurvey token, or the answers), never overwrite files "
            "that belong to a different response, and report responses that copy another subject's answers"
        ),
    )
    parser_survey_convert.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print mapping report; do not write files",
    )
    parser_survey_convert.add_argument(
        "--force",
        action="store_true",
        default=None,
        help=(
            "Allow writing into a non-empty output dir and overwrite inherited sidecars "
            "(default: on when the output is a PRISM project, otherwise off)"
        ),
    )
    parser_survey_convert.add_argument(
        "--archive-sourcedata",
        action="store_true",
        help="Also keep the original input file in the project's sourcedata/ folder",
    )
    parser_survey_convert.add_argument(
        "--strict-levels",
        action="store_true",
        help="For an .lsa: only accept answers that are one of the template's levels",
    )
    parser_survey_convert.add_argument(
        "--allow-near-item-match",
        action="store_true",
        help="Match survey columns to template items whose IDs are close but not identical",
    )
    parser_survey_convert.add_argument(
        "--near-match-tasks",
        default=None,
        metavar="TASK[,TASK...]",
        help="Limit near-item matching to these tasks (default: all)",
    )
    parser_survey_convert.add_argument(
        "--separator",
        choices=["auto", "comma", "semicolon", "tab", "pipe"],
        default=None,
        help="Column separator of a .csv/.tsv input (default: guessed from the file)",
    )
    parser_survey_convert.add_argument(
        "--id-map",
        dest="id_map",
        default=None,
        help="File mapping the IDs in the survey to participant IDs; replaces the project's code/mapping/survey_*code_map.tsv files",
    )
    parser_survey_convert.add_argument(
        "--name", help="Dataset name written to dataset_description.json (if created)"
    )
    parser_survey_convert.add_argument(
        "--authors",
        nargs="+",
        default=None,
        help="Authors written to dataset_description.json (if created)",
    )
    parser_survey_convert.add_argument(
        "--project",
        dest="project",
        default=None,
        help=(
            "Path to project.json or project root folder. "
            "When provided, project defaults are applied for conversion. "
            "Multi-variant versioning is derived from template Study.Version and filename acq labels."
        ),
    )
    parser_survey_convert.add_argument(
        "--template-version",
        dest="template_versions",
        action="append",
        default=None,
        metavar="TASK=VERSION",
        help=(
            "Override the selected version for a multi-version survey template. "
            "Repeat for multiple tasks, e.g. --template-version wellbeing=10-likert "
            "or --template-version wellbeing;session=ses-02;run=2=10-vas"
        ),
    )
    parser_survey_convert.add_argument(
        "--value-offset",
        dest="value_offsets",
        action="append",
        default=None,
        metavar="TASK=OFFSET",
        help=(
            "Apply a numeric value offset before level/range validation for the given task. "
            "Repeat for multiple tasks, e.g. --value-offset pss=-1. "
            "Use --value-offset *=-1 as a global fallback."
        ),
    )

    parser_biometrics = subparsers.add_parser(
        "biometrics", help="Biometrics library operations"
    )
    biometrics_subparsers = parser_biometrics.add_subparsers(
        dest="action", help="Action"
    )

    parser_biometrics_detect = biometrics_subparsers.add_parser(
        "detect", help="Detect which biometric tasks are present in a spreadsheet"
    )
    parser_biometrics_detect.add_argument(
        "--input", required=True, help="Path to input file (.xlsx, .csv, .tsv)"
    )
    parser_biometrics_detect.add_argument(
        "--library",
        required=True,
        dest="library_dir",
        help="Path to biometrics library directory (containing biometrics-*.json templates)",
    )
    parser_biometrics_detect.add_argument(
        "--sheet", default="0", help="Sheet name or index for Excel input (default: 0)"
    )
    parser_biometrics_detect.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    parser_biometrics_convert = biometrics_subparsers.add_parser(
        "convert", help="Convert a biometrics spreadsheet to a PRISM dataset"
    )
    parser_biometrics_convert.add_argument(
        "--input", required=True, help="Path to input file (.xlsx, .csv, .tsv)"
    )
    parser_biometrics_convert.add_argument(
        "--library",
        dest="library_dir",
        default=None,
        help=(
            "Path to biometrics library directory (containing biometrics-*.json templates); "
            "default: the project's code/library, then the configured global library"
        ),
    )
    parser_biometrics_convert.add_argument(
        "--project",
        default=None,
        help=(
            "Project root or project.json: its templates are used and its participant IDs matched "
            "(default: the output folder, when it is a PRISM project)"
        ),
    )
    parser_biometrics_convert.add_argument(
        "--dry-run",
        action="store_true",
        help="Convert into a temporary folder and report; write nothing into the output",
    )
    parser_biometrics_convert.add_argument(
        "--output", required=True, help="Output directory for the PRISM dataset"
    )
    parser_biometrics_convert.add_argument(
        "--id-column", dest="id_column", help="Column name for participant ID"
    )
    parser_biometrics_convert.add_argument(
        "--session-column", dest="session_column", help="Column name for session"
    )
    parser_biometrics_convert.add_argument(
        "--run-column",
        dest="run_column",
        help="Column name for the run (labels must be in code/mapping/runs.json; see `run-map`)",
    )
    parser_biometrics_convert.add_argument(
        "--session", help="Override session label (e.g. ses-1)"
    )
    parser_biometrics_convert.add_argument(
        "--sheet", default="0", help="Sheet name or index for Excel input (default: 0)"
    )
    parser_biometrics_convert.add_argument(
        "--unknown",
        default="warn",
        choices=["warn", "error", "ignore"],
        help="How to handle unknown columns (default: warn)",
    )
    parser_biometrics_convert.add_argument(
        "--tasks",
        default="",
        help="Comma-separated task names to export (default: all detected)",
    )
    parser_biometrics_convert.add_argument("--name", help="Dataset name")
    parser_biometrics_convert.add_argument(
        "--force",
        action="store_true",
        default=None,
        help="Overwrite existing output directory (default: on when the output is a PRISM project)",
    )

    parser_physio = subparsers.add_parser(
        "physio", help="Physiological data operations"
    )
    physio_subparsers = parser_physio.add_subparsers(dest="action", help="Action")

    parser_physio_batch = physio_subparsers.add_parser(
        "batch-convert",
        help="Batch convert physio files in a flat source folder",
    )
    parser_physio_batch.add_argument(
        "--input", required=True, help="Path to source folder containing raw files"
    )
    parser_physio_batch.add_argument(
        "--output",
        default=None,
        help="Path to output PRISM dataset folder (not needed with --project)",
    )
    parser_physio_batch.add_argument(
        "--project",
        default=None,
        help="Save the converted files into this project (as Studio's 'save to project'): DataLad-aware copy, sessions registered",
    )
    parser_physio_batch.add_argument(
        "--dest-root",
        choices=["root", "prism", "rawdata", "sourcedata"],
        default="root",
        help="With --project: where in the project the files go (default: the project root)",
    )
    parser_physio_batch.add_argument(
        "--flat-structure",
        action="store_true",
        help="With --project and --dest-root rawdata/sourcedata: one folder per modality, no sub-/ses- folders",
    )
    parser_physio_batch.add_argument(
        "--subject-rewrite-mode",
        choices=["keep", "last3"],
        default="keep",
        help="With --project: keep the subject labels or shorten them to their last three digits",
    )
    parser_physio_batch.add_argument(
        "--modality",
        default="all",
        choices=["all", "physio"],
        help="Modality filter (default: all)",
    )
    parser_physio_batch.add_argument(
        "--sampling-rate",
        type=float,
        dest="sampling_rate",
        help="Override physio sampling rate in Hz",
    )
    parser_physio_batch.add_argument(
        "--dry-run",
        action="store_true",
        dest="dry_run",
        help="Preview without writing files",
    )
    parser_physio_batch.add_argument(
        "--generate-physio-reports",
        action="store_true",
        help="Write an HTML report per subject/session for the physio recordings",
    )
    parser_physio_batch.add_argument(
        "--dataset-name",
        default="Converted Dataset",
        help="Name written to dataset_description.json (default: Converted Dataset)",
    )
    parser_physio_batch.add_argument(
        "--destination",
        choices=["beh", "func", "eeg"],
        help="Folder for physio files that have a task- entity (written as BIDS .tsv.gz); "
        "task-free physio always goes to physio/",
    )

    parser_recipes = subparsers.add_parser(
        "recipes",
        help="Compute scores/recipes from an already-valid PRISM dataset using recipes",
    )
    recipes_subparsers = parser_recipes.add_subparsers(dest="kind", help="Recipe kind")

    parser_deriv_surveys = recipes_subparsers.add_parser(
        "surveys",
        aliases=["survey", "surves"],
        help="Compute survey scores (e.g., reverse coding, subscales) from TSVs",
    )
    parser_deriv_surveys.add_argument(
        "--prism",
        "--dataset",
        required=True,
        help="Path to the PRISM dataset root (input + output target)",
    )
    parser_deriv_surveys.add_argument(
        "--repo",
        default=(
            str(project_root.parent)
            if project_root.name == "app"
            else str(project_root)
        ),
        help=(
            "Path to the PRISM tools repository root (used to locate recipe JSONs under "
            "recipe/survey/*.json). Default: this script's folder."
        ),
    )
    parser_deriv_surveys.add_argument(
        "--recipes",
        help="Optional path to a custom folder containing recipe JSONs. Overrides default repository folder.",
    )
    parser_deriv_surveys.add_argument(
        "--survey",
        "--task",
        help="Optional comma-separated recipe selection (e.g., 'ADS'). Default: run all matching recipes.",
    )
    parser_deriv_surveys.add_argument(
        "--sessions",
        help="Optional comma-separated session list (e.g., 'ses-1,ses-2' or '1,2'). Default: all sessions.",
    )
    parser_deriv_surveys.add_argument(
        "--where",
        action="append",
        metavar="TERM",
        help="Only these subjects, by a participants.tsv column: column=value[,value] (e.g. 'cohort=2026'), or column<number (<=, >, >=) for a number column (e.g. 'age<20'). Repeat to combine (AND). Default: all subjects.",
    )
    parser_deriv_surveys.add_argument(
        "--format",
        default="flat",
        choices=["prism", "flat", "csv", "xlsx", "sav", "save"],
        help="Output format: 'flat' (default), 'prism', 'csv', 'xlsx', 'sav' (SPSS; 'save' is legacy alias)",
    )
    parser_deriv_surveys.add_argument(
        "--lang",
        default="en",
        choices=["en", "de"],
        help="Language for metadata labels in export formats (default: en)",
    )
    parser_deriv_surveys.add_argument(
        "--layout",
        default="long",
        choices=["long", "wide"],
        help="Layout for repeated measures: 'long' (one row per session) or 'wide' (one row per participant)",
    )
    parser_deriv_surveys.add_argument(
        "--include-raw",
        action="store_true",
        help="Include original raw data columns in the output",
    )
    parser_deriv_surveys.add_argument(
        "--merge-all",
        action="store_true",
        help="Combine all matched recipes into one output file",
    )
    parser_deriv_surveys.add_argument(
        "--force", action="store_true", help="Replace results of an earlier run (without it, the command stops)"
    )
    parser_deriv_surveys.add_argument(
        "--no-recipe-prefix",
        dest="include_recipe_prefix",
        action="store_false",
        default=True,
        help="In combined exports, keep raw item variables bare where possible; score columns remain recipe-prefixed",
    )
    parser_deriv_surveys.add_argument(
        "--boilerplate",
        action="store_true",
        help="Generate a scientific methods boilerplate describing the scoring logic",
    )
    parser_deriv_surveys.add_argument(
        "--anonymized",
        "-a",
        action="store_true",
        help=(
            "Anonymize participant IDs in the output (pseudonymized via "
            "participants.tsv) and append '_anon' to the output subfolder. "
            "Matches the Studio GUI's Recipes page 'Anonymize' option."
        ),
    )
    parser_deriv_surveys.add_argument(
        "--mask-questions",
        action="store_true",
        help="Replace question/item text columns with '[MASKED]'",
    )
    parser_deriv_surveys.add_argument(
        "--id-length",
        type=int,
        default=8,
        help="With --anonymized, length of the random portion of generated pseudonyms (default: 8)",
    )
    parser_deriv_surveys.add_argument(
        "--random-ids",
        action="store_true",
        help="With --anonymized, use non-deterministic random pseudonyms instead of deterministic ones",
    )
    parser_deriv_surveys.add_argument(
        "--missing-policy",
        default="system-missing",
        choices=["system-missing", "text-na", "text-nan", "numeric-sentinel"],
        help="Missing-value export policy for csv/xlsx/sav outputs",
    )
    parser_deriv_surveys.add_argument(
        "--missing-numeric-value",
        help="Numeric sentinel used when --missing-policy is numeric-sentinel (e.g., -99)",
    )

    parser_deriv_biometrics = recipes_subparsers.add_parser(
        "biometrics",
        aliases=["biometric"],
        help="Compute biometric scores (e.g., best of trials, composite scores) from TSVs",
    )
    parser_deriv_biometrics.add_argument(
        "--prism",
        "--dataset",
        required=True,
        help="Path to the PRISM dataset root (input + output target)",
    )
    parser_deriv_biometrics.add_argument(
        "--repo",
        default=(
            str(project_root.parent)
            if project_root.name == "app"
            else str(project_root)
        ),
        help=(
            "Path to the PRISM tools repository root (used to locate recipe JSONs under "
            "recipe/biometrics/*.json). Default: this script's folder."
        ),
    )
    parser_deriv_biometrics.add_argument(
        "--recipes",
        help="Optional path to a custom folder containing recipe JSONs. Overrides default repository folder.",
    )
    parser_deriv_biometrics.add_argument(
        "--biometric",
        "--task",
        help="Optional comma-separated recipe selection (e.g., 'y_balance'). Default: run all matching recipes.",
    )
    parser_deriv_biometrics.add_argument(
        "--sessions",
        help="Optional comma-separated session list (e.g., 'ses-1,ses-2' or '1,2'). Default: all sessions.",
    )
    parser_deriv_biometrics.add_argument(
        "--where",
        action="append",
        metavar="TERM",
        help="Only these subjects, by a participants.tsv column: column=value[,value] (e.g. 'cohort=2026'), or column<number (<=, >, >=) for a number column (e.g. 'age<20'). Repeat to combine (AND). Default: all subjects.",
    )
    parser_deriv_biometrics.add_argument(
        "--format",
        default="flat",
        choices=["prism", "flat", "csv", "xlsx", "sav", "save"],
        help="Output format: 'flat' (default), 'prism', 'csv', 'xlsx', 'sav' (SPSS; 'save' is legacy alias)",
    )
    parser_deriv_biometrics.add_argument(
        "--lang",
        default="en",
        choices=["en", "de"],
        help="Language for metadata labels in export formats (default: en)",
    )
    parser_deriv_biometrics.add_argument(
        "--layout",
        default="long",
        choices=["long", "wide"],
        help="Layout for repeated measures: 'long' (one row per session) or 'wide' (one row per participant)",
    )
    parser_deriv_biometrics.add_argument(
        "--merge-all",
        action="store_true",
        help="Combine all matched recipes into one output file",
    )
    parser_deriv_biometrics.add_argument(
        "--force", action="store_true", help="Replace results of an earlier run (without it, the command stops)"
    )
    parser_deriv_biometrics.add_argument(
        "--no-recipe-prefix",
        dest="include_recipe_prefix",
        action="store_false",
        default=True,
        help="In combined exports, keep raw item variables bare where possible; score columns remain recipe-prefixed",
    )
    parser_deriv_biometrics.add_argument(
        "--boilerplate",
        action="store_true",
        help="Generate a scientific methods boilerplate describing the scoring logic",
    )
    parser_deriv_biometrics.add_argument(
        "--missing-policy",
        default="system-missing",
        choices=["system-missing", "text-na", "text-nan", "numeric-sentinel"],
        help="Missing-value export policy for csv/xlsx/sav outputs",
    )
    parser_deriv_biometrics.add_argument(
        "--missing-numeric-value",
        help="Numeric sentinel used when --missing-policy is numeric-sentinel (e.g., -99)",
    )
    parser_deriv_biometrics.add_argument(
        "--anonymized",
        "-a",
        action="store_true",
        help=(
            "Anonymize participant IDs in the output (pseudonymized via "
            "participants.tsv) and append '_anon' to the output subfolder. "
            "Matches the Studio GUI's Recipes page 'Anonymize' option."
        ),
    )
    parser_deriv_biometrics.add_argument(
        "--mask-questions",
        action="store_true",
        help="Replace question/item text columns with '[MASKED]'",
    )
    parser_deriv_biometrics.add_argument(
        "--id-length",
        type=int,
        default=8,
        help="With --anonymized, length of the random portion of generated pseudonyms (default: 8)",
    )
    parser_deriv_biometrics.add_argument(
        "--random-ids",
        action="store_true",
        help="With --anonymized, use non-deterministic random pseudonyms instead of deterministic ones",
    )

    parser_recipes_validate_file = recipes_subparsers.add_parser(
        "validate-file",
        help="Validate a recipe JSON file's structure without running a scoring job. "
        "Matches the validation the Studio GUI's Recipe Builder 'Save' action uses.",
    )
    parser_recipes_validate_file.add_argument(
        "recipe", help="Path to the recipe JSON file to validate"
    )
    parser_recipes_validate_file.add_argument(
        "--known-items-from",
        default=None,
        help="Optional path to the matched survey/biometrics template JSON, so item "
        "IDs referenced by the recipe (Scores/Transforms) are checked for typos",
    )
    parser_recipes_validate_file.add_argument(
        "--project",
        default=None,
        help="Project root folder, so its participants.tsv columns count as known variables",
    )
    parser_recipes_validate_file.add_argument(
        "--recipe-id",
        default=None,
        help="Label used in error messages (default: the recipe filename)",
    )
    parser_recipes_validate_file.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON instead of progress lines"
    )

    parser_recipes_save = recipes_subparsers.add_parser(
        "save",
        help="Validate a recipe against its survey/biometrics template and save it to "
        "<project>/code/recipes/<modality>/. Matches the Studio GUI's Recipe Builder "
        "'Save' action.",
    )
    parser_recipes_save.add_argument("--project", required=True, help="Project root folder")
    parser_recipes_save.add_argument(
        "--recipe", required=True, help="Path to the recipe JSON file to save"
    )
    parser_recipes_save.add_argument(
        "--modality",
        choices=["survey", "biometrics"],
        default=None,
        help="Recipe modality (default: the recipe's Kind, else survey)",
    )
    parser_recipes_save.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_recipes_migrate_reversed = recipes_subparsers.add_parser(
        "migrate-reversed",
        help="Copy each survey template's Reversed items into its recipe's Transforms.Invert. "
        "Dry run by default; items without one clear scale range are reported, never guessed.",
    )
    parser_recipes_migrate_reversed.add_argument("--templates", required=True, help="Folder of survey templates (survey-<task>.json)")
    parser_recipes_migrate_reversed.add_argument("--recipes", required=True, help="Folder of survey recipes (recipe-<task>.json)")
    parser_recipes_migrate_reversed.add_argument("--apply", action="store_true", help="Write the recipes (default: only show what would change)")

    for _name, _help in (
        ("templates", "List the templates the Recipe Builder offers (JSON)"),
        ("draft", "What a new recipe for a task starts from: items, descriptions, scale ranges (JSON)"),
        ("load", "Show the project's saved recipe for a task (JSON)"),
    ):
        _p = recipes_subparsers.add_parser(_name, help=_help)
        _p.add_argument("--project", required=True, help="Project root folder")
        _p.add_argument("--modality", choices=["survey", "biometrics"], default="survey", help="Template modality (default: survey)")
        if _name != "templates":
            _p.add_argument("--task", required=True, help="Task name, e.g. ads")
        if _name != "load":
            _p.add_argument("--include-global", action="store_true", help="Also offer the global template library")

    _p = recipes_subparsers.add_parser(
        "where-options", help="The participants.tsv columns and values --where can select (JSON)"
    )
    _p.add_argument("--prism", required=True, help="PRISM dataset root (contains participants.tsv)")
    _p = recipes_subparsers.add_parser("formula-check", help="Evaluate a score formula on sample values (JSON)")
    _p.add_argument("--formula", required=True, help="Formula, e.g. 'max({a}, {b}) + {c}'")
    _p.add_argument("--items", default="", help="Comma-separated item names the score lists")
    _p.add_argument("--values", default="{}", help='Sample values as a JSON object, e.g. \'{"a": "65"}\'')
    _p = recipes_subparsers.add_parser("formula-latex", help="Show a score formula as LaTeX (JSON)")
    _p.add_argument("--formula", required=True, help="Formula, e.g. '({a} + {b}) / 2'")
    _p = recipes_subparsers.add_parser(
        "modalities", help="List the modalities the Recipe Builder offers for the project (JSON)"
    )
    _p.add_argument("--project", required=True, help="Project root folder")
    _p.add_argument(
        "--for-run", action="store_true",
        help="Instead: the modalities with data and recipes (the Recipes page), with the default",
    )

    parser_biometrics_excel = biometrics_subparsers.add_parser(
        "import-excel", help="Import biometrics templates/library from Excel"
    )
    parser_biometrics_excel.add_argument(
        "--excel", required=True, help="Path to Excel file"
    )
    parser_biometrics_excel.add_argument(
        "--output", default="biometrics_library", help="Output directory"
    )
    parser_biometrics_excel.add_argument(
        "--library-root",
        dest="library_root",
        help="If set, writes to <library-root>/biometrics instead of --output.",
    )
    parser_biometrics_excel.add_argument(
        "--sheet",
        default=0,
        help="Sheet name or index containing the data dictionary (e.g., 'Description').",
    )
    parser_biometrics_excel.add_argument(
        "--equipment",
        default="Legacy/Imported",
        help="Default Technical.Equipment value written to biometrics JSON (required by schema).",
    )
    parser_biometrics_excel.add_argument(
        "--supervisor",
        default="investigator",
        choices=["investigator", "physician", "trainer", "self"],
        help="Default Technical.Supervisor value written to biometrics JSON.",
    )

    parser_biosample = subparsers.add_parser("biosample", help="Biosample template and import")
    biosample_subparsers = parser_biosample.add_subparsers(dest="action", help="Action")
    parser_biosample_template = biosample_subparsers.add_parser(
        "template", help="Write the biosample Excel template"
    )
    parser_biosample_template.add_argument("--output", required=True, help="Path of the .xlsx to write")
    parser_biosample_import = biosample_subparsers.add_parser(
        "import", help="Import a filled biosample template (xlsx or csv) into a project"
    )
    parser_biosample_import.add_argument("--input", required=True, help="Filled template (.xlsx or .csv)")
    parser_biosample_import.add_argument("--project", required=True, help="Path to the PRISM project")
    from src.biosample_template import specimen_types

    parser_biosample_import.add_argument(
        "--specimen", choices=specimen_types(), default=None,
        help="Specimen type for panels that do not name one",
    )
    parser_biosample_import.add_argument(
        "--overwrite", action="store_true", default=False, help="Replace existing files"
    )
    parser_biosample_import.add_argument(
        "--dry-run", dest="dry_run", action="store_true", default=False,
        help="Show what would be written without writing",
    )
    parser_biosample_migrate = biosample_subparsers.add_parser(
        "migrate-wide", help="Convert a legacy wide blood sheet (one column group per analyte) to the template"
    )
    parser_biosample_migrate.add_argument("--input", required=True, help="Legacy wide sheet (.xlsx or .csv)")
    parser_biosample_migrate.add_argument(
        "--output", required=True, help="Path of the .xlsx to write (must end in .xlsx)"
    )
    parser_biosample_migrate.add_argument(
        "--panel", default="bloodhormones", help="Panel name for all rows (letters and digits only)"
    )
    parser_biosample_migrate.add_argument(
        "--specimen", choices=specimen_types(), default=None, help="Specimen type of the panel"
    )
    parser_biosample_migrate.add_argument("--id-column", dest="id_column", default=None, help="Participant column")
    parser_biosample_migrate.add_argument("--session-column", dest="session_column", default=None, help="Session column")
    parser_biosample_migrate.add_argument(
        "--overwrite", action="store_true", default=False, help="Replace an existing output file"
    )

    parser_dataset = subparsers.add_parser("dataset", help="Dataset helper commands")
    dataset_subparsers = parser_dataset.add_subparsers(dest="action", help="Action")

    parser_ds_bio = dataset_subparsers.add_parser(
        "build-biometrics-smoketest",
        help="Build a small PRISM-valid biometrics dataset from a codebook and dummy CSV",
    )
    parser_ds_bio.add_argument(
        "--codebook",
        default="test_dataset/Biometrics_variables.xlsx",
        help="Path to Biometrics codebook Excel (default: test_dataset/Biometrics_variables.xlsx)",
    )
    parser_ds_bio.add_argument(
        "--sheet",
        default="biometrics_codebook",
        help="Sheet name or index for the codebook (default: biometrics_codebook)",
    )
    parser_ds_bio.add_argument(
        "--data",
        default="test_dataset/Biometrics_dummy_data.csv",
        help="Path to dummy biometrics data CSV with participant_id column",
    )
    parser_ds_bio.add_argument(
        "--output",
        default="test_dataset/_tmp_prism_biometrics_dataset",
        help="Output dataset directory (must be empty or non-existent)",
    )
    parser_ds_bio.add_argument(
        "--library-root",
        default="library",
        help="Library root directory to write templates into (creates <library-root>/biometrics)",
    )
    parser_ds_bio.add_argument(
        "--name",
        default="PRISM Biometrics Smoketest",
        help="Dataset name for dataset_description.json",
    )
    parser_ds_bio.add_argument(
        "--authors",
        nargs="+",
        default=None,
        help="Authors for dataset_description.json (default: empty list)",
    )
    parser_ds_bio.add_argument(
        "--session",
        default="ses-01",
        help="Session folder label to use (default: ses-01)",
    )
    parser_ds_bio.add_argument(
        "--equipment",
        default="Legacy/Imported",
        help="Default Technical.Equipment value for generated biometrics templates",
    )

    parser_ds_hostile = dataset_subparsers.add_parser(
        "build-hostile-demo",
        help="Build an adversarial PRISM dataset exercising edge cases across "
        "sociodemographics, biometrics, environment/MRI, and subject/session ids",
    )
    parser_ds_hostile.add_argument(
        "--output",
        default="examples/hostile_demo",
        help="Output dataset directory (must be empty or non-existent)",
    )
    parser_ds_hostile.add_argument(
        "--seed",
        type=int,
        default=20260620,
        help="Deterministic RNG seed (default: 20260620)",
    )
    parser_ds_hostile.add_argument(
        "--domains",
        default="all",
        help="Comma-separated domains to include: sociodemo,biometrics,"
        "environment_mri,subject_session,all (default: all)",
    )
    parser_ds_hostile.add_argument(
        "--use-datalad",
        action="store_true",
        help="Create the project as a DataLad dataset (default: off)",
    )
    parser_ds_hostile.add_argument(
        "--name",
        default="hostile_demo",
        help="Dataset name for dataset_description.json (letters/numbers/_/- only)",
    )
    parser_ds_hostile.add_argument(
        "--guide",
        action="store_true",
        help="Also write DEMO_GUIDE.md enumerating injected cases and expected outcomes",
    )
    parser_ds_hostile.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_ds_matrix = dataset_subparsers.add_parser(
        "validation-matrix",
        help="Inject known defects one at a time into a clean control project and show what "
        "the validator reported (detected / wrong code / missed)",
    )
    parser_ds_matrix.add_argument(
        "--output",
        required=True,
        help="Folder for the clean control project (must be empty or non-existent)",
    )
    parser_ds_matrix.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_dataset_cleanup = dataset_subparsers.add_parser(
        "cleanup-project-metadata",
        help="Remove legacy converter-written session metadata from project.json",
    )
    parser_dataset_cleanup.add_argument(
        "--project",
        required=True,
        help="Project root folder or direct path to project.json",
    )
    parser_dataset_cleanup.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be removed without writing changes",
    )
    parser_dataset_cleanup.add_argument(
        "--recursive",
        action="store_true",
        help="Treat --project as a folder and clean every project.json beneath it",
    )
    parser_dataset_cleanup.add_argument(
        "--drop-task-definitions",
        action="store_true",
        help="Also remove TaskDefinitions for a stricter project-page-only cleanup",
    )
    parser_dataset_cleanup.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_dataset_rename_subjects = dataset_subparsers.add_parser(
        "rename-subjects",
        help="Rename subject IDs across a PRISM/BIDS dataset (DataLad-aware, one commit per subject)",
    )
    parser_dataset_rename_subjects.add_argument(
        "--project",
        required=True,
        help="Dataset/project root folder",
    )
    parser_dataset_rename_subjects.add_argument(
        "--mode",
        default="last3",
        choices=["last3", "example_keep"],
        help="Rewrite rule: 'last3' keeps the last 3 characters of each subject ID, "
        "'example_keep' keeps the part of --example-subject matching --keep-fragment "
        "(default: last3)",
    )
    parser_dataset_rename_subjects.add_argument(
        "--example-subject",
        default=None,
        help="Required for --mode example_keep: one current subject ID to define the rule from "
        "(e.g. sub-1291003)",
    )
    parser_dataset_rename_subjects.add_argument(
        "--keep-fragment",
        default=None,
        help="Required for --mode example_keep: the part of --example-subject that should stay "
        "(e.g. 003)",
    )
    parser_dataset_rename_subjects.add_argument(
        "--add-text", default=None, help="Text to add to every affected subject ID (with --mode example_keep)"
    )
    parser_dataset_rename_subjects.add_argument(
        "--add-position",
        choices=["prepend", "append"],
        default=None,
        help="Where --add-text goes (default: prepend)",
    )
    parser_dataset_rename_subjects.add_argument(
        "--allow-many-to-one",
        action="store_true",
        help="Allow multiple source subject IDs to map to one target ID (safe merge only)",
    )
    parser_dataset_rename_subjects.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the mapping and report conflicts without renaming anything",
    )
    parser_dataset_rename_subjects.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Apply without an interactive confirmation prompt",
    )
    parser_dataset_rename_subjects.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON instead of progress lines"
    )

    parser_dataset_rewrite_entities = dataset_subparsers.add_parser(
        "rewrite-entities",
        help=(
            "Rename or delete a non-subject BIDS entity (task/acq/run/ses/etc.) across a "
            "dataset's filenames (DataLad-aware). Matches the Studio GUI's File Management "
            "-> 'Edit BIDS Filename Parts' action. Use 'rename-subjects' for the sub- entity."
        ),
    )
    parser_dataset_rewrite_entities.add_argument(
        "--project",
        required=True,
        help="Dataset/project root folder",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--modality",
        default=None,
        help="Modality to rewrite within (e.g. beh, physio, eeg). Required unless "
        "--list-modalities is used.",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--entity",
        default=None,
        help="BIDS entity/part to rewrite, with or without a leading underscore "
        "(e.g. task, acq, run, ses). The sub entity is not supported here — use "
        "'dataset rename-subjects'.",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--operation",
        default="rename",
        choices=["rename", "delete"],
        help="'rename' replaces the entity's value; 'delete' removes the entity entirely "
        "(default: rename)",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--current-value",
        default=None,
        help="Only rewrite files where the entity currently has this value "
        "(default: match all values)",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--replacement",
        default=None,
        help="New value for the entity. Required when --operation is 'rename'.",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--list-modalities",
        action="store_true",
        help="List available modalities for --project and exit",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--list-entities",
        action="store_true",
        help="List available entities/values for --project and --modality, and exit",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the rewrite and report conflicts without renaming anything",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Apply without an interactive confirmation prompt",
    )
    parser_dataset_rewrite_entities.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON instead of progress lines"
    )

    parser_dataset_rename_sessions = dataset_subparsers.add_parser(
        "rename-sessions",
        help="Rename session labels (ses-XXX) across a dataset (DataLad-aware). Matches the "
        "Studio GUI's File Management session rewrite. Labels are never zero-padded or "
        "otherwise normalized.",
    )
    parser_dataset_rename_sessions.add_argument(
        "--project", required=True, help="Dataset/project root folder"
    )
    parser_dataset_rename_sessions.add_argument(
        "--example-session",
        required=True,
        help="One current session label to define the rule from (e.g. ses-baseline1)",
    )
    parser_dataset_rename_sessions.add_argument(
        "--keep-fragment",
        default=None,
        help="The part of --example-session that should stay (e.g. baseline)",
    )
    parser_dataset_rename_sessions.add_argument(
        "--add-text", default=None, help="Text to add to every affected session label"
    )
    parser_dataset_rename_sessions.add_argument(
        "--add-position",
        choices=["prepend", "append"],
        default=None,
        help="Where --add-text goes (default: prepend)",
    )
    parser_dataset_rename_sessions.add_argument(
        "--allow-many-to-one",
        action="store_true",
        help="Allow multiple source session labels to map to one target (safe merge only)",
    )
    parser_dataset_rename_sessions.add_argument(
        "--dry-run", action="store_true", help="Preview the mapping without renaming anything"
    )
    parser_dataset_rename_sessions.add_argument(
        "--yes", "-y", action="store_true", help="Apply without an interactive confirmation prompt"
    )
    parser_dataset_rename_sessions.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_dataset_renumber_runs = dataset_subparsers.add_parser(
        "renumber-runs",
        help="Close gaps in run-XX sequences (e.g. run-01, run-03 -> run-01, run-02), "
        "DataLad-aware. Matches the Studio GUI's File Management run renumbering.",
    )
    parser_dataset_renumber_runs.add_argument(
        "--project", required=True, help="Dataset/project root folder"
    )
    parser_dataset_renumber_runs.add_argument(
        "--dry-run", action="store_true", help="Preview the renames without changing files"
    )
    parser_dataset_renumber_runs.add_argument(
        "--yes", "-y", action="store_true", help="Apply without an interactive confirmation prompt"
    )
    parser_dataset_renumber_runs.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_dataset_undo = dataset_subparsers.add_parser(
        "undo",
        help="Reverse the most recent File Management operation (subject/session/entity "
        "rewrite, run renumbering). Matches the Studio GUI's 'Undo Last Operation'.",
    )
    parser_dataset_undo.add_argument(
        "--project", required=True, help="Dataset/project root folder"
    )
    parser_dataset_undo.add_argument(
        "--dry-run", action="store_true", help="Show what would be undone without changing files"
    )
    parser_dataset_undo.add_argument(
        "--yes", "-y", action="store_true", help="Undo without an interactive confirmation prompt"
    )
    parser_dataset_undo.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_ds_bio.add_argument(
        "--supervisor",
        default="investigator",
        choices=["investigator", "physician", "trainer", "self"],
        help="Default Technical.Supervisor value for generated biometrics templates",
    )

    parser_anonymize = subparsers.add_parser(
        "anonymize",
        help="Anonymize a dataset for sharing (randomize participant IDs, mask copyrighted questions)",
    )
    parser_anonymize.add_argument(
        "--dataset", required=True, help="Path to the PRISM dataset to anonymize"
    )
    parser_anonymize.add_argument(
        "--output",
        help="Path for the anonymized output dataset (default: <dataset>_anonymized)",
    )
    parser_anonymize.add_argument(
        "--mapping",
        help="Path to save/load the ID mapping file (default: code/anonymization_map.json of the project itself, never in the output)",
    )
    parser_anonymize.add_argument(
        "--id-length",
        type=int,
        default=6,
        help="Length of randomized ID codes (default: 6)",
    )
    parser_anonymize.add_argument(
        "--random",
        action="store_true",
        help="Use truly random IDs (default: deterministic based on original IDs)",
    )
    parser_anonymize.add_argument(
        "--force",
        action="store_true",
        help="No effect (kept for existing scripts): a pseudonym once given stays, new participants are added",
    )
    parser_anonymize.add_argument(
        "--mask-questions",
        action="store_true",
        help="Mask copyrighted question text (e.g., 'ADS Question 1' instead of full text)",
    )

    parser_template_export = subparsers.add_parser(
        "template-export",
        help="Export a reusable project template ZIP without subject folders",
    )
    parser_template_export.add_argument(
        "--project",
        required=True,
        help="Project root folder to export as template",
    )
    parser_template_export.add_argument(
        "--output",
        default=None,
        help="Output ZIP path (default: <project>_template_export.zip in --output-folder, or next to the project)",
    )
    parser_template_export.add_argument(
        "--output-folder", default=None, help="Folder for the default-named ZIP (default: next to the project)"
    )
    parser_template_export.add_argument(
        "--validation-mode",
        choices=["both", "bids", "prism", "ignore"],
        default="both",
        help="Validation that must pass before exporting (default: both, as in Studio)",
    )
    parser_template_export.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_modality = subparsers.add_parser(
        "modality",
        help="Propose a new PRISM modality",
    )
    modality_subparsers = parser_modality.add_subparsers(
        dest="action", help="Modality actions"
    )
    parser_modality_propose = modality_subparsers.add_parser(
        "propose",
        help="Check a modality proposal (workbook, YAML or JSON) plus a sample "
        "data file and generate schema, example sidecar, fixture dataset and "
        "REGISTRATION.md",
    )
    parser_modality_propose.add_argument(
        "proposal", help="Proposal file (.xlsx, .yml, .yaml or .json)"
    )
    parser_modality_propose.add_argument(
        "--sample", required=True, help="Synthetic sample data file in the modality's format"
    )
    parser_modality_propose.add_argument(
        "--out", help="Output folder for the generated files (required unless --check)"
    )
    parser_modality_propose.add_argument(
        "--check", action="store_true", help="Validate only; write nothing"
    )
    parser_modality_propose.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_doi = subparsers.add_parser("doi", help="Check a DOI online (Crossref, then DataCite)")
    doi_subparsers = parser_doi.add_subparsers(dest="action", required=True, help="DOI actions")
    _p = doi_subparsers.add_parser("lookup", help="Print the short citation of a DOI (exit 1 unless found)")
    _p.add_argument("doi", help="10.xxxx/... or https://doi.org/10.xxxx/...")
    _p.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_orcid = subparsers.add_parser("orcid", help="Look up ORCID iDs online")
    orcid_subparsers = parser_orcid.add_subparsers(dest="action", required=True, help="ORCID actions")
    _p = orcid_subparsers.add_parser("search", help="List ORCID candidates for a name (exit 1 when the lookup fails)")
    _p.add_argument("--given-names", dest="given_names", default="", help="Given names")
    _p.add_argument("--family-name", dest="family_name", default="", help="Family name")
    _p.add_argument("--limit", default="", help="Maximum candidates (default 5)")
    _p.add_argument("--current-orcid", dest="current_orcid", default="", help="An ORCID iD to keep among the candidates")
    _p.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_terms = subparsers.add_parser(
        "terms",
        help="List, show and look up shipped metric terms (term registry)",
    )
    terms_subparsers = parser_terms.add_subparsers(dest="action", help="Term actions")
    for _name, _help in (
        ("list", "List the shipped terms"),
        ("show", "Show one term (ID, local name, label, alias or equivalent)"),
        ("freeze", "Add new survey IDs to the released list (survey only; refuses when a released ID is gone)"),
        ("resolve", "Give a project's survey sidecar columns their official item IDs (or the reason for none)"),
        ("suggest", "Relate a column name to the registry (similar official terms)"),
        ("check-links", "Check your own mapping files (links from PRISM IDs to external vocabularies) with the specification's checker"),
        ("coverage", "Count which IDs have a link to an outside vocabulary (direct, via the parent, none), per modality"),
        ("export-links", "Write the links of mappings/ as SSSOM, the standard form a reasoner reads (official links, plus a project's own)"),
        ("propose", "Build a proposal for a new metric from a sidecar column (sends nothing unless --open)"),
    ):
        _p = terms_subparsers.add_parser(_name, help=_help)
        if _name == "show":
            _p.add_argument("term", help="Term ID, e.g. prism:cortisol, or a local name")
        if _name == "check-links":
            _where = _p.add_mutually_exclusive_group(required=True)
            _where.add_argument("--dir", help="A folder of mapping files: <modality>/<family>.json")
            _where.add_argument("--project", help="A PRISM project: its local links (code/specification/mappings) are checked")
        if _name == "coverage":
            _p.add_argument("--project", help="Count this project's own terms and links too")
            _p.add_argument("--missing", action="store_true", help="List the IDs that have no link at all")
        if _name == "export-links":
            _p.add_argument("--project", help="Also export this project's own links (code/specification/mappings)")
            _p.add_argument("--out", help="Write the table to this file instead of printing it")
        if _name == "resolve":
            _p.add_argument("--sidecar", required=True, help="The survey sidecar .json")
            _p.add_argument("--project", help="Also use this project's own survey fingerprints (code/specification/survey/)")
        if _name == "suggest":
            _p.add_argument("column", help="Column name as it appears in your sidecar")
            _p.add_argument("--specimen", help="Technical.SpecimenType of the sidecar")
        if _name == "propose":
            source = _p.add_mutually_exclusive_group(required=True)
            source.add_argument("--sidecar", help="The sidecar .json holding the column")
            source.add_argument(
                "--data",
                help="A data file (.tsv): its sidecar is resolved with BIDS inheritance (root-level plus "
                "subject-level), like the validator reads it",
            )
            _p.add_argument("--column", required=True, help="The column to propose as a new metric")
            _p.add_argument("--label", help="Name for the new term (default: the column name)")
            _p.add_argument("--link", action="append", help=_LINK_HELP)
            _p.add_argument("--open", action="store_true", help="Open the prefilled proposal form in the browser")
            _p.add_argument("--out", help="Also save the proposal to this file (to send it to a maintainer without GitHub)")
        if _name != "export-links":  # it exports every modality
            _p.add_argument(
                "--modality", default=None if _name == "coverage" else "biosample",
                choices=sorted(_rules.term_modalities) if _name == "propose" else None,
                help="Modality of the registry (coverage: every modality when omitted)",
            )
        _p.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_spec = subparsers.add_parser(
        "spec",
        help="Your project's own, not yet official specification (local metrics) and sharing it",
    )
    spec_subparsers = parser_spec.add_subparsers(dest="action", help="Specification actions")
    parser_spec_local = spec_subparsers.add_parser("local", help="List, add and remove the project's local items")
    spec_local_subparsers = parser_spec_local.add_subparsers(dest="local_action", help="Local actions")
    spec_subparsers.add_parser(
        "catalog", help="List what can be proposed (kinds of data, lists, known measurements)"
    ).add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_update = spec_subparsers.add_parser(
        "update", help="Download the newest specification (schemas and terms); no project changes version"
    )
    parser_spec_update.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_example = spec_subparsers.add_parser(
        "example", help="Show what a kind of data accepts, with the example of a library template"
    )
    parser_spec_example.add_argument("--modality", required=True, help="The kind of data, for example biosample")
    parser_spec_example.add_argument("--template", help="Library template stem (default: the first)")
    parser_spec_example.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_values = spec_subparsers.add_parser(
        "propose-values", help="Propose missing choices in a list, without a project (sends nothing unless --open)"
    )
    parser_spec_values.add_argument("--modality", required=True, help="The kind of data, for example biosample")
    parser_spec_values.add_argument("--field", required=True, help="The list, for example Technical.SpecimenType")
    parser_spec_values.add_argument("--value", action="append", required=True, help="A value to propose (repeatable)")
    parser_spec_values.add_argument("--not-sure", action="store_true", help="Say you are not sure which kind of data this belongs to")
    parser_spec_values.add_argument("--closest", help="With --not-sure: the closest kind of data")
    parser_spec_values.add_argument("--entry", action="append", help="A field you filled in, as FIELD=VALUE (repeatable)")
    parser_spec_values.add_argument("--out", help="Also save the proposal document (format v2) to this file")
    parser_spec_values.add_argument("--open", action="store_true", help="Open the prefilled proposal form in the browser")
    parser_spec_values.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_metric = spec_subparsers.add_parser(
        "propose-metric", help="Propose a missing measurement, without a project (sends nothing unless --open)"
    )
    parser_spec_metric.add_argument("--name", required=True, help="Name of the measurement, for example DHEA")
    parser_spec_metric.add_argument("--description", required=True, help="What it measures")
    parser_spec_metric.add_argument("--units", help="Unit, for example pg/mL or dB (a variable has a unit or --level, not both)")
    parser_spec_metric.add_argument("--specimen", help="Sample type, for example saliva (kinds with a sample type, such as biosample)")
    parser_spec_metric.add_argument("--level", action="append", help="A level as CODE=LABEL instead of a unit (repeatable; kinds without sample type)")
    parser_spec_metric.add_argument("--group", help="Optional heading the measurement is listed under, for example 'Air quality' (1-60 characters)")
    parser_spec_metric.add_argument("--cf-standard-name", help="Optional CF standard name, for example air_temperature (kinds without sample type)")
    parser_spec_metric.add_argument("--link", action="append", help=_LINK_HELP)
    parser_spec_metric.add_argument("--alias", action="append", help="Another name for it (repeatable)")
    parser_spec_metric.add_argument("--modality", default="biosample", help="The kind of data (default: biosample)")
    parser_spec_metric.add_argument("--project", help="A project whose own sample types are accepted too (optional)")
    parser_spec_metric.add_argument("--not-sure", action="store_true", help="Say you are not sure which kind of data this belongs to")
    parser_spec_metric.add_argument("--closest", help="With --not-sure: the closest kind of data")
    parser_spec_metric.add_argument("--entry", action="append", help="A field you filled in, as FIELD=VALUE (repeatable)")
    parser_spec_metric.add_argument("--out", help="Also save the proposal document (format v2) to this file")
    parser_spec_metric.add_argument("--open", action="store_true", help="Open the prefilled proposal form in the browser")
    parser_spec_metric.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_kind = spec_subparsers.add_parser(
        "propose-new-kind", help="Propose a whole new kind of data, without a project (sends nothing unless --open)"
    )
    parser_spec_kind.add_argument("--description", help="What the data is and how it is recorded (or give --measured and --holds instead)")
    parser_spec_kind.add_argument("--measured", help="Instead of --description: what is measured")
    parser_spec_kind.add_argument("--device", help="With --measured: the device or lab (optional)")
    parser_spec_kind.add_argument("--holds", help="With --measured: what one file holds")
    parser_spec_kind.add_argument("--row", help="With --measured: what one row is (optional)")
    parser_spec_kind.add_argument("--sample", required=True, help="A sample data file (UTF-8 text), pasted into the form by you")
    parser_spec_kind.add_argument("--name", help="A suggested name (lowercase letters and digits; names BIDS or PRISM already use are refused)")
    parser_spec_kind.add_argument("--closest", help="The closest existing kind of data")
    parser_spec_kind.add_argument("--out", help="Also save the proposal text to this file")
    parser_spec_kind.add_argument("--open", action="store_true", help="Open the prefilled proposal form in the browser")
    parser_spec_kind.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_name = spec_subparsers.add_parser("check-kind-name", help="Check that a suggested name for a new kind of data is free")
    parser_spec_name.add_argument("name", help="The suggested name")
    parser_spec_name.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser_spec_propose = spec_subparsers.add_parser(
        "propose", help="Share a local term with the PRISM community (sends nothing unless --open)"
    )
    for _name, _parser in (
        ("list", spec_local_subparsers.add_parser("list", help="List the project's local specification items")),
        ("add-term", spec_local_subparsers.add_parser("add-term", help="Make a column's metric a local term, so it validates now")),
        ("remove", spec_local_subparsers.add_parser("remove", help="Remove a local term (and its local children)")),
        ("add-values", spec_local_subparsers.add_parser("add-values", help="Allow new values of a field in this project (for example a new SpecimenType)")),
        ("remove-values", spec_local_subparsers.add_parser("remove-values", help="Remove values added with add-values")),
        ("add-survey", spec_local_subparsers.add_parser("add-survey", help="Register a survey's item wording and scales as local fingerprints (no item text is stored)")),
        ("remove-survey", spec_local_subparsers.add_parser("remove-survey", help="Remove a task's local survey fingerprints")),
        ("propose", parser_spec_propose),
    ):
        _parser.add_argument("--project", required=True, help="The PRISM project folder")
        _parser.add_argument("--modality", default="biosample", choices=sorted(_rules.term_modalities) if _name in ("add-term", "remove") else None, help="Modality of the terms or schema")
        _parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
        if _name == "add-term":
            _source = _parser.add_mutually_exclusive_group(required=True)
            _source.add_argument("--sidecar", help="The sidecar .json holding the column")
            _source.add_argument("--data", help="A data file (.tsv): its sidecar is resolved with BIDS inheritance")
            _parser.add_argument("--column", required=True, help="The column whose metric becomes a local term")
            _parser.add_argument("--label", help="Name for the new term (default: the column name)")
            _parser.add_argument("--link", action="append", help=_LINK_HELP)
        if _name in ("add-values", "remove-values"):
            _parser.add_argument("--field", required=True, help="The sidecar field, for example Technical.SpecimenType")
            _parser.add_argument("--value", action="append", required=True, help="A value to allow (repeatable)")
        if _name in ("remove",):
            _parser.add_argument("term", help="Term ID, for example prism:dhea-s")
        if _name == "add-survey":
            _parser.add_argument("--sidecar", required=True, help="The survey sidecar .json")
            _parser.add_argument("--language", help="Register only this language of the wording (default: every language the sidecar carries)")
        if _name == "remove-survey":
            _parser.add_argument("task", help="The task name, for example mytask")
        if _name == "propose":
            _what = _parser.add_mutually_exclusive_group()
            _what.add_argument("--term", action="append", help="A local term to share, for example prism:dhea-s (repeatable)")
            _what.add_argument("--all", action="store_true", help="Share every local term and the schema additions of the project")
            _parser.add_argument("--patch", action="store_true", help="Share the project's schema additions (alone, or with --term)")
            _parser.add_argument("--out", help="Also save the proposal document (format v2) to this file")
            _parser.add_argument("--open", action="store_true", help="Open the prefilled proposal form in the browser")

    parser_modality_version = subparsers.add_parser(
        "modality-version",
        help="Pin, list and update per-modality schema versions of a project",
    )
    mv_subparsers = parser_modality_version.add_subparsers(
        dest="action", help="Modality version actions"
    )
    mv_actions = {
        "status": "Show pinned versions and available updates",
        "list": "List the available versions of one or all modalities",
        "pin": "Pin modalities (default: those present in the project)",
        "update": "Move one modality to the latest version (pins it if it has no pin; for 'terms': follow the newest again); refuses while a template fails it",
        "ensure": "Pin the latest version of every modality in use that has no pin (what Studio does on project open)",
        "freeze": "Keep one modality at its pinned version (not for terms: they are not announced)",
        "set": "Switch one modality or 'terms' to any available version, older or newer",
    }
    for mv_name, mv_help in mv_actions.items():
        mv_parser = mv_subparsers.add_parser(mv_name, help=mv_help)
        if mv_name == "list":
            mv_parser.add_argument("name", nargs="?", help="Modality (default: all)")
            mv_parser.add_argument("--project", help="Project folder: also say which version it uses")
        else:
            mv_parser.add_argument("project", help="Project folder")
        if mv_name == "pin":
            mv_parser.add_argument("names", nargs="*", help="Modalities to pin")
        if mv_name in ("update", "freeze", "set"):
            mv_parser.add_argument("name", help="Modality name, or 'terms'")
        if mv_name == "set":
            mv_parser.add_argument("version", help="X.Y.Z, or for terms a release tag vX.Y.Z or 'latest' (follow the newest, no pin)")
        if mv_name == "update":
            mv_parser.add_argument(
                "--check", action="store_true",
                help="Only check: validate every template of the project against the latest version, write nothing",
            )
        mv_parser.add_argument(
            "--json", action="store_true", help="Emit machine-readable JSON"
        )

    parser_survey_validate = survey_subparsers.add_parser(
        "validate",
        help="Validate survey library for item-key uniqueness and schema "
        "compliance (not answer-value/range checks; those run in the Studio "
        "GUI's convert-and-validate step)",
    )
    parser_survey_validate.add_argument(
        "--library", default="survey_library", help="Path to survey library"
    )

    parser_survey_export_lss = survey_subparsers.add_parser(
        "export-lss",
        help="Export PRISM survey template JSON file(s) to a LimeSurvey .lss file. "
        "Matches the Studio GUI's Survey Generator 'Quick Export' action.",
    )
    parser_survey_export_lss.add_argument(
        "files", nargs="+", help="One or more PRISM survey template JSON files"
    )
    parser_survey_export_lss.add_argument(
        "--output", required=True, help="Path to write the .lss file"
    )
    parser_survey_export_lss.add_argument(
        "--language", default="en", help="Primary export language (default: en)"
    )
    parser_survey_export_lss.add_argument(
        "--languages",
        default=None,
        help="Comma-separated language codes to include (default: --language only)",
    )
    parser_survey_export_lss.add_argument(
        "--base-language",
        default=None,
        help="Base language code (default: --language)",
    )
    parser_survey_export_lss.add_argument(
        "--no-matrix",
        dest="matrix",
        action="store_false",
        default=True,
        help="Do not group questions with identical answer options into a "
        "LimeSurvey array/matrix question (default: grouped, matching the "
        "Survey Customizer's export behavior)",
    )
    parser_survey_export_lss.add_argument(
        "--no-matrix-global",
        dest="matrix_global",
        action="store_false",
        default=True,
        help="When grouping into matrices, only group consecutive questions "
        "with identical options rather than all matching questions in the "
        "file (default: all matching questions)",
    )

    parser_survey_export_lss.add_argument(
        "--include",
        default=None,
        help="Comma-separated question codes to keep (single template only; "
        "default: all questions). Matches un-ticking questions in the GUI.",
    )

    parser_survey_export_pavlovia = survey_subparsers.add_parser(
        "export-pavlovia",
        help="Export a PRISM survey template to a Pavlovia/PsychoPy experiment",
    )
    parser_survey_export_pavlovia.add_argument(
        "json_path", help="Path to the PRISM survey template JSON"
    )
    parser_survey_export_pavlovia.add_argument(
        "--output", default=None, help="Output directory (default: alongside the input file)"
    )
    parser_survey_export_pavlovia.add_argument(
        "--experiment-name", default=None, help="Override the experiment/task name"
    )
    parser_survey_export_pavlovia.add_argument(
        "--language",
        "-l",
        default=None,
        help="Language code to export (default: template's own default language). "
        "Pavlovia export is single-language scoped.",
    )

    parser_survey_export_pavlovia.add_argument(
        "--include",
        default=None,
        help="Comma-separated question codes to keep (default: all questions)",
    )

    parser_survey_customizer_groups = survey_subparsers.add_parser(
        "customizer-groups",
        help="Build Survey Customizer groups from PRISM templates and write the "
        "customization JSON used by 'export-lss-customized'. Matches loading "
        "templates into the Studio GUI's Survey Customizer.",
    )
    parser_survey_customizer_groups.add_argument(
        "--template",
        required=True,
        action="append",
        help="PRISM survey template JSON (repeat for several templates)",
    )
    parser_survey_customizer_groups.add_argument(
        "--output", required=True, help="Path to write the customization JSON"
    )
    parser_survey_customizer_groups.add_argument(
        "--language", default="en", help="Display language (default: en)"
    )
    parser_survey_customizer_groups.add_argument(
        "--runs",
        type=int,
        default=1,
        help="Repeat each template as this many run groups (default: 1)",
    )

    parser_survey_export_lss_customized = survey_subparsers.add_parser(
        "export-lss-customized",
        help="Export a Survey Customizer-style customization JSON to a LimeSurvey "
        ".lss file. Matches the Studio GUI's Survey Customizer 'Export' action.",
    )
    parser_survey_export_lss_customized.add_argument(
        "--customization-json",
        required=True,
        help="Path to a customization JSON file (the 'groups' structure produced by "
        "the Survey Customizer's own 'Preview/Copy JSON' action)",
    )
    parser_survey_export_lss_customized.add_argument(
        "--output", required=True, help="Path to write the .lss file"
    )
    parser_survey_export_lss_customized.add_argument(
        "--language", default="en", help="Primary export language (default: en)"
    )
    parser_survey_export_lss_customized.add_argument(
        "--languages",
        default=None,
        help="Comma-separated language codes to include (default: --language only)",
    )
    parser_survey_export_lss_customized.add_argument(
        "--base-language",
        default=None,
        help="Base language code (default: --language)",
    )
    parser_survey_export_lss_customized.add_argument(
        "--survey-title",
        default=None,
        help="Override survey title (default: from customization JSON, if present)",
    )
    parser_survey_export_lss_customized.add_argument(
        "--no-matrix",
        action="store_true",
        help="Disable grouping identical-option questions into matrices",
    )
    parser_survey_export_lss_customized.add_argument(
        "--no-matrix-global",
        action="store_true",
        help="Only matrix-group consecutive questions, not all identical-option ones",
    )

    parser_survey_export_questionnaire_docx = survey_subparsers.add_parser(
        "export-questionnaire-docx",
        help="Render a PRISM survey template as a paper-pencil Word (.docx) "
        "questionnaire. Matches the 'Export Word' action shared by the Studio "
        "GUI's Template Editor and Survey Customizer pages.",
    )
    parser_survey_export_questionnaire_docx.add_argument(
        "--template", required=True, help="Path to a PRISM survey template JSON file"
    )
    parser_survey_export_questionnaire_docx.add_argument(
        "--output", required=True, help="Path to write the file (.docx, or .html with --format html)"
    )
    parser_survey_export_questionnaire_docx.add_argument(
        "--format",
        choices=["docx", "html"],
        default="docx",
        help="docx (default) or html: the on-screen preview Studio shows for 'Preview Questionnaire'",
    )
    parser_survey_export_questionnaire_docx.add_argument(
        "--language", default="en", help="Export language (default: en)"
    )
    parser_survey_export_questionnaire_docx.add_argument(
        "--variant-id", default=None, help="Optional VariantID to render (default: all)"
    )
    parser_survey_export_questionnaire_docx.add_argument(
        "--options-json",
        default=None,
        help="Rendering options as a JSON file path or inline JSON string (e.g. "
        '\'{"show_item_codes": true, "font_size": 11}\'). See '
        "render_questionnaire_docx's docstring for available keys.",
    )

    parser_survey_item_map = survey_subparsers.add_parser(
        "item-map",
        help="Map a survey file's column names onto a project template's item IDs "
        "(stored in code/item_maps; used by later conversions)",
    )
    parser_survey_item_map.add_argument("--input", required=True, help="Survey file (.xlsx/.csv/.tsv/.lsa)")
    parser_survey_item_map.add_argument("--project", required=True, help="Project folder")
    parser_survey_item_map.add_argument(
        "--task", help="Task to map (without it: list the tasks whose items the file does not cover)"
    )
    parser_survey_item_map.add_argument(
        "--accept", action="store_true", help="Save the suggested mapping (without --accept/--set nothing is written)"
    )
    parser_survey_item_map.add_argument(
        "--set", nargs="+", metavar="ITEM=COLUMN", help="Set rows by hand (ITEM= clears a row); overrides --accept"
    )

    parser_survey_limesurvey = survey_subparsers.add_parser(
        "import-limesurvey",
        help="Import the questionnaires of a LimeSurvey .lss/.lsa as PRISM templates. "
        "Matches the Studio Template Editor's 'Import Template Source' for .lss/.lsa.",
    )
    parser_survey_limesurvey.add_argument("--input", required=True, help="Path to .lsa/.lss file")
    parser_survey_limesurvey.add_argument(
        "--split", choices=["group", "question", "survey"], default="group",
        help="One template per question group (default), per question, or for the whole survey",
    )
    parser_survey_limesurvey.add_argument(
        "--list", action="store_true", help="Only list the questionnaires found (default without --select)"
    )
    parser_survey_limesurvey.add_argument(
        "--select", nargs="+", metavar="KEY",
        help="Questionnaire key(s) from the listing (e.g. g30), or 'all'",
    )
    parser_survey_limesurvey.add_argument(
        "--name",
        help="With a single --select KEY: name the template this instead of the group's name "
        "(becomes Study.OriginalName; the file name is derived from it)",
    )
    parser_survey_limesurvey.add_argument("--output", help="Directory for the template JSON files")
    parser_survey_limesurvey.add_argument(
        "--project", help="Project folder whose library (code/library/survey) is also searched for a matching template"
    )
    parser_survey_limesurvey.add_argument(
        "--use-library", action="store_true",
        help="With --select: write the matching library template (the survey's item codes are saved in the "
        "project item map, so --project is required) instead of the imported questionnaire; only for exact/high matches",
    )

    parser_survey_codebook = survey_subparsers.add_parser(
        "import-codebook",
        help="Import the instrument groups of an Excel/CSV/TSV codebook as PRISM templates. "
        "Matches the Studio Template Editor's 'Import Template Source' for .xlsx/.csv/.tsv.",
    )
    parser_survey_codebook.add_argument("--input", required=True, help="Path to the .xlsx/.csv/.tsv codebook")
    parser_survey_codebook.add_argument(
        "--list", action="store_true", help="Only list the groups found (default without --select)"
    )
    parser_survey_codebook.add_argument(
        "--select", nargs="+", metavar="KEY", help="Group key(s) from the listing (the variable prefix), or 'all'"
    )
    parser_survey_codebook.add_argument("--output", help="Directory for the template JSON files")
    parser_survey_codebook.add_argument(
        "--project", help="Project folder whose library (code/library/survey) is also searched for a matching template"
    )

    parser_survey_pavlovia = survey_subparsers.add_parser(
        "import-pavlovia",
        help="Import the pages of a Pavlovia (SurveyJS) survey .json as PRISM templates. "
        "Matches the Studio Template Editor's 'Import Template Source' for a Pavlovia survey.",
    )
    parser_survey_pavlovia.add_argument("--input", required=True, help="Path to the Pavlovia survey .json")
    parser_survey_pavlovia.add_argument(
        "--split", choices=["page", "survey"], default="page",
        help="One template per survey page (default) or for the whole survey",
    )
    parser_survey_pavlovia.add_argument(
        "--list", action="store_true", help="Only list the questionnaires found (default without --select)"
    )
    parser_survey_pavlovia.add_argument(
        "--select", nargs="+", metavar="KEY", help="Questionnaire key(s) from the listing (e.g. p1), or 'all'"
    )
    parser_survey_pavlovia.add_argument("--output", help="Directory for the template JSON files")
    parser_survey_pavlovia.add_argument(
        "--language", help="Language of the survey texts, e.g. de or de-AT (the file has none; default: its locale, else en)"
    )
    parser_survey_pavlovia.add_argument(
        "--software-version", help="Pavlovia release/date to write as Technical.SoftwareVersion (the file has none)"
    )
    parser_survey_pavlovia.add_argument(
        "--project", help="Project folder whose library (code/library/survey) is also searched for a matching template"
    )

    parser_survey_answer_codes = survey_subparsers.add_parser(
        "answer-codes",
        help="List a template's answer codes that are not numbers (e.g. ADS0..ADS3) with suggested numbers, or "
        "give them numbers with --set: Levels get the numbers, LimeSurvey.answerCodes keeps the stored codes, and "
        "'survey convert' reads the stored codes as their numbers.",
    )
    parser_survey_answer_codes.add_argument("--template", required=True, help="Path to the template .json (changed in place)")
    parser_survey_answer_codes.add_argument("--set", metavar="CODE=NUMBER,...", help="e.g. ADS0=0,ADS1=1,ADS2=2,ADS3=3")
    parser_survey_answer_codes.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_survey_detect_columns = survey_subparsers.add_parser(
        "detect-columns",
        help="List the columns of a survey data file (.lsa/.xlsx/.csv/.tsv) with the likely ID column and the "
        "sessions and runs in it: what Studio's column pickers show.",
    )
    parser_survey_detect_columns.add_argument("--file", required=True, help="The data file")
    parser_survey_detect_columns.add_argument("--separator", default="auto", help="auto, comma, semicolon or tab")
    parser_survey_detect_columns.add_argument("--session-column", help="Read the sessions from this column")
    parser_survey_detect_columns.add_argument("--run-column", help="Read the runs from this column")
    parser_survey_detect_columns.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_survey_detect_contexts = survey_subparsers.add_parser(
        "detect-version-contexts",
        help="Which tasks, sessions, runs and template versions a survey table holds (a dry run; writes nothing): "
        "what Studio's survey page shows before converting.",
    )
    parser_survey_detect_contexts.add_argument("--input", required=True, help="The survey table (.xlsx/.csv/.tsv/.lsa)")
    parser_survey_detect_contexts.add_argument("--project", help="Project root: its templates and session rules apply")
    parser_survey_detect_contexts.add_argument("--library", help="A template library folder (default: the project's, else yours, else the global one)")
    parser_survey_detect_contexts.add_argument("--survey", help="Only these tasks (comma-separated)")
    parser_survey_detect_contexts.add_argument("--id-column", help="Participant ID column (default: detected)")
    parser_survey_detect_contexts.add_argument("--session-column", help="Session column")
    parser_survey_detect_contexts.add_argument("--run-column", help="Run column")
    parser_survey_detect_contexts.add_argument("--session", help="Session label for every row, or the one session to read")
    parser_survey_detect_contexts.add_argument("--sheet", default="0", help="Excel sheet name or index (default: 0)")
    parser_survey_detect_contexts.add_argument(
        "--separator", default="auto", choices=["auto", "comma", "semicolon", "tab", "pipe"], help="Delimiter of a CSV/TSV (default: auto)"
    )
    parser_survey_detect_contexts.add_argument(
        "--duplicate-handling", default="error", choices=["error", "keep_first", "keep_last", "sessions"], help="Repeated participant IDs (default: error)"
    )
    parser_survey_detect_contexts.add_argument("--template-versions", action="append", help="TASK=VERSION (repeatable)")
    parser_survey_detect_contexts.add_argument("--value-offsets", action="append", help="TASK=OFFSET (repeatable)")
    parser_survey_detect_contexts.add_argument("--allow-near-item-match", action="store_true", help="Allow near item matches")
    parser_survey_detect_contexts.add_argument("--near-match-tasks", help="Comma-separated tasks near matching may apply to")
    parser_survey_detect_contexts.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_survey_prepare_pavlovia = survey_subparsers.add_parser(
        "prepare-pavlovia",
        help="Turn the responses CSV downloaded from Pavlovia into a clean wide table (participant_id, session, one "
        "column per question) for 'survey convert --id-column participant_id --session-column session'.",
    )
    parser_survey_prepare_pavlovia.add_argument("--input", required=True, help="Path to the Pavlovia responses .csv")
    parser_survey_prepare_pavlovia.add_argument("--survey", required=True, help="Path to the Pavlovia survey .json")
    parser_survey_prepare_pavlovia.add_argument("--output", required=True, help="Wide table .csv to write")
    parser_survey_prepare_pavlovia.add_argument(
        "--id-columns", required=True, help="Questions that make the participant ID, joined in this order (e.g. studyID,subID)"
    )
    parser_survey_prepare_pavlovia.add_argument(
        "--id-pad", type=int, default=0, help="Zero-pad every ID part after the first to this many digits (e.g. 3)"
    )
    parser_survey_prepare_pavlovia.add_argument("--session-column", help="Question holding the session (its choice text becomes the label)")
    parser_survey_prepare_pavlovia.add_argument(
        "--rename", action="append", default=[], metavar="OLD=NEW",
        help="Read the answers of the old question name OLD as question NEW (repeatable)",
    )

    parser_survey_import_lsq = survey_subparsers.add_parser(
        "import-lsq",
        help="Import a LimeSurvey question (.lsq) or group (.lsg) export as a PRISM "
        "template. Matches the Studio Template Editor's 'Import .lsq/.lsg' action.",
    )
    parser_survey_import_lsq.add_argument(
        "--input", required=True, help="Path to the .lsq or .lsg file"
    )
    parser_survey_import_lsq.add_argument(
        "--output", required=True, help="Path for the output template .json file"
    )
    parser_survey_import_lsq.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_survey_limesurvey_batch = survey_subparsers.add_parser(
        "import-limesurvey-batch",
        help="Batch import LimeSurvey files with session mapping",
    )
    parser_survey_limesurvey_batch.add_argument(
        "--input-dir", required=True, help="Root directory containing .lsa/.lss files"
    )
    parser_survey_limesurvey_batch.add_argument(
        "--output-dir", required=True, help="Output root for generated PRISM dataset"
    )
    parser_survey_limesurvey_batch.add_argument(
        "--session-map",
        default="t1:ses-1,t2:ses-2,t3:ses-3",
        help="Comma-separated mapping, e.g. t1:ses-1,t2:ses-2,t3:ses-3",
    )
    parser_survey_limesurvey_batch.add_argument(
        "--task",
        help="Optional task name fallback (otherwise derived from file name)",
    )
    parser_survey_limesurvey_batch.add_argument(
        "--library",
        default="survey_library",
        help="Path to survey library (survey-*.json and optional participants.json)",
    )
    parser_survey_limesurvey_batch.add_argument(
        "--subject-id-col",
        dest="subject_id_col",
        help="Preferred column name to use for participant ID (e.g., ID, code, token)",
    )
    parser_survey_limesurvey_batch.add_argument(
        "--id-map",
        dest="id_map",
        help="Path to TSV/CSV file mapping LimeSurvey IDs to BIDS participant IDs (cols: limesurvey_id, participant_id)",
    )

    parser_survey_i18n_migrate = survey_subparsers.add_parser(
        "i18n-migrate",
        help="Create i18n-capable source templates from single-language survey-*.json templates (no translation)",
    )
    parser_survey_i18n_migrate.add_argument(
        "--src",
        default="library/survey",
        help="Source folder containing single-language survey-*.json (default: library/survey)",
    )
    parser_survey_i18n_migrate.add_argument(
        "--dst",
        default="library/survey_i18n",
        help="Destination folder for i18n source templates (default: library/survey_i18n)",
    )
    parser_survey_i18n_migrate.add_argument(
        "--languages",
        default="de,en",
        help="Comma-separated language codes to include (default: de,en)",
    )

    parser_survey_i18n_build = survey_subparsers.add_parser(
        "i18n-build",
        help="Compile i18n survey templates into PRISM schema-compatible survey-*.json for one language",
    )
    parser_survey_i18n_build.add_argument(
        "--src",
        default="library/survey_i18n",
        help="Source folder containing i18n survey-*.json (default: library/survey_i18n)",
    )
    parser_survey_i18n_build.add_argument(
        "--out",
        required=True,
        help="Output folder to write compiled survey-*.json",
    )
    parser_survey_i18n_build.add_argument(
        "--lang",
        required=True,
        help="Target language code to compile (e.g., de, en)",
    )
    parser_survey_i18n_build.add_argument(
        "--fallback",
        default="de",
        help="Fallback language if a translation is missing (default: de)",
    )

    parser_survey_i18n_autotranslate = survey_subparsers.add_parser(
        "i18n-autotranslate",
        help="Auto-translate survey localized text from one language into another using an external translation provider",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--src",
        default="library/survey",
        help="Source folder containing survey-*.json templates (default: library/survey)",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--out",
        help="Output folder for translated survey templates; required unless --in-place is used",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--in-place",
        action="store_true",
        help="Overwrite files in --src instead of writing to --out",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--provider",
        default="deepl",
        choices=["deepl", "libretranslate"],
        help="Translation provider to use (default: deepl)",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--api-key",
        help="Provider API key; can also be supplied via provider-specific environment variables",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--api-url",
        help="Provider API URL override; required for libretranslate if LIBRETRANSLATE_URL is not set",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--source-lang",
        default="en",
        help="Source language code to translate from (default: en)",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--target-lang",
        default="de",
        help="Target language code to translate into (default: de)",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--overwrite-existing",
        action="store_true",
        help="Replace existing target-language values instead of only filling missing translations",
    )
    parser_survey_i18n_autotranslate.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Maximum number of unique strings per provider request batch (default: 50)",
    )

    parser_library = subparsers.add_parser(
        "library", help="Manage PRISM library templates"
    )
    subparsers_library = parser_library.add_subparsers(
        dest="action", help="Library actions"
    )

    parser_lib_methods = subparsers_library.add_parser(
        "generate-methods-text",
        help="Generate a scientific methods section boilerplate from library templates",
    )
    parser_lib_methods.add_argument(
        "--survey-lib", default="library/survey", help="Path to survey library"
    )
    parser_lib_methods.add_argument(
        "--biometrics-lib",
        default="library/biometrics",
        help="Path to biometrics library",
    )
    parser_lib_methods.add_argument(
        "--output", default="methods_boilerplate.md", help="Output markdown file"
    )
    parser_lib_methods.add_argument(
        "--lang", default="en", choices=["en", "de"], help="Language for the text"
    )

    parser_lib_sync = subparsers_library.add_parser(
        "sync", help="Synchronize keys across library files"
    )
    parser_lib_sync.add_argument(
        "--modality", choices=["survey", "biometrics"], required=True
    )
    parser_lib_sync.add_argument("--path", help="Path to library directory")

    parser_lib_catalog = subparsers_library.add_parser(
        "catalog", help="Generate a CSV catalog of the survey library"
    )
    parser_lib_catalog.add_argument("--input", required=True, help="Path to library")
    parser_lib_catalog.add_argument("--output", required=True, help="Output CSV path")

    parser_lib_fill = subparsers_library.add_parser(
        "fill", help="Fill missing metadata keys based on schema"
    )
    parser_lib_fill.add_argument(
        "--modality", choices=["survey", "biometrics"], required=True
    )
    parser_lib_fill.add_argument(
        "--path", required=True, help="Path to file or directory"
    )
    parser_lib_fill.add_argument("--version", default="stable", help="Schema version")

    parser_lib_template_save = subparsers_library.add_parser(
        "template-save",
        help="Validate and save a single template into a project's library. "
        "Matches the Studio GUI's Template Editor Save action.",
    )
    parser_lib_template_save.add_argument(
        "--project", help="Project root folder (needed unless --to personal)"
    )
    parser_lib_template_save.add_argument(
        "--to",
        choices=["project", "personal"],
        default="project",
        help="Where to save: the project's library (default) or your personal library "
        "(set under Settings > Personal Template Library)",
    )
    parser_lib_template_save.add_argument(
        "--modality", choices=["survey", "biometrics"], required=True
    )
    parser_lib_template_save.add_argument(
        "--filename", required=True, help="Target filename (e.g. survey-mytask.json)"
    )
    parser_lib_template_save.add_argument(
        "--template", required=True, help="Path to the template JSON file to save"
    )
    parser_lib_template_save.add_argument(
        "--schema-version", default="stable", help="Schema version to validate against"
    )
    parser_lib_template_save.add_argument(
        "--is-global",
        action="store_true",
        help="Validate as a global/library template (relaxes project-copy-only "
        "required fields like TaskName)",
    )
    parser_lib_template_save.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing template with the same filename",
    )

    parser_lib_template_check = subparsers_library.add_parser(
        "template-check",
        help="Check that a project's survey templates are complete enough to convert with. "
        "Matches the check Studio runs before a conversion.",
    )
    parser_lib_template_check.add_argument("--project", required=True, help="Project root folder")
    parser_lib_template_check.add_argument(
        "--tasks", help="Comma-separated task names (default: every survey template of the project)"
    )
    parser_lib_template_check.add_argument(
        "--schema-version", default="stable", help="Schema version to validate against"
    )
    parser_lib_template_check.add_argument(
        "--input",
        help="An input table (.xlsx/.csv/.tsv/.lsa) to match against the official templates first (copies the matching ones into the project)",
    )
    parser_lib_template_check.add_argument("--id-column", help="Participant ID column of --input (default: detected)")
    parser_lib_template_check.add_argument("--session-column", help="Session column of --input")
    parser_lib_template_check.add_argument("--sheet", default="0", help="Excel sheet name or index of --input (default: 0)")
    parser_lib_template_check.add_argument(
        "--separator", default="auto", choices=["auto", "comma", "semicolon", "tab", "pipe"],
        help="Delimiter of a CSV/TSV --input (default: auto)",
    )
    parser_lib_template_check.add_argument(
        "--duplicate-handling", default="error", choices=["error", "keep_first", "keep_last", "sessions"],
        help="Repeated participant IDs in --input (default: error)",
    )
    parser_lib_template_check.add_argument("--json", action="store_true", help="Print the result as JSON")

    parser_lib_save_templates = subparsers_library.add_parser(
        "save-templates",
        help="Save several templates into a project's survey library (what Studio's 'Save templates to project' does)",
    )
    parser_lib_save_templates.add_argument("--project", required=True, help="Project root or project.json path")
    parser_lib_save_templates.add_argument(
        "--input", required=True, help='JSON file: a list of {"filename": ..., "content": {...}}, or {"templates": [...]}'
    )
    parser_lib_save_templates.add_argument("--json", action="store_true", help="Print the result as JSON")

    parser_lib_template_schema = subparsers_library.add_parser(
        "template-schema",
        help="Print the schema a template is checked against (the project's pinned version, else the latest).",
    )
    parser_lib_template_schema.add_argument("--modality", default="survey", choices=["survey", "biometrics"])
    parser_lib_template_schema.add_argument(
        "--project", help="Project root: use the schema version pinned in its project.json"
    )
    parser_lib_template_schema.add_argument("--schema-version", default="stable", help="Schema version")

    parser_lib_template_validate = subparsers_library.add_parser(
        "template-validate",
        help="Check one template the way Studio's Template Editor Validate does: schema errors, item rules, warnings.",
    )
    parser_lib_template_validate.add_argument("--template", required=True, help="Path to the template JSON file")
    parser_lib_template_validate.add_argument("--modality", default="survey", choices=["survey", "biometrics"])
    parser_lib_template_validate.add_argument(
        "--is-global", action="store_true", help="Validate as a library template (project-level fields not required)"
    )
    parser_lib_template_validate.add_argument("--schema-version", default="stable", help="Schema version")
    parser_lib_template_validate.add_argument(
        "--project", help="Project root: check against the schema versions pinned in its project.json"
    )
    parser_lib_template_validate.add_argument("--json", action="store_true", help="Print the result as JSON")

    parser_lib_template_add_language = subparsers_library.add_parser(
        "template-add-language",
        help="Add a language (empty texts) to a template's items, levels and instructions and declare it.",
    )
    parser_lib_template_add_language.add_argument("--template", required=True, help="Path to the template JSON file")
    parser_lib_template_add_language.add_argument("--language", required=True, help="Language code to add, e.g. fr")
    parser_lib_template_add_language.add_argument("--output", help="Write the result here (default: print it)")

    parser_lib_template_remove_language = subparsers_library.add_parser(
        "template-remove-language",
        help="Remove a language from a template's items, levels and instructions (the general header is kept).",
    )
    parser_lib_template_remove_language.add_argument("--template", required=True, help="Path to the template JSON file")
    parser_lib_template_remove_language.add_argument("--language", required=True, help="Language code to remove, e.g. en")
    parser_lib_template_remove_language.add_argument("--output", help="Write the result here (default: print it)")

    parser_lib_template_score = subparsers_library.add_parser(
        "template-score",
        help="How complete a template is: required and recommended fields filled. "
        "Matches the rings in Studio's Template Editor.",
    )
    parser_lib_template_score.add_argument("--template", required=True, help="Path to the template JSON file")
    parser_lib_template_score.add_argument(
        "--is-global",
        action="store_true",
        help="Score as a library template (the project-level fields are not required)",
    )
    parser_lib_template_score.add_argument("--schema-version", default="stable", help="Schema version")
    parser_lib_template_score.add_argument(
        "--project", help="Project root: check against the schema versions pinned in its project.json"
    )
    parser_lib_template_score.add_argument("--json", action="store_true", help="Print the result as JSON")

    parser_lib_template_delete = subparsers_library.add_parser(
        "template-delete",
        help="Delete a single project-library template. Matches the Studio GUI's "
        "Template Editor Delete action.",
    )
    parser_lib_template_delete.add_argument(
        "--project", required=True, help="Project root folder"
    )
    parser_lib_template_delete.add_argument(
        "--modality", choices=["survey", "biometrics"], required=True
    )
    parser_lib_template_delete.add_argument(
        "--filename", required=True, help="Filename to delete (e.g. survey-mytask.json)"
    )
    parser_lib_template_delete.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Delete without an interactive confirmation prompt",
    )

    parser_lib_share_template = subparsers_library.add_parser(
        "share-template",
        help="Print the prefilled mail for sharing a new template with the PRISM team. "
        "Matches the Studio Template Editor's share offer.",
    )
    parser_lib_share_template.add_argument("--input", required=True, help="Template JSON file to share")

    parser_lib_check_path = subparsers_library.add_parser(
        "check-path",
        help="Check a folder is a valid global template library root (has a survey/ "
        "subfolder). Matches the Studio settings page check.",
    )
    parser_lib_check_path.add_argument("--path", required=True, help="Folder to check")
    parser_lib_check_path.add_argument(
        "--recipes",
        action="store_true",
        help="Check a global recipes folder (needs a survey/ or biometrics/ subfolder)",
    )

    parser_file_management = subparsers.add_parser(
        "file-management",
        help="Studio File Management page actions (delete files, etc.)",
    )
    file_management_subparsers = parser_file_management.add_subparsers(
        dest="action", help="Action"
    )

    parser_file_management_delete = file_management_subparsers.add_parser(
        "delete-files",
        help="Preview or delete project files matching BIDS entity filters "
        "(DataLad-aware). Matches the Studio GUI's File Management -> Delete Files action.",
    )
    parser_file_management_delete.add_argument(
        "--project",
        required=True,
        help="Dataset/project root folder",
    )
    parser_file_management_delete.add_argument(
        "--modality",
        default=None,
        help="Only match files under this modality folder (e.g. func, beh)",
    )
    parser_file_management_delete.add_argument(
        "--entity-filter",
        action="append",
        metavar="KEY=VALUE",
        help="Only match files where BIDS entity KEY has VALUE (e.g. task=RS). "
        "Repeatable for multiple filters (all must match).",
    )
    parser_file_management_delete.add_argument(
        "--subjects",
        default=None,
        help="Comma-separated subject IDs to restrict deletion to (e.g. 001,002 or sub-001,sub-002)",
    )
    parser_file_management_delete.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete the matched files (default: preview only)",
    )
    parser_file_management_delete.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Apply without an interactive confirmation prompt",
    )
    parser_file_management_delete.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON instead of progress lines"
    )

    parser_file_management_remove_scans_tsv = file_management_subparsers.add_parser(
        "remove-scans-tsv",
        help="Delete every *_scans.tsv file across a project (superdataset + nested "
        "subdatasets), committing the removal. Matches the Studio GUI's File "
        "Management -> 'Delete all scans.tsv' action.",
    )
    parser_file_management_remove_scans_tsv.add_argument(
        "--project",
        required=True,
        help="Dataset/project root folder",
    )
    parser_file_management_remove_scans_tsv.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Apply without an interactive confirmation prompt (required with --json)",
    )
    parser_file_management_remove_scans_tsv.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON instead of progress lines"
    )

    parser_file_management_raw_peek = file_management_subparsers.add_parser(
        "raw-peek",
        help="First look at a wide data table (.csv/.tsv/.xlsx): columns, first rows, likely ID column, sheets. "
        "Matches the file preview of Studio's File Management -> Wide to long.",
    )
    parser_file_management_raw_peek.add_argument("--input", required=True, help="The data file")
    parser_file_management_raw_peek.add_argument("--sheet", default="", help="Excel sheet name or number")
    parser_file_management_raw_peek.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    parser_file_management_rename_physio = file_management_subparsers.add_parser(
        "rename-physio",
        help="Preview or apply a regex-based batch rename of physio files. "
        "Matches the Studio GUI's Converter -> Physio Renamer action.",
    )
    parser_file_management_rename_physio.add_argument(
        "--input",
        required=True,
        help="Folder to scan for files to rename (recursive, skips dotfiles)",
    )
    parser_file_management_rename_physio.add_argument(
        "--output",
        default=None,
        help="Folder to write renamed copies into. Required with --apply.",
    )
    parser_file_management_rename_physio.add_argument(
        "--pattern",
        required=True,
        help="Regex pattern matched against each filename (e.g. '^VP_')",
    )
    parser_file_management_rename_physio.add_argument(
        "--replacement",
        required=True,
        help="Replacement text. May include {subject}/{session} placeholders when "
        "--id-source is 'folder'.",
    )
    parser_file_management_rename_physio.add_argument(
        "--id-source",
        default="filename",
        choices=["filename", "folder"],
        help="'filename' renames using only regex substitution; 'folder' also resolves "
        "{subject}/{session} placeholders from each file's folder path (default: filename)",
    )
    parser_file_management_rename_physio.add_argument(
        "--folder-subject-level",
        type=int,
        default=2,
        help="With --id-source folder: folder depth (from the end) containing the subject "
        "label (default: 2)",
    )
    parser_file_management_rename_physio.add_argument(
        "--folder-session-level",
        type=int,
        default=1,
        help="With --id-source folder: folder depth (from the end) containing the session "
        "label (default: 1)",
    )
    parser_file_management_rename_physio.add_argument(
        "--folder-example-path",
        default=None,
        help="With --id-source folder: an example source path illustrating where the "
        "subject/session values appear (used with --folder-subject-value/"
        "--folder-session-value)",
    )
    parser_file_management_rename_physio.add_argument(
        "--folder-subject-value",
        default=None,
        help="With --folder-example-path: the substring in the example path that is the "
        "subject value",
    )
    parser_file_management_rename_physio.add_argument(
        "--folder-session-value",
        default=None,
        help="With --folder-example-path: the substring in the example path that is the "
        "session value",
    )
    parser_file_management_rename_physio.add_argument(
        "--modality",
        default="physio",
        help="Target folder when --organize is set: physio (files without task-) or "
        "beh, func, eeg (task-bound physio); default: physio",
    )
    parser_file_management_rename_physio.add_argument(
        "--organize",
        action="store_true",
        help="Write output under sub-XXX/ses-XXX/<modality>/ instead of flat, when the "
        "renamed filename parses as BIDS",
    )
    parser_file_management_rename_physio.add_argument(
        "--apply",
        action="store_true",
        help="Actually copy renamed files to --output (default: preview only)",
    )
    parser_file_management_rename_physio.add_argument(
        "--project",
        default=None,
        help="With --apply: copy the renamed files into this project instead of --output (as Studio's 'save to project': DataLad-aware copy)",
    )
    parser_file_management_rename_physio.add_argument(
        "--dest-root",
        choices=["root", "prism", "rawdata", "sourcedata"],
        default="root",
        help="With --project: where in the project the files go (default: the project root)",
    )
    parser_file_management_rename_physio.add_argument(
        "--flat-structure",
        action="store_true",
        help="With --project and --dest-root rawdata/sourcedata: one folder per modality, no sub-/ses- folders",
    )
    parser_file_management_rename_physio.add_argument(
        "--subject-rewrite-mode",
        choices=["keep", "last3"],
        default="keep",
        help="With --project: keep the subject labels or shorten them to their last three digits",
    )
    parser_file_management_rename_physio.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON instead of progress lines"
    )

    parser_json_editor = subparsers.add_parser(
        "json-editor",
        help="Studio JSON Editor page actions (save BIDS sidecar JSON files)",
    )
    json_editor_subparsers = parser_json_editor.add_subparsers(
        dest="action", help="Action"
    )

    parser_json_editor_save = json_editor_subparsers.add_parser(
        "save",
        help="Save a BIDS sidecar JSON file into a project, with post-save "
        "validation. Matches the Studio GUI's JSON Editor 'Save to Project' action.",
    )
    parser_json_editor_save.add_argument(
        "--project", required=True, help="Project/BIDS root folder"
    )
    parser_json_editor_save.add_argument(
        "--type",
        required=True,
        help="JSON type: 'dataset_description', 'participants', 'samples', or "
        "'task-<name>' (e.g. task-rest)",
    )
    parser_json_editor_save.add_argument(
        "--file", required=True, help="Path to the JSON file content to save"
    )
    parser_json_editor_save.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )

    parser_json_editor_validate = json_editor_subparsers.add_parser(
        "validate",
        help="Check a BIDS sidecar JSON file against the BIDS schema (the JSON Editor's Validate action)",
    )
    parser_json_editor_validate.add_argument(
        "--type", required=True, help="JSON type: 'dataset_description', 'participants', 'samples' or 'task-<name>'"
    )
    parser_json_editor_validate.add_argument("--file", required=True, help="Path to the JSON file to check")
    parser_json_editor_validate.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    return parser, {
        "root": parser,
        "survey": parser_survey,
        "participants": parser_participants,
        "settings": parser_settings,
        "export": parser_export,
        "session-map": parser_session_map,
        "rawdata": parser_rawdata,
        "session-order": parser_session_order,
        "preregistration": parser_preregistration,
        "project": parser_project,
        "rsync": parser_rsync,
        "methods": parser_methods,
        "sessions": parser_sessions,
        "save-gate": parser_save_gate,
        "merge-versions": parser_merge_versions,
        "environment": parser_environment,
        "biometrics": parser_biometrics,
        "biosample": parser_biosample,
        "physio": parser_physio,
        "library": parser_library,
        "dataset": parser_dataset,
        "recipes": parser_recipes,
        "file_management": parser_file_management,
        "json_editor": parser_json_editor,
        "modality": parser_modality,
        "doi": parser_doi,
        "orcid": parser_orcid,
        "terms": parser_terms,
        "spec": parser_spec,
        "modality-version": parser_modality_version,
    }
