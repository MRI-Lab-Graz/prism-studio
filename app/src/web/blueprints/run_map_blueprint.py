"""Thin Flask adapter over src.run_map and src.mapping_dir (the rule lives there; CLI: `run-map`, `mapping migrate`)."""

from flask import Blueprint, jsonify, request

from src.mapping_dir import MappingMigrationError, legacy_files, migrate
from src.run_map import RunMapError, load_run_map, remove_run_entries, set_run_entries

from .tools_helpers import _resolve_requested_or_current_project_root

run_map_bp = Blueprint("run_map", __name__)



def _root(path):
    return _resolve_requested_or_current_project_root(path)


@run_map_bp.route("/api/run-map", methods=["GET"])
def api_get_run_map():
    root = _root(request.args.get("project_path"))
    if root is None:
        return jsonify({"error": "No project selected"}), 400
    try:
        return jsonify({"ok": True, "map": load_run_map(root)})
    except RunMapError as exc:
        return jsonify({"error": str(exc)}), 400


@run_map_bp.route("/api/run-map", methods=["POST"])
def api_set_run_map():
    payload = request.get_json(silent=True) or {}
    root = _root(payload.get("project_path"))
    if root is None:
        return jsonify({"error": "No project selected"}), 400
    entries = payload.get("entries")
    if not isinstance(entries, dict) or not entries:
        return jsonify({"error": "entries must be a non-empty object of label to run name"}), 400
    try:
        return jsonify({"ok": True, "map": set_run_entries(root, entries, session=payload.get("session") or None)})
    except RunMapError as exc:
        return jsonify({"error": str(exc)}), 400


@run_map_bp.route("/api/run-map", methods=["DELETE"])
def api_unset_run_map():
    payload = request.get_json(silent=True) or {}
    root = _root(payload.get("project_path"))
    if root is None:
        return jsonify({"error": "No project selected"}), 400
    labels = payload.get("labels")
    if not isinstance(labels, list) or not labels:
        return jsonify({"error": "labels must be a non-empty list"}), 400
    try:
        return jsonify({"ok": True, "map": remove_run_entries(root, labels, session=payload.get("session") or None)})
    except RunMapError as exc:
        return jsonify({"error": str(exc)}), 400


@run_map_bp.route("/api/mapping/status", methods=["GET"])
def api_mapping_status():
    root = _root(request.args.get("project_path"))
    if root is None:
        return jsonify({"error": "No project selected"}), 400
    return jsonify({"ok": True, "legacy": legacy_files(root)})


@run_map_bp.route("/api/mapping/migrate", methods=["POST"])
def api_mapping_migrate():
    payload = request.get_json(silent=True) or {}
    root = _root(payload.get("project_path"))
    if root is None:
        return jsonify({"error": "No project selected"}), 400
    try:
        return jsonify({"ok": True, "moved": migrate(root)})
    except MappingMigrationError as exc:
        return jsonify({"error": str(exc)}), 400
