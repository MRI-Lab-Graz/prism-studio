"""The template editor works against the schema version the project is pinned to, not always the latest."""
import json
from pathlib import Path

from src.modality_versions import current_version, load_schema_for_project

APP = Path(__file__).resolve().parent.parent / "app"
SCHEMAS = str(APP / "schemas")
OLD = "2.1.7"  # archived survey version


def _project(tmp_path, pins):
    (tmp_path / "project.json").write_text(json.dumps({"SchemaVersions": pins}), encoding="utf-8")
    return tmp_path


def test_a_pinned_project_gets_its_pinned_schema(tmp_path):
    assert current_version("survey") != OLD
    schema = load_schema_for_project("survey", _project(tmp_path, {"survey": OLD}), SCHEMAS)
    assert schema["version"] == OLD


def test_an_unpinned_project_or_no_project_gets_the_latest(tmp_path):
    latest = current_version("survey")
    assert load_schema_for_project("survey", _project(tmp_path, {}), SCHEMAS)["version"] == latest
    assert load_schema_for_project("survey", None, SCHEMAS)["version"] == latest


def test_a_legacy_bundle_choice_ignores_the_pin(tmp_path):
    schema = load_schema_for_project("survey", _project(tmp_path, {"survey": OLD}), SCHEMAS, version="v0.2")
    assert schema["version"] != OLD


def _template_with_a_field_only_newer_versions_know():
    demo = APP.parent / "examples/workshop/chapter_3_survey_import/survey-demo.json"
    template = json.loads(demo.read_text(encoding="utf-8"))
    template["Study"]["ItemTextsIncluded"] = "yes"  # a boolean since 2.1.x; unknown (so unchecked) in 2.1.0
    return template


def test_validate_follows_the_pinned_version(tmp_path):
    from src.template_validate import validate_template_document

    template = _template_with_a_field_only_newer_versions_know()
    latest = validate_template_document(template, modality="survey", app_root=APP)
    pinned = validate_template_document(
        template, modality="survey", app_root=APP, project_root=_project(tmp_path, {"survey": "2.1.0"})
    )

    assert any("ItemTextsIncluded" in e["path"] or "yes" in e["message"] for e in latest["errors"])
    assert pinned["errors"] == []


def test_saving_stamps_the_version_the_template_was_checked_against(tmp_path):
    from src.template_save import save_template

    project = _project(tmp_path, {"survey": OLD})
    template = json.loads((APP.parent / "examples/workshop/chapter_3_survey_import/survey-demo.json").read_text(encoding="utf-8"))
    template["Metadata"]["SchemaVersion"] = "1.1.1"  # an old stamp

    saved = save_template("survey", "survey-demo.json", template, target="project", project_root=project, app_root=APP)

    assert json.loads(Path(saved.path).read_text(encoding="utf-8"))["Metadata"]["SchemaVersion"] == OLD


def test_the_cli_and_studio_validate_against_the_same_pin(tmp_path, capsys):
    import importlib
    from types import SimpleNamespace

    from flask import Flask

    from src.cli.commands.library import cmd_library_template_validate

    project = _project(tmp_path, {"survey": "2.1.0"})
    template = _template_with_a_field_only_newer_versions_know()
    source = tmp_path / "survey-demo.json"
    source.write_text(json.dumps(template), encoding="utf-8")

    app = Flask(__name__, root_path=str(APP))
    blueprint = importlib.import_module("src.web.blueprints.tools_template_editor_blueprint")
    app.register_blueprint(blueprint.tools_template_editor_bp)
    studio = app.test_client().post(
        "/api/template-editor/validate",
        json={"modality": "survey", "template": template, "project_path": str(project)},
    ).get_json()
    cmd_library_template_validate(SimpleNamespace(
        template=str(source), modality="survey", schema_version="stable", is_global=False, json=True,
        project=str(project),
    ))

    assert json.loads(capsys.readouterr().out) == studio
    assert studio["errors"] == []  # the pinned 2.1.0 does not know the field; the latest would reject it


def test_the_cli_and_studio_give_the_same_schema_for_a_pinned_project(tmp_path, capsys):
    import importlib
    from types import SimpleNamespace

    from flask import Flask

    from src.cli.commands.library import cmd_library_template_schema

    project = _project(tmp_path, {"survey": OLD})
    app = Flask(__name__, root_path=str(APP))
    app.register_blueprint(importlib.import_module("src.web.blueprints.tools_template_editor_blueprint").tools_template_editor_bp)
    studio = app.test_client().get(f"/api/template-editor/schema?modality=survey&project_path={project}").get_json()
    cmd_library_template_schema(SimpleNamespace(modality="survey", schema_version="stable", project=str(project)))

    assert json.loads(capsys.readouterr().out) == studio["schema"]
    assert studio["schema"]["version"] == OLD
