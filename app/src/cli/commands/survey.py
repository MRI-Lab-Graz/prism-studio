"""Survey-related prism_tools command handlers (safe extraction batch)."""

from __future__ import annotations

import json
import tempfile
import sys
from pathlib import Path

from src.converters.excel_to_survey import process_excel
from src.converters.limesurvey import batch_convert_lsa
from src.converters.pavlovia import export_to_pavlovia
from src.library_autotranslate import (
    TranslationError,
    autotranslate_survey_library,
    build_translation_provider,
)
from src.library_i18n import compile_survey_template, migrate_survey_template_to_i18n
from src.library_validator import check_uniqueness
from src.limesurvey_exporter import generate_lss, generate_lss_from_customization
from src.survey_customizer import build_customizer_groups
from src.utils.io import ensure_dir as _ensure_dir
from src.utils.io import read_json as _read_json
from src.utils.io import write_json as _write_json

_APP_ROOT = Path(__file__).resolve().parents[3]


def _normalize_template_version_run(run_value: object) -> str | None:
    text = str(run_value or "").strip()
    if not text:
        return None
    label = text[4:] if text[:4].lower() == "run-" else text
    label = "".join(ch for ch in label if ch.isalnum())
    if not label:
        raise ValueError(
            "Invalid --template-version qualifier. run must contain only letters and numbers."
        )
    return f"run-{label}"


def _parse_template_version_args(values) -> list[dict[str, object]]:
    overrides: list[dict[str, object]] = []
    for raw_value in values or []:
        text = str(raw_value or "").strip()
        if not text:
            continue
        if "=" not in text:
            raise ValueError(
                "Invalid --template-version value. Use TASK=VERSION or TASK;session=SES;run=2=VERSION."
            )
        selector, version = text.rsplit("=", 1)
        selector = selector.strip()
        version = version.strip()
        if not selector or not version:
            raise ValueError(
                "Invalid --template-version value. Use TASK=VERSION or TASK;session=SES;run=2=VERSION."
            )
        selector_parts = [part.strip() for part in selector.split(";") if part.strip()]
        task = selector_parts[0].lower()
        session_name = None
        run_entity = None
        for part in selector_parts[1:]:
            part_lower = part.lower()
            if part_lower.startswith("session="):
                session_name = part.split("=", 1)[1].strip() or None
                continue
            if not part_lower.startswith("run="):
                raise ValueError(
                    "Invalid --template-version qualifier. Only ';session=<value>' and ';run=<n>' are supported."
                )
            run_value = part.split("=", 1)[1].strip()
            run_entity = _normalize_template_version_run(run_value)
        overrides.append(
            {
                "task": task,
                "session": session_name,
                "run": run_entity,
                "version": version,
            }
        )
    return overrides


def _parse_task_value_offset_args(values) -> dict[str, float]:
    offsets: dict[str, float] = {}
    for raw_value in values or []:
        text = str(raw_value or "").strip()
        if not text:
            continue
        if "=" not in text:
            raise ValueError(
                "Invalid --value-offset value. Use TASK=OFFSET (for example pss=-1)."
            )
        raw_task, raw_offset = text.split("=", 1)
        task = str(raw_task or "").strip().lower()
        offset_text = str(raw_offset or "").strip()
        if not task or not offset_text:
            raise ValueError(
                "Invalid --value-offset value. Use TASK=OFFSET (for example pss=-1)."
            )
        try:
            offsets[task] = float(offset_text)
        except ValueError as exc:
            raise ValueError(
                f"Invalid --value-offset numeric value for task '{task}': {offset_text}"
            ) from exc
    return offsets


def cmd_survey_import_excel(args):
    """Import survey library from Excel."""
    excel_path = Path(args.excel).resolve()
    print(f"Importing survey library from {excel_path}...")
    try:
        if getattr(args, "library_root", None):
            output_dir = Path(args.library_root).resolve() / "survey"
        else:
            output_dir = Path(args.output).resolve()
            if output_dir.name != "survey":
                output_dir = output_dir / "survey"

        output_dir_str = str(_ensure_dir(output_dir))
        process_excel(str(excel_path), output_dir_str)

        print("\nValidating imported files...")
        check_uniqueness(output_dir_str)
    except Exception as e:
        print(f"Error importing Excel: {e}")
        sys.exit(1)


def cmd_survey_convert(args):
    """Convert a wide survey table (currently .xlsx) into a PRISM/BIDS survey dataset."""
    try:
        from src.converters.survey import (
            convert_survey_file_to_prism_dataset,
            convert_survey_lsa_to_prism_dataset,
        )
        from src.survey_library_resolution import resolve_survey_library, survey_templates_dir
        from src.survey_template_sources import run_survey_with_template_sources, template_tiers
        from src.survey_workflow_service import (
            SUPPORTED_SURVEY_TABULAR_SUFFIXES,
            SurveyWorkflowStageOptions,
            SurveyWorkflowStageService,
        )
    except Exception as e:
        print(f"Error: Could not import survey conversion module: {e}")
        sys.exit(1)

    lang = str(getattr(args, "lang", None) or "").strip().lower() or None
    if lang == "auto":  # an .lsa names its own language
        from src.converters.survey_lsa import infer_lsa_metadata

        input_file = Path(args.input)
        lang = (infer_lsa_metadata(input_file).get("language") or "").lower() or None if input_file.suffix.lower() == ".lsa" else None

    try:
        input_path = Path(args.input).resolve()
        output_root = Path(args.output).resolve()
        template_version_overrides = _parse_template_version_args(
            getattr(args, "template_versions", None)
        )
        task_value_offsets = _parse_task_value_offset_args(
            getattr(args, "value_offsets", None)
        )

        project_path: Path | None = None
        if getattr(args, "project", None):
            p = Path(args.project).resolve()
            project_path = p.parent if p.is_file() else p
        elif (output_root / "project.json").is_file():
            # Writing into a PRISM project: the project's own rules (session map) apply.
            project_path = output_root

        if getattr(args, "library", None):
            lib_dir = Path(args.library)
            library_label = str(lib_dir.resolve())
        else:
            try:
                lib_dir = survey_templates_dir(resolve_survey_library(project_path, _APP_ROOT.parent))
            except FileNotFoundError as e:
                print(f"Error: {e}")
                print("       Or provide --library /path/to/library")
                sys.exit(1)
            tiers = template_tiers(project_path, _APP_ROOT.parent)  # the libraries that are merged, nearest first
            library_label = "; ".join(f"{t.label} {t.directory.resolve()}" for t in tiers) or str(lib_dir.resolve())

        # The options Studio's form fills, and the service Studio runs: the same code, not a copy.
        # Into a project: convert into a staging folder, then save it into the project, as Studio does
        # (DataLad-aware copy, sourcedata archive, template versions, recipe offsets). Elsewhere: write directly.
        save_into_project = project_path is not None and output_root == project_path and not args.dry_run
        staging = tempfile.TemporaryDirectory(prefix="prism_survey_convert_") if save_into_project else None
        convert_into = Path(staging.name) / "rawdata" if staging else output_root

        options = SurveyWorkflowStageOptions(
            suffix=input_path.suffix.lower(),
            input_path=input_path,
            library_dir=lib_dir,
            output_root=convert_into,
            survey=args.survey,
            id_column=args.id_column,
            session_column=args.session_column,
            run_column=getattr(args, "run_column", None),
            session=getattr(args, "session", None),
            sheet=args.sheet if args.sheet is not None else 0,
            separator=getattr(args, "separator", None),
            unknown=args.unknown,
            dry_run=bool(args.dry_run),
            force=getattr(args, "force", None),
            name=args.name,
            authors=tuple(args.authors or ()),
            language=lang,
            id_map_file=Path(args.id_map) if getattr(args, "id_map", None) else None,
            strict_levels=bool(getattr(args, "strict_levels", False)),
            duplicate_handling=getattr(args, "duplicate_handling", "error"),
            skip_existing=bool(getattr(args, "skip_existing", False)),
            project_path=str(project_path) if project_path else None,
            fallback_project_path=str(project_path) if project_path else None,
            template_version_overrides=template_version_overrides,
            allow_near_item_match=bool(getattr(args, "allow_near_item_match", False)),
            near_match_tasks=[t.strip() for t in args.near_match_tasks.split(",") if t.strip()]
            if getattr(args, "near_match_tasks", None)
            else None,
            task_value_offsets=task_value_offsets,
        )
        from functools import partial

        result = SurveyWorkflowStageService(tabular_suffixes=SUPPORTED_SURVEY_TABULAR_SUFFIXES).run_stage(
            workflow_runner=partial(run_survey_with_template_sources, app_root=_APP_ROOT.parent),
            tabular_converter=convert_survey_file_to_prism_dataset,
            lsa_converter=convert_survey_lsa_to_prism_dataset,
            options=options,
        )
        if save_into_project:
            from src.conversion_to_project import print_log, save_conversion_to_project

            save_conversion_to_project(
                project_root=project_path,
                staged_root=convert_into,
                convert_result=result,
                source_path=input_path,
                source_name=input_path.name,
                session_override=getattr(args, "session", None),
                template_version_overrides=template_version_overrides,
                archive_sourcedata=bool(getattr(args, "archive_sourcedata", False)),
                log_fn=print_log,
            )
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

    print("Survey convert mapping report")
    print("-----------------------------")
    print(f"Input:   {input_path}")
    print(f"Library: {library_label or str(lib_dir.resolve())}")
    print(f"Output:  {output_root}")
    if template_version_overrides:
        print(
            "Versions: "
            + ", ".join(
                (
                    "".join(
                        [
                            str(entry["task"]),
                            (
                                f";session={entry['session']}"
                                if entry.get("session")
                                else ""
                            ),
                            (
                                f";run={entry['run']}"
                                if entry.get("run") is not None
                                else ""
                            ),
                            f"={entry['version']}",
                        ]
                    )
                )
                for entry in sorted(
                    template_version_overrides,
                    key=lambda item: (
                        str(item.get("task") or ""),
                        str(item.get("session") or ""),
                        item.get("run") or 0,
                    ),
                )
            )
        )
    if task_value_offsets:
        print(
            "Value offsets: "
            + ", ".join(
                f"{task}={offset:g}" for task, offset in sorted(task_value_offsets.items())
            )
        )
    print(f"ID col:  {result.id_column}")
    if result.session_column:
        print(f"Session: {result.session_column}")
    elif getattr(args, "duplicate_handling", "error") == "sessions":
        print("Session: numbered by date (completed responses only)")
    elif getattr(args, "session", None):
        print(f"Session: {args.session}")
    else:
        print("Session: (default ses-1)")
    if result.run_column:
        print(f"Run col: {result.run_column}")

    for task in result.tasks_included:
        missing = result.missing_items_by_task.get(task, 0)
        print(f"\nSurvey: {task}")
        if missing:
            print(
                f"  - missing items:   {missing} (will be written as '{result.missing_value_token}')"
            )

    if result.missing_cells_by_subject:
        total_missing = sum(result.missing_cells_by_subject.values())
        missing_subjects = sorted(
            result.missing_cells_by_subject.items(), key=lambda kv: kv[1], reverse=True
        )
        worst = ", ".join([f"{sid} ({cnt})" for sid, cnt in missing_subjects[:5]])
        print(
            f"\nWARNING: Normalized {total_missing} missing cells to '{result.missing_value_token}' "
            f"across {len(result.missing_cells_by_subject)} subjects. Top: {worst}"
        )

    for warning in result.conversion_warnings:
        print(f"\nWARNING: {warning}")

    if result.unknown_columns and args.unknown != "ignore":
        msg = "WARNING" if args.unknown == "warn" else "ERROR"
        print(f"\n{msg}: Unmapped columns (not found in any survey template):")
        for c in result.unknown_columns:
            print(f"  - {c}")

    if args.dry_run:
        print("\n" + "=" * 80)
        print("DRY-RUN MODE: Conversion Preview")
        print("=" * 80)

        if result.dry_run_preview:
            preview = result.dry_run_preview

            print("\n📊 SUMMARY")
            print(
                f"   Total participants in file: {preview['summary']['total_participants']}"
            )
            print(
                f"   Unique participants: {preview['summary']['unique_participants']}"
            )
            print(f"   Tasks detected: {', '.join(preview['summary']['tasks'])}")
            if preview["summary"].get("session_column"):
                print(f"   Session column: {preview['summary']['session_column']}")
            if preview["summary"].get("run_column"):
                print(f"   Run column: {preview['summary']['run_column']}")
            print(f"   Total files to create: {preview['summary']['total_files']}")

            if preview["data_issues"]:
                print(f"\n⚠️  DATA ISSUES FOUND ({len(preview['data_issues'])})")
                print(
                    "   These issues should be fixed in your input data BEFORE conversion:\n"
                )

                for issue in preview["data_issues"][:10]:
                    severity = issue["severity"].upper()
                    print(f"   [{severity}] {issue['type']}")
                    print(f"   → {issue['message']}")

                    if issue["type"] == "duplicate_ids":
                        print(
                            f"   → Duplicates found: {list(issue['details'].keys())[:5]}"
                        )
                    elif issue["type"] == "unexpected_values":
                        print(
                            f"   → Column: {issue['column']} (task: {issue['task']}, item: {issue['item']})"
                        )
                        print(
                            f"   → Expected values: {', '.join(issue['expected'][:10])}"
                        )
                        print(
                            f"   → Unexpected values: {', '.join(str(v) for v in issue['unexpected'][:10])}"
                        )
                    elif issue["type"] == "out_of_range":
                        print(
                            f"   → Column: {issue['column']} (task: {issue['task']}, item: {issue['item']})"
                        )
                        print(f"   → Expected range: {issue['range']}")
                        print(
                            f"   → Values out of range: {issue['out_of_range_count']}"
                        )
                    print()

                if len(preview["data_issues"]) > 10:
                    print(f"   ... and {len(preview['data_issues']) - 10} more issues")
            else:
                print("\n✅ NO DATA ISSUES DETECTED")

            if "participants_tsv" in preview and preview.get("participants_tsv"):
                print("\n📝 PARTICIPANTS.TSV PREVIEW")
                print("   This file will be created with the following structure:\n")

                tsv_preview = preview["participants_tsv"]
                columns = tsv_preview["columns"]
                sample_rows = tsv_preview["sample_rows"]
                total_rows = tsv_preview["total_rows"]

                print(f"   Columns ({len(columns)} total):")
                for col in columns:
                    print(f"     • {col}")

                if tsv_preview["mappings"]:
                    print("\n   Column Mappings:")
                    for output_col, mapping_info in tsv_preview["mappings"].items():
                        source_col = mapping_info["source_column"]
                        has_mapping = mapping_info.get("has_value_mapping", False)
                        indicator = "🔄" if has_mapping else "✓"
                        print(f"     {indicator} {output_col} ← {source_col}")
                        if has_mapping and mapping_info.get("value_mapping"):
                            print("        (has value transformation mapping)")

                print(
                    f"\n   Sample Data (showing first {min(5, len(sample_rows))} of {total_rows} participants):"
                )
                print(f"   {'-' * 100}")

                header = " | ".join(f"{col:<20}" for col in columns)
                print(f"   {header}")
                print(f"   {'-' * 100}")

                for row_data in sample_rows[:5]:
                    row_str = " | ".join(
                        f"{str(row_data.get(col, 'n/a')):<20}" for col in columns
                    )
                    print(f"   {row_str}")

                if len(sample_rows) > 5:
                    print(
                        f"   ... and {len(sample_rows) - 5} more rows shown above (total {total_rows} participants)"
                    )

                print(f"   {'-' * 100}")

                if tsv_preview["notes"]:
                    print("\n   📌 Notes:")
                    for note in tsv_preview["notes"]:
                        print(f"     • {note}")

                unused_cols = tsv_preview.get("unused_columns", [])
                if unused_cols:
                    print(
                        f"\n   ⚠️  UNUSED COLUMNS ({len(unused_cols)} available for participants.tsv):"
                    )
                    print(
                        "      These columns are not being imported as survey data and could be included"
                    )
                    print(
                        "      in participants.tsv if you create/update participants_mapping.json:"
                    )

                    for item in unused_cols[:10]:
                        if isinstance(item, dict):
                            field_code = item.get("field_code", "")
                            description = item.get("description", "")
                            if description:
                                print(f"      • {field_code}")
                                print(f"        ↳ {description}")
                            else:
                                print(f"      • {field_code}")
                        else:
                            print(f"      • {item}")

                    if len(unused_cols) > 10:
                        print(f"      ... and {len(unused_cols) - 10} more columns")

                print()

            print("\n👥 PARTICIPANT SURVEY COMPLETENESS (first 10)")
            for p in preview["participants"][:10]:
                completeness = p["completeness_percent"]
                status = (
                    "✓" if completeness > 80 else ("⚠" if completeness > 50 else "✗")
                )
                print(f"   {status} {p['participant_id']} ({p['session_id']})")
                print(f"      Raw ID: {p['raw_id']}")
                print(
                    f"      Completeness: {completeness}% ({p['total_items'] - p['missing_values']}/{p['total_items']} items)"
                )

            if len(preview["participants"]) > 10:
                print(
                    f"   ... and {len(preview['participants']) - 10} more participants"
                )

            print("\n📋 COLUMN MAPPING (first 15)")
            for col, info in list(preview["column_mapping"].items())[:15]:
                run_info = f" (run {info['run']})" if info["run"] else ""
                status = "⚠" if info.get("has_unexpected_values") else "✓"
                print(f"   {status} {col}")
                print(
                    f"      → Task: {info['task']}{run_info}, Item: {info['base_item']}"
                )
                print(
                    f"      → Missing: {info['missing_percent']}% ({info['missing_count']} values)"
                )
                if info.get("has_unexpected_values"):
                    print("      ⚠  Has unexpected values!")

            if len(preview["column_mapping"]) > 15:
                print(f"   ... and {len(preview['column_mapping']) - 15} more columns")

            print("\n📁 FILES TO CREATE (showing structure)")
            file_types = {}
            for f in preview["files_to_create"]:
                file_types[f["type"]] = file_types.get(f["type"], 0) + 1

            print(f"   Metadata files: {file_types.get('metadata', 0)}")
            print(f"   Sidecar files: {file_types.get('sidecar', 0)}")
            print(f"   Data files: {file_types.get('data', 0)}")

            print("\n   Sample files:")
            shown_by_type = {"metadata": 0, "sidecar": 0, "data": 0}
            for f in preview["files_to_create"]:
                if shown_by_type[f["type"]] < 3:
                    print(f"   - {f['path']}")
                    print(f"     {f['description']}")
                    shown_by_type[f["type"]] += 1

        print("\n" + "=" * 80)
        print("No data files were created. Run without --dry-run to execute the conversion.")
        print("=" * 80)
        return

    print("\n✅ Survey conversion complete.")


def cmd_survey_validate(args):
    """Validate survey library for item-key uniqueness and schema compliance.

    This does not check answer values, allowed-value ranges, or data types —
    those checks run only during Studio GUI survey conversion (DatasetValidator).
    """
    library_path = str(Path(args.library).resolve())
    print(f"Validating survey library at {library_path}...")
    if check_uniqueness(library_path):
        sys.exit(0)
    else:
        sys.exit(1)


def _write_planned_templates(planned, out_dir):
    """Write [(target path, template)] atomically-ish: refuse duplicates and existing files first."""
    targets = [target for target, _template in planned]
    duplicates = sorted({str(t) for t in targets if targets.count(t) > 1})
    if duplicates:
        raise ValueError("several questionnaires would write the same file: " + ", ".join(duplicates))
    existing = [str(t) for t in targets if t.exists()]
    if existing:
        raise ValueError(f"{', '.join(existing)} already exists; choose another --output directory")
    out_dir.mkdir(parents=True, exist_ok=True)
    for target, template in planned:
        target.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[PRISM] Wrote {target}")


def cmd_survey_import_limesurvey(args):
    """Import LimeSurvey questionnaires as PRISM templates. Matches the Template
    Editor's 'Import Template Source' for .lss/.lsa."""
    from src.converters.limesurvey import (
        limesurvey_questionnaire,
        list_limesurvey_questionnaires,
        read_lss_xml,
    )
    from src.converters.template_import import (
        check_library_item_map,
        finish_import,
        store_library_item_map,
    )

    input_path = Path(args.input).resolve()
    project_path = getattr(args, "project", None)
    use_library = bool(getattr(args, "use_library", False))
    try:
        if args.output and not args.select:
            raise ValueError("--output needs --select KEY|all (use --list to see the keys)")
        if use_library and not args.select:
            raise ValueError("--use-library needs --select KEY|all")
        xml = read_lss_xml(input_path.read_bytes(), input_path.name)
        found = list_limesurvey_questionnaires(
            xml, args.split, source_name=input_path.name, project_path=project_path, match_library=True
        )
        if args.list and args.select:
            print("[PRISM] --list given: not writing")
        if args.list or not args.select:
            return
        if not args.output:
            raise ValueError("--output DIR is required with --select")
        keys = [q["key"] for q in found] if args.select == ["all"] else args.select
        name = getattr(args, "name", None)
        if name and len(keys) != 1:
            raise ValueError("--name renames one template: give exactly one --select KEY")
        out_dir = Path(args.output).resolve()
        # Resolve every key first so a failure leaves nothing half written.
        planned = []  # (target, template)
        payloads = []
        for key in keys:
            template, notes = limesurvey_questionnaire(xml, key, args.split)
            payload = finish_import(
                template, template["Study"]["OriginalName"], project_path, use_library, notes, rename=name,
                store_map=False,
            )
            check_library_item_map(payload, project_path)  # an invalid merged map fails before any write
            payloads.append(payload)
            planned.append((out_dir / payload["suggested_filename"], payload["template"]))
        _write_planned_templates(planned, out_dir)
        for payload in payloads:  # only now: a failure above leaves no item map behind
            store_library_item_map(payload, project_path)
    except (OSError, ValueError) as e:
        print(f"Error importing LimeSurvey: {e}")
        sys.exit(1)


def cmd_survey_item_map(args):
    """Map a survey file's column names onto a project template's item IDs (code/item_maps)."""
    from src import item_map

    try:
        columns = item_map.read_survey_columns(args.input)
        if not args.task:
            for task in item_map.tasks_needing_map(args.project, columns):
                print(f"[PRISM] {task}")
            return
        choices = {}
        for pair in args.set or []:
            item, sep, column = pair.partition("=")
            if not sep or not item:
                raise ValueError(f"--set expects ITEM=COLUMN, got {pair!r}")
            choices[item] = column
        if not args.accept and not choices:
            item_map.suggest_for_project(args.project, args.task, columns)
            return
        path = item_map.apply_choices(args.project, args.task, columns, choices, args.accept)
        print(f"[PRISM] Saved {path}" if path else f"[PRISM] No item map needed for {args.task}")
    except (OSError, ValueError) as e:  # ItemMapError is a ValueError
        print(f"Error: {e}")
        sys.exit(1)


def cmd_survey_import_codebook(args):
    """Import the instrument groups of an Excel/CSV/TSV codebook as PRISM templates. Matches the
    Template Editor's 'Import Template Source' for .xlsx/.csv/.tsv."""
    from src.converters.excel_template_import import group_notes, parse_excel_groups, summarize_groups
    from src.converters.template_import import finish_import, match_questionnaire_to_library

    input_path = Path(args.input).resolve()
    project_path = getattr(args, "project", None)
    try:
        if args.output and not args.select:
            raise ValueError("--output needs --select KEY|all (use --list to see the keys)")
        problems = []
        groups = parse_excel_groups(input_path.read_bytes(), input_path.name, problems)
        if not groups:
            raise ValueError("No variables found in the file")
        print(f"[PRISM] Codebook import: {input_path.name} -> {len(groups)} group(s):")
        for group in summarize_groups(groups):
            print(f"[PRISM]   {group['prefix']:<8} {group['item_count']} item(s)")
        if args.list or not args.select:
            for key, template in sorted(groups.items()):
                match_questionnaire_to_library(template, key, project_path)
            return
        if not args.output:
            raise ValueError("--output DIR is required with --select")
        keys = list(groups) if args.select == ["all"] else args.select
        unknown = [key for key in keys if key not in groups]
        if unknown:
            raise ValueError(f"No group {', '.join(unknown)}. Valid keys: {', '.join(groups)}")
        out_dir = Path(args.output).resolve()
        planned = []
        for key in keys:
            payload = finish_import(groups[key], key, project_path, notes=group_notes(groups[key], problems))
            planned.append((out_dir / payload["suggested_filename"], payload["template"]))
        _write_planned_templates(planned, out_dir)
    except (OSError, ValueError) as e:
        print(f"Error importing codebook: {e}")
        sys.exit(1)


def cmd_survey_import_pavlovia(args):
    """Import the pages of a Pavlovia (SurveyJS) survey .json as PRISM templates. Matches
    the Template Editor's 'Import Template Source' for a Pavlovia survey."""
    from src.converters.pavlovia_import import (
        list_pavlovia_questionnaires,
        pavlovia_questionnaire,
    )
    from src.converters.template_import import finish_import

    input_path = Path(args.input).resolve()
    try:
        if args.output and not args.select:
            raise ValueError("--output needs --select KEY|all (use --list to see the keys)")
        survey = json.loads(input_path.read_text(encoding="utf-8"))
        found = list_pavlovia_questionnaires(
            survey, args.split, source_name=input_path.name, project_path=getattr(args, "project", None),
            match_library=True, language=getattr(args, "language", None),
        )
        if args.list or not args.select:
            return
        if not args.output:
            raise ValueError("--output DIR is required with --select")
        if not getattr(args, "language", None):
            raise ValueError("--language is required with --select (the file has none), e.g. --language de")
        keys = [q["key"] for q in found] if args.select == ["all"] else args.select
        planned = []
        for key in keys:
            template, notes = pavlovia_questionnaire(survey, key, args.split, getattr(args, "language", None))
            if getattr(args, "software_version", None):
                template["Technical"]["SoftwareVersion"] = args.software_version
            payload = finish_import(template, template["Study"]["OriginalName"], getattr(args, "project", None), notes=notes)
            planned.append((Path(args.output).resolve() / payload["suggested_filename"], payload["template"]))
        _write_planned_templates(planned, Path(args.output).resolve())
    except (OSError, ValueError) as e:  # json.JSONDecodeError is a ValueError
        print(f"Error importing Pavlovia survey: {e}")
        sys.exit(1)


def cmd_survey_prepare_pavlovia(args):
    """Pavlovia responses .csv -> clean wide table for 'survey convert' (see src/converters/pavlovia_responses.py)."""
    from src.converters.file_reader import read_csv_unshifted
    from src.converters.pavlovia_responses import prepare_pavlovia_responses

    try:
        survey = json.loads(Path(args.survey).read_text(encoding="utf-8-sig"))
        table = read_csv_unshifted(args.input, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        wide, notes = prepare_pavlovia_responses(
            table, survey, id_columns=[c.strip() for c in args.id_columns.split(",")], id_pad=args.id_pad,
            session_column=args.session_column, rename=args.rename,
        )
        for note in notes:
            print(f"[PRISM] {note}")
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        wide.to_csv(args.output, index=False)
    except (OSError, ValueError) as e:  # json.JSONDecodeError and pandas parse errors are ValueErrors
        print(f"Error preparing Pavlovia responses: {e}")
        sys.exit(1)
    print(f"[PRISM] Wrote {len(wide)} row(s) to {args.output}. Next: survey convert --input {args.output} "
          "--id-column participant_id --session-column session")


def cmd_survey_import_lsq(args):
    """Import a LimeSurvey question (.lsq) or group (.lsg) export as a PRISM
    template, matching the Studio Template Editor's 'Import .lsq/.lsg'."""
    from src.converters.limesurvey import _print_notes, parse_lsg_xml, parse_lsq_xml
    from src.prism_template_validation import strip_template_editor_internal_keys

    as_json = bool(getattr(args, "json", False))
    input_path = Path(args.input).resolve()
    parse = {".lsq": parse_lsq_xml, ".lsg": parse_lsg_xml}.get(input_path.suffix.lower())

    def fail(message: str) -> None:
        if as_json:
            print(json.dumps({"success": False, "error": message}, indent=2))
        else:
            print(f"Error: {message}")
        sys.exit(1)

    if parse is None:
        fail("Unsupported file type. Use .lsq or .lsg")
    notes: list[str] = []
    try:
        xml_content = input_path.read_bytes()
        template = parse(xml_content, notes) if xml_content else None
    except Exception as e:
        fail(f"Import failed: {e}")
    if template is None:
        fail(f"Failed to parse {input_path.name}")

    template = strip_template_editor_internal_keys(template)
    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(template, indent=2, ensure_ascii=False), encoding="utf-8")

    if as_json:
        print(json.dumps({"success": True, "path": str(output_path), "notes": notes}, indent=2))
    else:
        _print_notes(notes)
        print(f"✅ Wrote template {output_path}")


def cmd_survey_answer_codes(args):
    """List the answer codes of a template that are not numbers, with a suggested number
    each, or (--set) give them numbers: Levels get the numbers, LimeSurvey.answerCodes the
    stored codes. Matches the Studio Template Editor's 'Answer codes' action."""
    from src.survey_answer_codes import apply_answer_numbers, suggest_answer_numbers

    path = Path(args.template).resolve()
    template = json.loads(path.read_text(encoding="utf-8"))
    as_json = bool(getattr(args, "json", False))
    if not args.set:
        suggestions = suggest_answer_numbers(template)
        if as_json:
            print(json.dumps({"suggestions": suggestions}, indent=2, ensure_ascii=False))
        else:
            for s in suggestions:
                pairs = ",".join(f"{code}={number or '?'}" for code, number in s["codes"].items())
                stored = f" [stored codes: {','.join(f'{n}={c}' for n, c in s['stored'].items())}]" if "stored" in s else ""
                print(f"{len(s['items'])} item(s) ({', '.join(s['items'][:3])}...): --set \"{pairs}\"{stored}")
        return
    try:
        mapping = dict(pair.split("=", 1) for pair in args.set.split(","))
        changed = apply_answer_numbers(template, mapping)
    except ValueError as e:
        print(json.dumps({"success": False, "error": str(e)}) if as_json else f"Error: {e}")
        sys.exit(1)
    path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"success": True, "changed": changed}) if as_json else f"✅ {len(changed)} item(s) recoded in {path}")


def parse_session_map(map_str):
    mapping = {}
    for item in map_str.split(","):
        token = item.strip()
        if not token:
            continue
        sep = ":" if ":" in token else ("=" if "=" in token else None)
        if not sep:
            if "_" in token:
                raw, mapped = token.split("_", 1)
            else:
                continue
        else:
            raw, mapped = token.split(sep, 1)
        mapping[raw.strip().lower()] = mapped.strip()
    return mapping


def cmd_survey_import_limesurvey_batch(args):
    """Batch convert LimeSurvey archives with session mapping (t1/t2/t3 -> ses-1/2/3)."""
    session_map = parse_session_map(args.session_map)
    if not session_map:
        print("No valid session mapping provided. Example: t1:ses-1,t2:ses-2,t3:ses-3")
        sys.exit(1)
    input_dir = str(Path(args.input_dir).resolve())
    output_dir = str(Path(args.output_dir).resolve())
    try:
        from src.session_map import project_timepoints

        gated = project_timepoints(output_dir) is not None  # any project, declared or not
    except ValueError as exc:  # SessionMapError, e.g. an unreadable project.json
        print(f"Error: {exc}")
        sys.exit(2)
    if gated:
        print(
            "Error: this project's session names follow its timepoint rule (one timepoint: "
            "ses-1; several: code/mapping/sessions.json). The legacy --session-map (t1:ses-1) would "
            "bypass it. Use `prism_tools.py survey convert` (one file per run; "
            "--session or a session column) instead."
        )
        sys.exit(2)
    library_path = str(Path(args.library).resolve()) if args.library else None
    id_map_file = (
        str(Path(args.id_map).resolve()) if getattr(args, "id_map", None) else None
    )
    try:
        batch_convert_lsa(
            input_dir,
            output_dir,
            session_map,
            library_path=library_path,
            task_fallback=args.task,
            id_column=args.subject_id_col,
            id_map_file=id_map_file,
        )

        print("\nValidating imported files...")
        check_uniqueness(args.output_dir)
    except Exception as e:
        print(f"Error importing LimeSurvey: {e}")
        sys.exit(1)


def cmd_survey_i18n_migrate(args):
    """Create i18n-capable source files from single-language survey templates."""
    src_dir = Path(args.src).resolve()
    dst_dir = _ensure_dir(Path(args.dst).resolve())
    languages = [p.strip() for p in str(args.languages).replace(";", ",").split(",")]
    languages = [p for p in languages if p]
    if not languages:
        languages = ["de", "en"]

    if not src_dir.exists() or not src_dir.is_dir():
        print(f"Error: --src is not a directory: {src_dir}")
        sys.exit(1)

    files = sorted(src_dir.glob("survey-*.json"))
    if not files:
        print(f"Error: No survey-*.json files found in: {src_dir}")
        sys.exit(1)

    written = 0
    for p in files:
        try:
            data = _read_json(p)
        except Exception as e:
            print(f"Warning: Skipping unreadable JSON {p.name}: {e}")
            continue

        migrated = migrate_survey_template_to_i18n(data, languages=languages)
        out_path = dst_dir / p.name
        _write_json(out_path, migrated)
        written += 1

    print(f"✅ Migrated {written} template(s) into i18n source format")
    print(f"   Output: {dst_dir}")


def cmd_survey_i18n_build(args):
    """Compile i18n-capable survey templates into PRISM schema-compatible templates."""
    src_dir = Path(args.src).resolve()
    out_dir = _ensure_dir(Path(args.out).resolve())
    lang = str(args.lang).strip()
    fallback = str(args.fallback).strip() if getattr(args, "fallback", None) else ""
    fallback_langs = [fallback] if fallback else []

    if not src_dir.exists() or not src_dir.is_dir():
        print(f"Error: --src is not a directory: {src_dir}")
        sys.exit(1)

    files = sorted(src_dir.glob("survey-*.json"))
    if not files:
        print(f"Error: No survey-*.json files found in: {src_dir}")
        sys.exit(1)

    written = 0
    for p in files:
        try:
            data = _read_json(p)
        except Exception as e:
            print(f"Warning: Skipping unreadable JSON {p.name}: {e}")
            continue

        compiled = compile_survey_template(
            data, lang=lang, fallback_langs=fallback_langs
        )
        out_path = out_dir / p.name
        _write_json(out_path, compiled)
        written += 1

    print(f"✅ Built {written} template(s) for lang='{lang}'")
    print(f"   Output: {out_dir}")


def cmd_survey_i18n_autotranslate(args):
    """Auto-translate localized survey strings from one language into another."""
    src_dir = Path(args.src).resolve()
    if not src_dir.exists() or not src_dir.is_dir():
        print(f"Error: --src is not a directory: {src_dir}")
        sys.exit(1)

    if getattr(args, "in_place", False):
        dst_dir = src_dir
    else:
        if not getattr(args, "out", None):
            print("Error: --out is required unless --in-place is used")
            sys.exit(1)
        dst_dir = _ensure_dir(Path(args.out).resolve())

    try:
        provider = build_translation_provider(
            str(args.provider),
            api_key=getattr(args, "api_key", None),
            api_url=getattr(args, "api_url", None),
        )
        stats = autotranslate_survey_library(
            src_dir,
            dst_dir,
            provider,
            source_lang=str(getattr(args, "source_lang", "en") or "en").strip(),
            target_lang=str(getattr(args, "target_lang", "de") or "de").strip(),
            overwrite_existing=bool(getattr(args, "overwrite_existing", False)),
            batch_size=int(getattr(args, "batch_size", 50) or 50),
        )
    except TranslationError as exc:
        print(f"Translation error: {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    print("✅ Auto-translation complete")
    print(f"   Source: {src_dir}")
    print(f"   Output: {dst_dir}")
    print(f"   Files processed: {stats.files_processed}")
    print(f"   Files changed:   {stats.files_changed}")
    print(f"   Entries added:   {stats.localized_entries_added}")
    print(f"   Unique texts:    {stats.unique_source_texts}")


def _parse_include(raw) -> list[str] | None:
    """`--include A,B` -> ["A", "B"]; None when not given."""
    if not raw:
        return None
    return [code.strip() for code in str(raw).split(",") if code.strip()]


def cmd_survey_export_lss(args) -> None:
    """Export PRISM survey template JSON files to a LimeSurvey .lss file —
    the CLI equivalent of the Studio GUI's Survey Generator "Quick Export"
    action (src.limesurvey_exporter.generate_lss). See
    docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md, P2."""
    files: list = [str(Path(f).resolve()) for f in args.files]
    missing = [f for f in files if not Path(f).exists()]
    if missing:
        print(f"Error: file(s) not found: {', '.join(missing)}")
        sys.exit(1)

    language = str(getattr(args, "language", "en") or "en")
    languages_raw = getattr(args, "languages", None)
    languages = (
        [lang.strip() for lang in languages_raw.split(",") if lang.strip()]
        if languages_raw
        else [language]
    )
    base_language = str(getattr(args, "base_language", None) or language)
    matrix_mode = bool(getattr(args, "matrix", True))
    matrix_global = bool(getattr(args, "matrix_global", True))
    output_path = Path(args.output).resolve()

    include = _parse_include(getattr(args, "include", None))
    if include is not None:
        if len(files) != 1:
            print("Error: --include applies to one template; pass exactly one file")
            sys.exit(1)
        files = [{"path": files[0], "include": include, "matrix": matrix_mode, "matrix_global": matrix_global}]

    warnings: list[str] = []
    try:
        generate_lss(
            files,
            str(output_path),
            language=language,
            languages=languages,
            base_language=base_language,
            matrix_mode=matrix_mode,
            matrix_global=matrix_global,
            warnings=warnings,
        )
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    for line in warnings:
        print(f"Warning: {line}")
    print(f"✅ LimeSurvey export written: {output_path}")


def cmd_survey_export_pavlovia(args) -> None:
    """Export a PRISM survey template JSON to a Pavlovia/PsychoPy experiment
    (.psyexp + conditions CSV). Delegates to
    src.converters.pavlovia.export_to_pavlovia — see that function's
    docstring for output layout."""
    json_path = Path(args.json_path).resolve()
    if not json_path.exists():
        print(f"Error: {json_path} not found")
        sys.exit(1)

    output_dir = Path(args.output).resolve() if getattr(args, "output", None) else None
    language = getattr(args, "language", None)

    try:
        psyexp_path = export_to_pavlovia(
            json_path,
            output_dir,
            getattr(args, "experiment_name", None),
            language=language,
            include=_parse_include(getattr(args, "include", None)),
        )
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    print(f"✅ Pavlovia export written: {psyexp_path}")


def cmd_survey_export_lss_customized(args) -> None:
    """Export a Survey Customizer-style customization JSON to a LimeSurvey
    .lss file — the CLI equivalent of the Studio GUI's Survey Customizer
    "Export" action (src.limesurvey_exporter.generate_lss_from_customization).
    The input JSON is the same `groups` structure the GUI's Survey
    Customizer produces (visible via its own "Preview/Copy JSON" action)."""
    customization_path = Path(args.customization_json).resolve()
    if not customization_path.exists():
        print(f"Error: --customization-json not found: {customization_path}")
        sys.exit(1)

    try:
        payload = json.loads(customization_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error: could not read --customization-json: {exc}")
        sys.exit(1)

    groups = payload.get("groups") if isinstance(payload, dict) else payload
    if not isinstance(groups, list):
        print(
            "Error: --customization-json must contain a 'groups' list "
            "(or be a JSON array of groups directly)"
        )
        sys.exit(1)

    ls_settings = payload.get("ls_settings") if isinstance(payload, dict) else None
    survey_title = (
        payload.get("survey_title") if isinstance(payload, dict) else None
    ) or getattr(args, "survey_title", None)

    language = str(getattr(args, "language", "en") or "en")
    languages_raw = getattr(args, "languages", None)
    languages = (
        [lang.strip() for lang in languages_raw.split(",") if lang.strip()]
        if languages_raw
        else [language]
    )
    base_language = str(getattr(args, "base_language", None) or language)
    output_path = Path(args.output).resolve()

    warnings: list[str] = []
    try:
        generate_lss_from_customization(
            groups,
            str(output_path),
            language=language,
            languages=languages,
            base_language=base_language,
            matrix_mode=not getattr(args, "no_matrix", False),
            matrix_global=not getattr(args, "no_matrix_global", False),
            survey_title=survey_title,
            ls_settings=ls_settings,
            warnings=warnings,
        )
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    for line in warnings:
        print(f"Warning: {line}")
    print(f"✅ LimeSurvey export written: {output_path}")


def cmd_survey_customizer_groups(args) -> None:
    """Build Survey Customizer groups from PRISM templates and write them as
    the customization JSON `survey export-lss-customized` consumes -- the CLI
    equivalent of loading templates into the Studio Survey Customizer."""
    files = []
    for template in args.template:
        template_path = Path(template).resolve()
        if not template_path.is_file():
            print(f"Error: --template not found: {template_path}")
            sys.exit(1)
        files.append({"path": str(template_path), "runNumber": args.runs})

    groups = build_customizer_groups(files, args.language)
    total = sum(len(group["questions"]) for group in groups)
    if not total:
        print("Error: No valid questions found in the given templates")
        sys.exit(1)

    output_path = Path(args.output).resolve()
    _write_json(output_path, {"groups": groups})
    print(f"✅ {len(groups)} group(s), {total} question(s) written: {output_path}")


def cmd_survey_export_questionnaire_docx(args) -> None:
    """Render a PRISM survey template as a paper-pencil Word (.docx)
    questionnaire — the CLI equivalent of the "Export Word" action shared
    by the Studio GUI's Template Editor and Survey Customizer pages
    (src.questionnaire_renderer.render_questionnaire_docx)."""
    template_path = Path(args.template).resolve()
    if not template_path.exists():
        print(f"Error: --template not found: {template_path}")
        sys.exit(1)

    try:
        template = json.loads(template_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error: could not read --template: {exc}")
        sys.exit(1)

    options: dict = {}
    options_json = getattr(args, "options_json", None)
    if options_json:
        options_path = Path(options_json)
        try:
            raw = (
                options_path.read_text(encoding="utf-8")
                if options_path.exists()
                else options_json
            )
            options = json.loads(raw)
        except json.JSONDecodeError as exc:
            print(f"Error: --options-json is not valid JSON: {exc}")
            sys.exit(1)
        if not isinstance(options, dict):
            print("Error: --options-json must decode to a JSON object")
            sys.exit(1)

    language = str(getattr(args, "language", "en") or "en")
    variant_id = getattr(args, "variant_id", None) or None
    if getattr(args, "format", "docx") == "html":
        # what Studio's Preview Questionnaire shows (src.questionnaire_renderer.render_questionnaire_html)
        from src.questionnaire_renderer import render_questionnaire_html

        output_path = Path(args.output).resolve()
        output_path.write_text(
            render_questionnaire_html(template, language, variant_id, options), encoding="utf-8"
        )
        print(f"✅ Questionnaire HTML written: {output_path}")
        return

    try:
        from src.questionnaire_renderer import render_questionnaire_docx
    except ImportError:
        print(
            "Error: python-docx is not installed. Install it with: pip install python-docx"
        )
        sys.exit(1)

    try:
        buf = render_questionnaire_docx(
            template,
            language=str(getattr(args, "language", "en") or "en"),
            variant_id=getattr(args, "variant_id", None) or None,
            options=options,
        )
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    output_path = Path(args.output).resolve()
    output_path.write_bytes(buf.getvalue())
    print(f"✅ Questionnaire Word document written: {output_path}")


def cmd_survey_detect_columns(args) -> None:
    """What is in a survey data file: columns, the likely ID column, sessions and runs - the lists Studio's
    column pickers show (the same function runs both)."""
    from src.survey_columns import detect_columns

    path = Path(args.file).expanduser().resolve()
    if not path.is_file():
        print(f"Error: --file not found: {path}")
        sys.exit(1)
    try:
        result = detect_columns(
            path,
            separator=args.separator,
            session_column_override=args.session_column or "",
            run_column_override=args.run_column or "",
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    print(f"Columns ({len(result['columns'])}): {', '.join(map(str, result['columns']))}")
    print(f"Suggested ID column: {result['suggested_id_column']}")
    for kind in ("session", "run"):
        if result.get(f"{kind}_column"):
            print(f"{kind.capitalize()} column: {result[f'{kind}_column']} -> {', '.join(result[f'detected_{kind}s'])}")


def cmd_survey_detect_version_contexts(args) -> None:
    """Which tasks, sessions, runs and template versions a survey table holds (a dry run): what Studio's survey page
    shows before converting. The same backend function runs both."""
    from contextlib import redirect_stdout

    from src.survey_input_checks import detect_version_contexts

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.is_file():
        print(f"Error: --input not found: {input_path}")
        sys.exit(1)
    project_path = None
    if getattr(args, "project", None):
        project = Path(args.project).resolve()
        project_path = str(project.parent if project.is_file() else project)
    try:
        with redirect_stdout(sys.stderr):  # the converter narrates what it reads; stdout is the answer
            context = detect_version_contexts(
                input_path=input_path,
                library_dir=Path(args.library) if getattr(args, "library", None) else None,
                project_path=project_path,
                app_root=_APP_ROOT.parent,
                survey=args.survey,
                id_column=args.id_column,
                session_column=args.session_column,
                run_column=args.run_column,
                session_override=args.session,
                sheet=args.sheet,
                duplicate_handling=args.duplicate_handling,
                separator_option=args.separator,
                template_version_overrides=_parse_template_version_args(args.template_versions) or None,
                allow_near_item_match=bool(args.allow_near_item_match),
                near_match_tasks={t.strip() for t in args.near_match_tasks.split(",") if t.strip()}
                if args.near_match_tasks
                else None,
                task_value_offsets=_parse_task_value_offset_args(args.value_offsets) or None,
            )
    except Exception as exc:  # id column not detected, ids not mapped, sessions not mapped, unreadable file...
        print(f"Error: {exc}")
        sys.exit(1)
    if args.json:
        print(json.dumps({"ok": True, **context}, indent=2, ensure_ascii=False, default=str))
        return
    print(f"Tasks: {', '.join(context['tasks_included']) or 'none'}")
    if context["detected_sessions"]:
        print(f"Sessions: {', '.join(map(str, context['detected_sessions']))}")
    for task, runs in context["task_runs"].items():
        print(f"{task}: {runs} run(s)")
    for task, info in context["multivariant_tasks"].items():
        print(f"{task}: versions {', '.join(info['versions'])} (using {info['selected_version']})")

