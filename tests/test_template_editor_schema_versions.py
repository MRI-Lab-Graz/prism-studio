"""The template editor names the schema version it uses as an explicit number (the project's pin, else the latest),
never "stable"; Studio and `modality-version list --project` answer from the same function."""
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

from src.modality_versions import current_version, editor_versions

APP = Path(__file__).resolve().parent.parent / "app"
SCHEMAS = str(APP / "schemas")


def _project(tmp_path, pins):
    (tmp_path / "project.json").write_text(json.dumps({"SchemaVersions": pins}), encoding="utf-8")
    return tmp_path


def test_the_editor_offers_explicit_numbers_newest_first_and_starts_on_the_latest(tmp_path):
    result = editor_versions("survey", _project(tmp_path, {}), SCHEMAS)

    assert result["selected"] == current_version("survey") == result["versions"][0]
    assert "stable" not in result["versions"] and "2.1.7" in result["versions"]


def test_the_editor_starts_on_the_projects_pin(tmp_path):
    assert editor_versions("survey", _project(tmp_path, {"survey": "2.1.7"}), SCHEMAS)["selected"] == "2.1.7"


def _studio():
    from flask import Flask

    app = Flask(__name__, root_path=str(APP))
    app.register_blueprint(importlib.import_module("src.web.blueprints.tools_template_editor_blueprint").tools_template_editor_bp)
    return app.test_client()


def test_studio_and_the_cli_give_the_same_answer(tmp_path, capsys):
    from src.cli.commands.modality_version import cmd_modality_version_list

    project = _project(tmp_path, {"survey": "2.1.7"})
    studio = _studio().get(f"/api/template-editor/schema-versions?modality=survey&project_path={project}").get_json()
    cmd_modality_version_list(SimpleNamespace(name="survey", project=str(project), json=True))
    cli = json.loads(capsys.readouterr().out)

    assert studio == cli["editor"]["survey"] and studio["selected"] == "2.1.7"


def test_an_unknown_modality_is_a_bad_request():
    assert _studio().get("/api/template-editor/schema-versions?modality=nope").status_code == 400
