"""Studio and a project whose rawdata is closed: greyed-out pages (UI state) and the refusal of the routes that write.

What "closed" means is src.rawdata_state, the same rule the CLI uses.
"""

from __future__ import annotations

from flask import Flask, jsonify, request, session

from src.rawdata_state import RawDataClosedError, rawdata_state, require_rawdata_open

# The pages that write rawdata: the converter page hosts every importer.
LOCKED_ENDPOINTS = {"tools.converter", "tools.file_management", "json_editor.editor_index"}

# The routes that run a command of RAWDATA_WRITERS (app/src/cli/dispatch.py): refused while the rawdata is closed,
# like the command. tests/test_rawdata_guard_studio.py derives this list from tests/route_cli_map.json and fails when
# the two differ, so a new route cannot slip by. (Preview routes of a writer are refused too: their page is greyed out.)
RAWDATA_WRITER_ENDPOINTS = {
    "conversion.api_batch_convert",
    "conversion.api_batch_convert_start",
    "conversion.api_biometrics_convert",
    "conversion.api_biometrics_convert_start",
    "conversion.api_biosample_import",
    "conversion.api_environment_convert_start",
    "conversion.api_physio_convert",
    "conversion.api_physio_rename",
    "conversion_participants.api_participants_convert_start",
    "conversion_participants.api_participants_merge",
    "conversion_participants.api_participants_merge_conflicts",
    "conversion_survey.api_survey_convert",
    "conversion_survey.api_survey_convert_preview",
    "conversion_survey.api_survey_prepare_workflow",
    "conversion_survey.api_survey_workflow_command",
    "json_editor.save_file",
    "json_editor.save_path",
    "projects.delete_project",
    "projects.fix_project",
    "projects.remove_scans_tsv_files",
    "projects.save_participants_schema",
    "tools.api_file_management_delete",
    "tools.api_file_management_entity_rewrite",
    "tools.api_file_management_entity_rewrite_start",
    "tools.api_file_management_run_renumber",
    "tools.api_file_management_session_rewrite",
    "tools.api_file_management_subject_rewrite",
    "tools.api_file_management_subject_rewrite_start",
    "tools.api_file_management_undo_start",
    "tools.api_file_management_wide_to_long",
    "tools.api_file_management_wide_to_long_preview",
    "tools.fix_participants_bids",
    "tools_template_editor.api_template_editor_import_limesurvey",
    "tools_template_editor.api_template_editor_import_pavlovia",
}
_WRITING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def rawdata_lock_context(project_path, endpoint) -> dict:
    if not project_path:
        return {"closed": False, "version": 1, "locked": False}
    state = rawdata_state(project_path)
    return {
        "closed": state["closed"],
        "version": state["version"],
        "locked": state["closed"] and endpoint in LOCKED_ENDPOINTS,
    }


# What the writer routes call the folder or file they write to (a source or a library is never one of these).
_TARGET_KEYS = ("project_path", "dataset_path", "path", "file_path")


def _named_targets() -> list[str]:
    """Every project, folder or file the request names as its target (query, JSON or form)."""
    body = request.get_json(silent=True)
    sources = [request.args, request.form, body if isinstance(body, dict) else {}]
    return [v for source in sources for key in _TARGET_KEYS if isinstance(v := source.get(key), str) and v.strip()]


def _refusal(path) -> str | None:
    """Why `path` may not be written ('' when it may); None when it cannot be read as a path (the route rejects it)."""
    if "\0" in str(path):  # not a path anywhere, but Windows resolves it without complaint
        return None
    try:
        require_rawdata_open(path)
    except RawDataClosedError as exc:
        return str(exc)
    except (ValueError, OSError):
        return None
    return ""


def install_rawdata_guard(app: Flask) -> None:
    @app.before_request
    def _refuse_writes_on_closed_rawdata():
        if request.endpoint not in RAWDATA_WRITER_ENDPOINTS or request.method not in _WRITING_METHODS:
            return None
        answers = [_refusal(target) for target in _named_targets()]
        open_project = session.get("current_project_path")
        if open_project and all(answer is None for answer in answers):  # nothing named that can be read: the open project
            answers.append(_refusal(open_project))
        message = next((answer for answer in answers if answer), "")
        if message:
            return jsonify({"success": False, "ok": False, "error": message, "code": "rawdata_closed"}), 409
        return None
