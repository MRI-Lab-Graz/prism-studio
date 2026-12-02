"""Thin Flask adapter over src.rawdata_state (the rule lives there; the CLI runs the same functions)."""

from flask import Blueprint, jsonify, request

from src.rawdata_state import (
    RawDataGateError,
    close_rawdata,
    rawdata_state,
    reopen_rawdata,
)

from .tools_helpers import _resolve_requested_or_current_project_root

rawdata_bp = Blueprint("rawdata", __name__)

_NO_PROJECT = ({"ok": False, "error": "No project selected"}, 400)


def _root(explicit):
    return _resolve_requested_or_current_project_root(explicit)


@rawdata_bp.route("/api/rawdata", methods=["GET"])
def api_rawdata_state():
    root = _root(request.args.get("project_path"))
    if root is None:
        return jsonify(_NO_PROJECT[0]), _NO_PROJECT[1]
    return jsonify({"ok": True, **rawdata_state(root)})


@rawdata_bp.route("/api/rawdata/close", methods=["POST"])
def api_rawdata_close():
    payload = request.get_json(silent=True) or {}
    root = _root(payload.get("project_path"))
    if root is None:
        return jsonify(_NO_PROJECT[0]), _NO_PROJECT[1]
    try:
        result = close_rawdata(
            root,
            exclusions=payload.get("exclusions") or None,
            no_exclusions=bool(payload.get("no_exclusions")),
            deviations=payload.get("deviations"),
            no_deviations=bool(payload.get("no_deviations")),
            confirm_warnings=bool(payload.get("confirm_warnings")),
        )
    except RawDataGateError as exc:
        return jsonify(
            {
                "ok": False,
                "error": str(exc),
                "problems": exc.problems,
                "needs_confirmation": exc.needs_confirmation,
            }
        ), 400
    return jsonify(
        {
            "ok": True,
            "already_closed": result.already_closed,
            "message": result.message,
            "warnings": result.warnings,
            "marker": result.marker,
        }
    )


@rawdata_bp.route("/api/rawdata/reopen", methods=["POST"])
def api_rawdata_reopen():
    payload = request.get_json(silent=True) or {}
    root = _root(payload.get("project_path"))
    if root is None:
        return jsonify(_NO_PROJECT[0]), _NO_PROJECT[1]
    try:
        marker = reopen_rawdata(root, reason=payload.get("reason") or "")
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "marker": marker})
