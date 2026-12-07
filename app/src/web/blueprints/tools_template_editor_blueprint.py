import io
import json
import os
from pathlib import Path

from flask import (
    Blueprint,
    current_app,
    jsonify,
    render_template,
    request,
    send_file,
)

from src.config import load_config
from src.constants import SUPPORTED_MODALITIES
from src.prism_template_validation import (
    relax_schema_for_library_template as _relax_schema_for_library_template,
    with_default_task_name,
)
from src.survey_template_normalization import (
    autofill_single_version_variant_ids as _autofill_single_version_variant_ids,
    normalize_survey_template_for_validation,
)
from src.utils.io import dump_json_text
from .tools_helpers import (
    _global_survey_library_root,
    _load_prism_schema,
    _new_template_from_schema,
    _project_template_folder,
    _resolve_requested_or_current_project_root,
    _resolve_library_root,
    _strip_template_editor_internal_keys,
    _template_dir,
    _validate_against_schema,
)

tools_template_editor_bp = Blueprint("tools_template_editor", __name__)


def _normalize_template_for_validation(*, modality: str, template: dict) -> dict:
    template = _strip_template_editor_internal_keys(template)
    if modality == "survey":
        template = normalize_survey_template_for_validation(template)
    return template


@tools_template_editor_bp.route("/template-editor")
def template_editor():
    """Edit or create PRISM JSON templates (survey/biometrics) based on schemas."""
    from src.modality_versions import editor_versions

    offered = editor_versions(
        "survey",
        _resolve_requested_or_current_project_root(None),
        os.path.join(current_app.root_path, "schemas"),
    )
    return render_template(
        "template_editor.html",
        schema_versions=offered["versions"],
        default_schema_version=offered["selected"],
    )


@tools_template_editor_bp.route("/api/template-editor/schema-versions", methods=["GET"])
def api_template_editor_schema_versions():
    """The versions the editor offers for a modality and the one it starts on (`modality-version list --project`)."""
    from src.modality_versions import editor_versions

    modality = (request.args.get("modality") or "").strip().lower()
    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400
    project_root = _resolve_requested_or_current_project_root(request.args.get("project_path"))
    return jsonify(editor_versions(modality, project_root, os.path.join(current_app.root_path, "schemas"))), 200


@tools_template_editor_bp.route("/api/template-editor/list-merged", methods=["GET"])
def api_template_editor_list_merged():
    """List templates from both global and project libraries with source indicators."""
    modality = (request.args.get("modality") or "").strip().lower()
    schema_version = (request.args.get("schema_version") or "stable").strip()
    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400

    requested_project_path = request.args.get("project_path")
    project_root = _resolve_requested_or_current_project_root(requested_project_path)
    project_path = str(project_root) if project_root else None

    templates = {}
    sources_info = {
        "global_library_path": None,
        "personal_library_path": None,
        "project_library_path": None,
        "project_library_exists": False,
    }

    schema = None
    library_schema = None  # relaxed schema for global/library templates
    try:
        schema = _load_prism_schema(modality=modality, schema_version=schema_version, project_root=project_root)
        library_schema = _relax_schema_for_library_template(schema)
    except Exception:
        schema = None
        library_schema = None

    def _build_validation_status(
        template_path: Path, *, is_global: bool = False
    ) -> dict:
        active_schema = library_schema if is_global else schema
        if active_schema is None:
            return {
                "template_valid": None,
                "validation_error_count": 0,
                "validation_error": None,
            }

        try:
            with open(template_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as exc:
            return {
                "template_valid": False,
                "validation_error_count": 1,
                "validation_error": f"Invalid JSON: {exc}",
            }

        try:
            from src.prism_template_validation import with_default_task_name

            payload = _normalize_template_for_validation(
                modality=modality, template=with_default_task_name(payload, template_path.name, modality)
            )
            errors = _validate_against_schema(instance=payload, schema=active_schema)
        except Exception as exc:
            return {
                "template_valid": False,
                "validation_error_count": 1,
                "validation_error": f"Validation failed: {exc}",
            }

        return {
            "template_valid": len(errors) == 0,
            "validation_error_count": len(errors),
            "validation_error": (errors[0].get("message") if errors else None),
        }

    global_lib_candidate = _global_survey_library_root()
    global_lib_path = str(global_lib_candidate) if global_lib_candidate else None

    if global_lib_path and Path(global_lib_path).exists():
        sources_info["global_library_path"] = global_lib_path
        global_folder = Path(global_lib_path) / modality
        if global_folder.exists() and global_folder.is_dir():
            for p in sorted(global_folder.glob("*.json")):
                if p.name.startswith("."):
                    continue
                templates[p.name] = {
                    "filename": p.name,
                    "source": "global",
                    "path": str(p),
                    "readonly": True,
                    **_build_validation_status(p, is_global=True),
                }

    from src.personal_library import personal_library_path

    personal_lib = personal_library_path(Path(current_app.root_path))
    if personal_lib is not None and personal_lib.is_dir():
        sources_info["personal_library_path"] = str(personal_lib)
        personal_folder = personal_lib / modality
        if personal_folder.is_dir():
            for p in sorted(personal_folder.glob("*.json")):
                if p.name.startswith("."):
                    continue
                templates[p.name] = {
                    "filename": p.name,
                    "source": "personal",
                    "path": str(p),
                    "readonly": False,
                    **_build_validation_status(p, is_global=True),
                }

    if project_root:
        project_config = load_config(project_path)
        if project_config.template_library_path:
            external_lib = Path(project_config.template_library_path)
            if external_lib.exists():
                external_folder = external_lib / modality
                if external_folder.exists() and external_folder.is_dir():
                    for p in sorted(external_folder.glob("*.json")):
                        if p.name.startswith("."):
                            continue
                        templates[p.name] = {
                            "filename": p.name,
                            "source": "project-external",
                            "path": str(p),
                            "readonly": True,
                            **_build_validation_status(p, is_global=True),
                        }

        project_library_root = project_root / "code" / "library"
        sources_info["project_library_path"] = str(project_library_root)
        sources_info["project_library_exists"] = project_library_root.exists()
        project_lib = project_library_root / modality
        if project_lib.exists() and project_lib.is_dir():
            for p in sorted(project_lib.glob("*.json")):
                if p.name.startswith("."):
                    continue
                templates[p.name] = {
                    "filename": p.name,
                    "source": "project",
                    "path": str(p),
                    "readonly": False,
                    **_build_validation_status(p),
                }

    template_list = sorted(templates.values(), key=lambda x: x["filename"].lower())

    return (
        jsonify(
            {
                "templates": template_list,
                "sources": sources_info,
                "has_global": sources_info["global_library_path"] is not None,
                "has_personal": sources_info["personal_library_path"] is not None,
                "has_project": project_path is not None,
            }
        ),
        200,
    )


@tools_template_editor_bp.route("/api/template-editor/new", methods=["GET"])
def api_template_editor_new():
    modality = (request.args.get("modality") or "").strip().lower()
    schema_version = (request.args.get("schema_version") or "stable").strip()
    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400

    try:
        template = _new_template_from_schema(
            modality=modality,
            schema_version=schema_version,
            project_root=_resolve_requested_or_current_project_root(request.args.get("project_path")),
        )

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    suggested = f"{modality}-new.json"
    return jsonify({"template": template, "suggested_filename": suggested}), 200


@tools_template_editor_bp.route("/api/template-editor/language-codes", methods=["GET"])
def api_template_editor_language_codes():
    from src.language_codes import ISO_639_1

    return jsonify({"codes": sorted(ISO_639_1)})


@tools_template_editor_bp.route("/api/template-editor/load", methods=["GET"])
def api_template_editor_load():
    modality = (request.args.get("modality") or "").strip().lower()
    filename = (request.args.get("filename") or "").strip()
    library_path = (request.args.get("library_path") or "").strip() or None
    absolute_path = (request.args.get("absolute_path") or "").strip() or None
    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400
    if not filename or "/" in filename or "\\" in filename:
        return jsonify({"error": "Invalid filename"}), 400

    # Fast path: the list-merged API already resolved the exact file path; use it directly.
    if absolute_path:
        path = Path(absolute_path).resolve()
        if path.name != filename:
            return jsonify({"error": "Filename mismatch"}), 400
        if not path.exists() or not path.is_file():
            return jsonify({"error": "Template not found"}), 404
    else:
        try:
            library_root = _resolve_library_root(library_path)
        except Exception as e:
            return jsonify({"error": str(e)}), 400

        folder = _template_dir(modality=modality, library_root=library_root)
        path = (folder / filename).resolve()
        if not str(path).startswith(str(folder.resolve())):
            return jsonify({"error": "Invalid filename"}), 400
        if not path.exists() or not path.is_file():
            return jsonify({"error": "Template not found"}), 404

    try:
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
    except Exception as e:
        return jsonify({"error": f"Could not read JSON: {e}"}), 400

    if isinstance(loaded, dict) and modality in ("survey", "biometrics"):
        loaded = with_default_task_name(loaded, filename, modality)

    return (
        jsonify({"template": loaded, "filename": filename, "library_path": str(path)}),
        200,
    )


@tools_template_editor_bp.route("/api/template-editor/validate", methods=["POST"])
def api_template_editor_validate():
    from src.template_validate import validate_template_document

    payload = request.get_json(silent=True) or {}
    try:
        result = validate_template_document(
            payload.get("template"),
            modality=(payload.get("modality") or "").strip().lower(),
            app_root=current_app.root_path,
            schema_version=(payload.get("schema_version") or "stable").strip(),
            is_global=bool(payload.get("is_global", False)),
            project_root=_resolve_requested_or_current_project_root(payload.get("project_path")),
        )
        return jsonify(result), 200
    except ValueError as e:  # not a supported modality, not a JSON object
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _change_language_response(change):
    payload = request.get_json(silent=True)
    payload = payload if isinstance(payload, dict) else {}
    try:
        return jsonify({"template": change(payload.get("template"), payload.get("language"))}), 200
    except ValueError as e:  # not a JSON object, not a language code
        return jsonify({"error": str(e)}), 400


@tools_template_editor_bp.route("/api/template-editor/remove-language", methods=["POST"])
def api_template_editor_remove_language():
    from src.template_languages import remove_language

    return _change_language_response(remove_language)


@tools_template_editor_bp.route("/api/template-editor/add-language", methods=["POST"])
def api_template_editor_add_language():
    from src.template_languages import add_language

    return _change_language_response(add_language)


@tools_template_editor_bp.route("/api/template-editor/completeness", methods=["POST"])
def api_template_editor_completeness():
    """How complete the template in the editor is (the numbers `library template-score` prints)."""
    from src.template_completeness import template_completeness

    payload = request.get_json(silent=True) or {}
    template = payload.get("template")
    if not isinstance(template, dict):
        return jsonify({"error": "Template must be a JSON object"}), 400
    return jsonify(
        template_completeness(
            template,
            source=payload.get("filename") or "",
            app_root=Path(current_app.root_path),
            schema_version=(payload.get("schema_version") or "stable").strip(),
            project=not bool(payload.get("is_global", False)),
            project_root=_resolve_requested_or_current_project_root(payload.get("project_path")),
        )
    )


@tools_template_editor_bp.route("/api/template-editor/schema", methods=["GET"])
def api_template_editor_schema():
    modality = (request.args.get("modality") or "").strip().lower()
    schema_version = (request.args.get("schema_version") or "stable").strip()
    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400

    try:
        schema = _load_prism_schema(
            modality=modality,
            schema_version=schema_version,
            project_root=_resolve_requested_or_current_project_root(request.args.get("project_path")),
        )
        return jsonify({"ok": True, "schema": schema}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@tools_template_editor_bp.route("/api/template-editor/download", methods=["POST"])
def api_template_editor_download():
    payload = request.get_json(silent=True) or {}
    modality = (payload.get("modality") or "").strip().lower()
    filename = (payload.get("filename") or "").strip()
    template = payload.get("template")

    if not filename or "/" in filename or "\\" in filename:
        return jsonify({"error": "Invalid filename"}), 400
    if not filename.lower().endswith(".json"):
        filename += ".json"
    if not isinstance(template, dict):
        return jsonify({"error": "Template must be a JSON object"}), 400

    template = _strip_template_editor_internal_keys(template)
    if modality in SUPPORTED_MODALITIES:
        template = _normalize_template_for_validation(
            modality=modality, template=template
        )

    data = dump_json_text(template).encode("utf-8")
    return send_file(
        io.BytesIO(data),
        mimetype="application/json",
        as_attachment=True,
        download_name=filename,
    )


@tools_template_editor_bp.route("/api/template-editor/share-mail", methods=["POST"])
def api_template_editor_share_mail():
    """Prefilled mail for sharing a new template. Same backend as `library share-template`."""
    from src.template_share import share_mail

    payload = request.get_json(silent=True) or {}
    filename = (payload.get("filename") or "").strip()
    template = payload.get("template")
    if not filename or not isinstance(template, dict):
        return jsonify({"error": "filename and a template object are required"}), 400
    print(f"[PRISM] CLI equivalent: python prism_tools.py library share-template --input {filename}")
    return jsonify(share_mail(_strip_template_editor_internal_keys(template), filename)), 200


@tools_template_editor_bp.route(
    "/api/template-editor/export-questionnaire", methods=["POST"]
)
def api_template_editor_export_questionnaire():
    """Export a PRISM survey template as a Word (.docx) paper-pencil questionnaire."""
    payload = request.get_json(silent=True) or {}
    template = payload.get("template")
    language = (payload.get("language") or "en").strip()
    variant = (payload.get("variant") or "").strip() or None
    export_options = payload.get("options") or {}

    if not isinstance(template, dict):
        return jsonify({"error": "Template must be a JSON object"}), 400

    try:
        from src.questionnaire_renderer import render_questionnaire_docx
    except ImportError:
        return (
            jsonify(
                {
                    "error": (
                        "python-docx is not installed. "
                        "Install it with: pip install python-docx"
                    )
                }
            ),
            501,
        )

    try:
        buf = render_questionnaire_docx(
            template,
            language=language,
            variant_id=variant,
            options=export_options,
        )
        short_name = (template.get("Study") or {}).get("ShortName", "questionnaire")
        filename = f"{short_name}_questionnaire_{language}.docx"
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=filename,
        )
    except ImportError as e:
        return jsonify({"error": str(e)}), 501
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@tools_template_editor_bp.route(
    "/api/template-editor/preview-questionnaire", methods=["POST"]
)
def api_template_editor_preview_questionnaire():
    """The questionnaire as HTML for the Preview Questionnaire window: the same blocks the Word export draws."""
    payload = request.get_json(silent=True) or {}
    template = payload.get("template")
    if not isinstance(template, dict):
        return jsonify({"error": "Template must be a JSON object"}), 400
    language = (payload.get("language") or "en").strip()
    variant = (payload.get("variant") or "").strip() or None
    print(
        "[PRISM] CLI equivalent: python prism_tools.py survey export-questionnaire-docx --format html --template T --output preview.html"
    )
    from src.questionnaire_renderer import render_questionnaire_html

    return jsonify({"html": render_questionnaire_html(template, language, variant, payload.get("options") or {})})


@tools_template_editor_bp.route("/api/template-editor/save", methods=["POST"])
def api_template_editor_save():
    from src.template_save import TemplateExists, TemplateInvalid, save_template

    payload = request.get_json(silent=True) or {}
    modality = (payload.get("modality") or "").strip().lower()
    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400
    to_personal = payload.get("target") == "personal"
    try:
        saved = save_template(
            modality,
            payload.get("filename") or "",
            payload.get("template"),
            target="personal" if to_personal else "project",
            project_root=_resolve_requested_or_current_project_root(payload.get("project_path")),
            app_root=Path(current_app.root_path),
            schema_version=(payload.get("schema_version") or "stable").strip(),
            relaxed=bool(payload.get("is_global", False)),
            allow_overwrite=bool(payload.get("allow_overwrite", False)),
        )
    except TemplateInvalid as exc:
        return jsonify({"error": "Template validation failed", "errors": exc.errors}), 400
    except TemplateExists as exc:
        where = "personal" if to_personal else "project"
        return jsonify({"error": f'Template "{exc.path.name}" already exists in the {where} library', "code": "file_exists"}), 409
    except (ValueError, RuntimeError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify({"ok": True, "message": f"Saved to {saved.path}", "missing": saved.missing, "removed": saved.removed}), 200


@tools_template_editor_bp.route("/api/template-editor/delete", methods=["DELETE"])
def api_template_editor_delete():
    """Delete a project-library template. Refuses to delete global/official templates."""
    payload = request.get_json(silent=True) or {}
    modality = (payload.get("modality") or "").strip().lower()
    filename = (payload.get("filename") or "").strip()

    if modality not in SUPPORTED_MODALITIES:
        return jsonify({"error": "Invalid modality"}), 400
    if not filename or "/" in filename or "\\" in filename:
        return jsonify({"error": "Invalid filename"}), 400
    if not filename.lower().endswith(".json"):
        filename += ".json"

    try:
        project_folder = _project_template_folder(
            modality=modality,
            explicit_project_path=payload.get("project_path"),
        )
        target = (project_folder / filename).resolve()

        # Safety: must be inside project library — never allow deleting global templates
        if not str(target).startswith(str(project_folder.resolve())):
            return (
                jsonify(
                    {
                        "error": "Deletion is only permitted for project-library templates"
                    }
                ),
                403,
            )

        if not target.exists():
            return jsonify({"error": "Template file not found"}), 404

        target.unlink()
        return jsonify({"ok": True, "message": f"Deleted {filename}"}), 200
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


IMPORT_SOURCE_EXTENSIONS = {".json", ".lsq", ".lsg", ".lss", ".lsa", ".xlsx", ".csv", ".tsv"}


@tools_template_editor_bp.route("/api/template-editor/read-source", methods=["GET"])
def api_template_editor_read_source():
    """Bytes of an import file chosen with the in-app picker, so the page can import it
    like an upload (the import routes below take uploads; the CLI takes --input <path>)."""
    target = Path((request.args.get("path") or "").strip())
    if target.suffix.lower() not in IMPORT_SOURCE_EXTENSIONS:
        return jsonify({"error": f"Not a template source file ({' '.join(sorted(IMPORT_SOURCE_EXTENSIONS))})"}), 400
    if not target.is_file():
        return jsonify({"error": "File not found"}), 404
    return send_file(target)


@tools_template_editor_bp.route("/api/template-editor/import-lsq-lsg", methods=["POST"])
def api_template_editor_import_lsq_lsg():
    """Import a .lsq or .lsg file and return a PRISM template for the editor."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "No file selected"}), 400

    filename_lower = file.filename.lower()
    if filename_lower.endswith(".lsq"):
        source_type = "lsq"
    elif filename_lower.endswith(".lsg"):
        source_type = "lsg"
    else:
        return jsonify({"error": "Unsupported file type. Use .lsq or .lsg"}), 400

    try:
        xml_content = file.read()
        if not xml_content:
            return jsonify({"error": "File is empty"}), 400

        from src.converters.limesurvey import parse_lsq_xml, parse_lsg_xml

        notes = []
        template = (parse_lsq_xml if source_type == "lsq" else parse_lsg_xml)(xml_content, notes)

        if template is None:
            return jsonify({"error": "Failed to parse XML file"}), 400

        template = _strip_template_editor_internal_keys(template)

        reserved = {
            "Technical",
            "Study",
            "Metadata",
            "I18n",
            "LimeSurvey",
            "Scoring",
            "Normative",
        }
        item_keys = [k for k in template if k not in reserved]
        item_count = len(item_keys)

        languages = []
        i18n = template.get("I18n")
        if i18n and isinstance(i18n, dict):
            languages = i18n.get("Languages", [])
        if not languages:
            lang = template.get("Technical", {}).get("Language", "en")
            languages = [lang]

        task_name = template.get("Study", {}).get("TaskName", "imported")
        suggested_filename = f"survey-{task_name}.json"

        return (
            jsonify(
                {
                    "template": template,
                    "suggested_filename": suggested_filename,
                    "source_type": source_type,
                    "item_count": item_count,
                    "languages": languages,
                    "notes": notes,
                }
            ),
            200,
        )

    except Exception as e:
        return jsonify({"error": f"Import failed: {str(e)}"}), 500


@tools_template_editor_bp.route("/api/template-editor/answer-codes", methods=["POST"])
def api_template_editor_answer_codes():
    """Answer codes that are not numbers: without 'codes' the suggestions, with 'codes'
    (code -> number) the template with them applied. Same backend as `survey answer-codes`."""
    from src.survey_answer_codes import apply_answer_numbers, suggest_answer_numbers

    payload = request.get_json(silent=True) or {}
    template, codes = payload.get("template"), payload.get("codes")
    if not isinstance(template, dict):
        return jsonify({"error": "No template"}), 400
    if not codes:
        return jsonify({"suggestions": suggest_answer_numbers(template)}), 200
    pairs = ",".join(f"{code}={number}" for code, number in codes.items())
    print(f'[PRISM] python prism_tools.py survey answer-codes --template <template.json> --set "{pairs}"')
    try:
        changed = apply_answer_numbers(template, codes)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"template": template, "changed": changed}), 200


@tools_template_editor_bp.route("/api/template-editor/import-limesurvey", methods=["POST"])
def api_template_editor_import_limesurvey():
    """List the questionnaires in a .lss/.lsa (no 'key') or return one as a
    PRISM template ('key'). Same backend as `survey import-limesurvey`."""
    file = request.files.get("file")
    if file is None or not file.filename:
        return jsonify({"error": "No file uploaded"}), 400
    split = (request.form.get("split") or "group").strip()
    key = (request.form.get("key") or "").strip()

    project_path = (request.form.get("project_path") or "").strip() or None
    use_library = (request.form.get("use_library") or "").strip().lower() in ("1", "true")
    name = (request.form.get("name") or "").strip() or None

    from src.converters.limesurvey import (
        limesurvey_questionnaire,
        list_limesurvey_questionnaires,
        read_lss_xml,
    )
    from src.converters.template_import import finish_import

    command = f"python prism_tools.py survey import-limesurvey --input {file.filename} --split {split}"
    if project_path:
        command += " --project <project>"
    print(f"[PRISM] CLI equivalent: {command}" + (f" --select {key}{' --use-library' if use_library else ''}{f' --name {name!r}' if name else ''} --output <dir>" if key else ""))
    try:
        xml = read_lss_xml(file.read(), file.filename)
        if not key:
            questionnaires = list_limesurvey_questionnaires(
                xml, split, source_name=file.filename, project_path=project_path, match_library=True
            )
            return jsonify({"questionnaires": questionnaires, "split": split}), 200
        template, notes = limesurvey_questionnaire(xml, key, split)
        payload = finish_import(
            template, template["Study"]["OriginalName"], project_path, use_library, notes, rename=name
        )
    except ValueError as e:
        print(f"[PRISM] LimeSurvey import failed: {e}")
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        print(f"[PRISM] LimeSurvey import failed: {e}")
        return jsonify({"error": f"Import failed: {e}"}), 500
    return jsonify(payload), 200


@tools_template_editor_bp.route("/api/template-editor/import-pavlovia", methods=["POST"])
def api_template_editor_import_pavlovia():
    """List the pages of a Pavlovia (SurveyJS) survey .json (no 'key') or return one as a
    PRISM template ('key'). Same backend as `survey import-pavlovia`."""
    file = request.files.get("file")
    if file is None or not file.filename:
        return jsonify({"error": "No file uploaded"}), 400
    split = (request.form.get("split") or "page").strip()
    key = (request.form.get("key") or "").strip()
    project_path = (request.form.get("project_path") or "").strip() or None

    from src.converters.pavlovia_import import list_pavlovia_questionnaires, pavlovia_questionnaire
    from src.converters.template_import import finish_import

    command = f"python prism_tools.py survey import-pavlovia --input {file.filename} --split {split}"
    print(f"[PRISM] CLI equivalent: {command}" + (f" --select {key} --output <dir>" if key else ""))
    try:
        survey = json.loads(file.read().decode("utf-8-sig"))
        if not key:
            questionnaires = list_pavlovia_questionnaires(
                survey, split, source_name=file.filename, project_path=project_path, match_library=True
            )
            return jsonify({"questionnaires": questionnaires, "split": split}), 200
        template, notes = pavlovia_questionnaire(survey, key, split)
        payload = finish_import(template, template["Study"]["OriginalName"], project_path, notes=notes)
    except ValueError as e:  # includes JSON and unicode decode errors
        print(f"[PRISM] Pavlovia import failed: {e}")
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        print(f"[PRISM] Pavlovia import failed: {e}")
        return jsonify({"error": f"Import failed: {e}"}), 500

    return jsonify(payload), 200


@tools_template_editor_bp.route("/api/template-editor/import-excel", methods=["POST"])
def api_template_editor_import_excel():
    """Import an Excel/CSV/TSV codebook and return a PRISM template for the editor.

    Two-phase, stateless: without a 'group' field, returns a summary of the
    instrument groups detected in the file (grouped by variable-name prefix)
    so the caller can let the user pick one. With 'group' set, re-parses the
    file and returns a full template for just that group.
    """
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "No file selected"}), 400

    filename_lower = file.filename.lower()
    if not any(filename_lower.endswith(ext) for ext in (".xlsx", ".csv", ".tsv")):
        return jsonify({"error": "Unsupported file type. Use .xlsx, .csv, or .tsv"}), 400

    group = (request.form.get("group") or "").strip()
    project_path = (request.form.get("project_path") or "").strip() or None

    try:
        from src.converters.excel_template_import import group_notes, parse_excel_groups, summarize_groups
        from src.converters.template_import import finish_import

        file_bytes = file.read()
        problems = []
        groups = parse_excel_groups(file_bytes, file.filename, problems)
        if not groups:
            return jsonify({"error": "No variables found in the file"}), 400

        if not group:
            return (
                jsonify(
                    {
                        "groups": summarize_groups(groups),
                        "group_count": len(groups),
                    }
                ),
                200,
            )

        template = groups.get(group)
        if template is None:
            return jsonify({"error": f"Group '{group}' not found in file"}), 400

        notes = group_notes(template, problems)
        return jsonify(finish_import(template, group, project_path, notes=notes)), 200

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Import failed: {str(e)}"}), 500
