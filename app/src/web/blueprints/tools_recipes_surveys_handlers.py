import os
import sys
from pathlib import Path
from typing import Any

from flask import current_app, jsonify, request, send_file

from src.cross_platform import normalize_path
from src.recipes_existing_outputs import existing_outputs_message, normalize_output_format
from src.web.backend_monitoring import emit_backend_action

from .tools_helpers import _global_recipes_root


def _parse_id_length(raw_value: object, *, default: int = 8) -> tuple[int, str | None]:
    if raw_value is None:
        return default, None

    candidate: object
    if isinstance(raw_value, str):
        candidate = raw_value.strip()
        if not candidate:
            return default, None
    else:
        candidate = raw_value

    if isinstance(candidate, bool):
        return 0, "Invalid id_length. Use a positive integer."

    try:
        parsed = int(str(candidate).strip())
    except (TypeError, ValueError):
        return 0, "Invalid id_length. Use a positive integer."

    if parsed < 1:
        return 0, "Invalid id_length. Use a positive integer."

    return parsed, None


def handle_api_recipes_surveys(data: dict):
    """Run survey-recipes generation inside an existing PRISM dataset."""
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload. Expected an object."}), 400

    # Ensure we can import from the main src directory
    repo_root = (
        Path(__file__).resolve().parent.parent.parent.parent.parent
    )  # app/src/web/blueprints/tools_recipes_surveys_handlers.py -> app/src/web/blueprints/ -> app/src/web/ -> app/src/ -> app/ -> repo/
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    run_recipes_job: Any = None
    try:
        from src.cli.commands.recipes import run_recipes_job as _run_recipes_job

        run_recipes_job = _run_recipes_job
    except ImportError:
        pass

    if run_recipes_job is None:
        return jsonify({"error": "Data processing module not available"}), 500

    dataset_path = (data.get("dataset_path") or "").strip()
    recipe_dir = (data.get("recipe_dir") or "").strip()
    modality = (data.get("modality") or "survey").strip().lower() or "survey"
    out_format = normalize_output_format((data.get("format") or "sav").strip().lower() or "sav")
    survey_filter = (data.get("survey") or "").strip() or None
    sessions = (data.get("sessions") or "").strip() or None
    where = [str(t).strip() for t in (data.get("where") or []) if str(t).strip()] or None
    lang = (data.get("lang") or "en").strip().lower() or "en"
    layout = (data.get("layout") or "long").strip().lower() or "long"
    include_raw = bool(data.get("include_raw", False))
    boilerplate = bool(data.get("boilerplate", False))
    merge_all = bool(data.get("merge_all", False))
    include_recipe_prefix = bool(data.get("include_recipe_prefix", True))
    missing_policy = str(data.get("missing_policy") or "system-missing").strip().lower()  # the job validates it
    missing_numeric_value = data.get("missing_numeric_value")  # the job parses it
    anonymize = bool(data.get("anonymize", False))
    mask_questions = bool(data.get("mask_questions", False))
    id_length, id_length_error = _parse_id_length(data.get("id_length", 8))
    if id_length_error:
        return jsonify({"error": id_length_error}), 400
    random_ids = bool(data.get("random_ids", False))
    force_overwrite = bool(data.get("force_overwrite", False))

    if (
        not dataset_path
        or not os.path.exists(dataset_path)
        or not os.path.isdir(dataset_path)
    ):
        return jsonify({"error": "Invalid dataset path"}), 400

    if not force_overwrite:
        msg, existing_files = existing_outputs_message(
            Path(dataset_path), modality=modality, layout=layout, lang=lang, anonymized=anonymize,
            out_format=out_format, merge_all=merge_all,
        )
        if existing_files:
            return (
                jsonify(
                    {
                        "confirm_overwrite": True,
                        "message": msg,
                        "existing_files": [f.name for f in existing_files[:10]],
                        "total_existing": len(existing_files),
                    }
                ),
                200,
            )

    from src.web.validation import run_validation

    issues, _stats = run_validation(
        dataset_path, verbose=False, schema_version=None, run_bids=False
    )
    error_issues = [
        i for i in (issues or []) if (len(i) >= 1 and str(i[0]).upper() == "ERROR")
    ]

    validation_warning = None
    if error_issues:
        first = (
            error_issues[0][1]
            if len(error_issues[0]) > 1
            else "Dataset has validation errors"
        )
        validation_warning = (
            f"Dataset has {len(error_issues)} validation error(s). First: {first}"
        )

    try:
        # Derive repo_root the same way the CLI does: parent of app/ dir.
        # current_app.root_path points to app/, but official/recipe/ lives at
        # the workspace root (parent of app/).
        _app_root = Path(current_app.root_path).resolve()
        _default_repo_root = _app_root.parent if _app_root.name == "app" else _app_root

        global_recipes = _global_recipes_root()

        effective_recipe_dir = recipe_dir
        repo_root_str: str
        if global_recipes and not recipe_dir:
            # Use the ancestor that contains official/ so _load_and_validate_recipes
            # can fall through: project → repo_root/official/recipe/
            repo_root_str = str(global_recipes.parent.parent)
        else:
            repo_root_str = str(_default_repo_root)

        cmd_parts = [
            "python",
            "prism_tools.py",
            "recipes",
            modality,
            f'--prism "{normalize_path(dataset_path)}"',
        ]
        if repo_root_str != current_app.root_path:
            cmd_parts.append(f'--repo "{normalize_path(repo_root_str)}"')
        if effective_recipe_dir:
            cmd_parts.append(f'--recipes "{normalize_path(effective_recipe_dir)}"')
        if survey_filter:
            cmd_parts.append(f'--survey "{survey_filter}"')
        if sessions:
            cmd_parts.append(f'--sessions "{sessions}"')
        for term in where or []:
            cmd_parts.append(f'--where "{term}"')
        if out_format != "flat":
            cmd_parts.append(f"--format {out_format}")
        if layout != "long":
            cmd_parts.append(f"--layout {layout}")
        if include_raw:
            cmd_parts.append("--include-raw")
        if merge_all:
            cmd_parts.append("--merge-all")
        if not include_recipe_prefix:
            cmd_parts.append("--no-recipe-prefix")
        if boilerplate:
            cmd_parts.append("--boilerplate")
        if missing_policy != "system-missing":
            cmd_parts.append(f"--missing-policy {missing_policy}")
        if missing_numeric_value not in (None, ""):
            cmd_parts.append(f"--missing-numeric-value {missing_numeric_value}")
        if lang != "en":
            cmd_parts.append(f"--lang {lang}")
        if anonymize:
            cmd_parts.append("--anonymized")
        if mask_questions:
            cmd_parts.append("--mask-questions")
        if anonymize and id_length != 8:
            cmd_parts.append(f"--id-length {id_length}")
        if anonymize and random_ids:
            cmd_parts.append("--random-ids")

        cli_cmd = " ".join(cmd_parts)
        emit_backend_action(
            f"run prism tools recipes command | cmd={cli_cmd}",
            app_root=str(current_app.root_path),
        )

        try:
            result = run_recipes_job(
                prism_root=Path(dataset_path),
                repo_root=Path(repo_root_str),
                recipe_dir=effective_recipe_dir,
                recipe_filter=survey_filter,
                sessions_filter=sessions,
                where=where,
                out_format=out_format,
                modality=modality,
                lang=lang,
                layout=layout,
                include_raw=include_raw,
                boilerplate=boilerplate,
                merge_all=merge_all,
                include_recipe_prefix=include_recipe_prefix,
                anonymized=anonymize,
                missing_policy=missing_policy,
                missing_numeric_value=missing_numeric_value,
                mask_questions=mask_questions,
                id_length=id_length,
                random_ids=random_ids,
            )
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"\n{'=' * 70}\n❌ PROCESSING ERROR\n{'=' * 70}")
        print(error_trace)
        print(f"{'=' * 70}\n")
        return jsonify({"error": f"{str(e)}\n\nSee terminal for full traceback."}), 500

    msg = f"Data processing complete: wrote {result.written_files} file(s)"
    if result.flat_out_path:
        msg = f"Data processing complete: wrote {result.flat_out_path}"
    if result.fallback_note:
        msg += f" (note: {result.fallback_note})"

    written_surveys = list(result.written_recipe_ids or ())
    missing_surveys = list(result.missing_input_tasks or ())
    raw_only_surveys = list(result.raw_only_tasks or ())
    missing_recipe_warning = None
    if missing_surveys:
        noun = "survey" if len(missing_surveys) == 1 else "surveys"
        if raw_only_surveys:
            missing_recipe_warning = (
                f"No recipe found for {len(missing_surveys)} {noun}: "
                + ", ".join(missing_surveys)
                + ". Exported raw data only for these inputs."
            )
        else:
            missing_recipe_warning = (
                f"No recipe found for {len(missing_surveys)} {noun}: "
                + ", ".join(missing_surveys)
                + ". Skipped these input files."
            )

    # Determine recipe source: "project" if loaded from inside dataset_path, else "official"
    _recipes_dir = result.recipes_dir
    try:
        _recipes_from_project = _recipes_dir is not None and Path(
            dataset_path
        ).resolve() in [_recipes_dir, *_recipes_dir.parents]
    except Exception:
        _recipes_from_project = False
    recipe_source = "project" if _recipes_from_project else "official"

    mapping_file = str(result.mapping_file) if result.mapping_file else None
    anonymized_count = result.anonymized_count
    if mask_questions:
        msg += "\n🔒 Masked copyrighted question text"
    if anonymize and mapping_file:
        if anonymized_count > 0:
            msg += f"\n🔒 Anonymized {anonymized_count} file(s) with {'random' if random_ids else 'deterministic'} IDs (length: {id_length})"
        else:
            msg += "\n⚠️  No output files with participant_id were anonymized"
        msg += f"\n⚠️  SECURITY: Keep mapping file secure: {os.path.basename(mapping_file)}"

    return jsonify(
        {
            "ok": True,
            "message": msg,
            "validation_warning": validation_warning,
            "missing_recipe_warning": missing_recipe_warning,
            "written_files": result.written_files,
            "processed_files": result.processed_files,
            "out_format": result.out_format,
            "out_root": str(result.out_root),
            "flat_out_path": (
                str(result.flat_out_path) if result.flat_out_path else None
            ),
            "written_surveys": written_surveys,
            "missing_surveys": missing_surveys,
            "raw_only_surveys": raw_only_surveys,
            "anonymized": anonymize,
            "anonymized_files": anonymized_count,
            "mapping_file": os.path.basename(mapping_file) if mapping_file else None,
            "nan_report": result.nan_report,
            "data_warnings": list(result.data_warnings),
            "recipe_source": recipe_source,
            "recipes_seeded": result.recipes_seeded,
            "details": {
                "processed_files": result.processed_files,
                "written_files": result.written_files,
                "out_root": str(result.out_root),
                "written_surveys": written_surveys,
                "missing_surveys": missing_surveys,
                "raw_only_surveys": raw_only_surveys,
                "boilerplate_html_path": (
                    str(result.boilerplate_html_path)
                    if result.boilerplate_html_path
                    else None
                ),
            },
        }
    )


def handle_download_recipes_output_file():
    """Serve a single file out of a project's derivatives/ folder for download.

    Reading through a git-annex symlink works fine (only *writing* to one hits
    the read-only annex object, which is what broke recipe re-runs before the
    `.gitattributes` text policy covered these output formats) -- this lets
    users pull out one derivative file (e.g. a `.sav`) without cloning or
    exporting the whole DataLad-tracked project.
    """
    dataset_path_param = str(request.args.get("dataset_path") or "").strip()
    if not dataset_path_param or not os.path.isdir(dataset_path_param):
        return jsonify({"error": "Invalid dataset path"}), 400
    project_path = Path(dataset_path_param).resolve()

    requested = str(request.args.get("path") or "").strip()
    if not requested:
        return jsonify({"error": "path is required"}), 400

    try:
        file_path = Path(requested).resolve()
    except OSError:
        return jsonify({"error": "Invalid path"}), 400

    derivatives_dir = (project_path / "derivatives").resolve()
    if file_path != derivatives_dir and not file_path.is_relative_to(derivatives_dir):
        return (
            jsonify({"error": "Requested file is outside the project's derivatives folder"}),
            400,
        )

    if not file_path.is_file():
        return jsonify({"error": f"File not found: {requested}"}), 404

    return send_file(str(file_path), as_attachment=True, download_name=file_path.name)
