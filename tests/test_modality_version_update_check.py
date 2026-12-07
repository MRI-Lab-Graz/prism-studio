"""`modality-version update`: the check validates every project template against the target version; the pin moves
only when all pass (and the templates are stamped with it); a project without a pin is brought to an explicit one."""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.modality_versions import ModalityVersionError, check_update, current_version, read_pins, update_modality

DEMO = Path(__file__).resolve().parent.parent / "examples/workshop/chapter_3_survey_import/survey-demo.json"
OLD = "2.1.7"


def _project(tmp_path, pins=None, templates=("demo",), broken=()):
    (tmp_path / "project.json").write_text(json.dumps({"SchemaVersions": pins} if pins else {}), encoding="utf-8")
    folder = tmp_path / "code" / "library" / "survey"
    folder.mkdir(parents=True)
    for task in templates:
        template = json.loads(DEMO.read_text(encoding="utf-8"))
        template["Metadata"]["SchemaVersion"] = OLD
        (folder / f"survey-{task}.json").write_text(json.dumps(template), encoding="utf-8")
    for task in broken:
        (folder / f"survey-{task}.json").write_text(json.dumps({"Metadata": {"SchemaVersion": "1.1.1"}}), encoding="utf-8")
    return tmp_path


def test_the_check_names_explicit_versions_and_passes_when_every_template_does(tmp_path):
    report = check_update(_project(tmp_path, {"survey": OLD}), "survey")

    assert (report["pinned"], report["target"]) == (OLD, current_version("survey"))
    assert report["ok"] and [t["file"] for t in report["templates"]] == ["survey-demo.json"]


def test_the_check_lists_a_template_the_target_version_rejects(tmp_path):
    report = check_update(_project(tmp_path, {"survey": OLD}, broken=("old",)), "survey")

    by_file = {t["file"]: t for t in report["templates"]}
    assert not report["ok"]
    assert by_file["survey-demo.json"]["problems"] == []
    assert by_file["survey-old.json"]["problems"] and by_file["survey-old.json"]["stamp"] == "1.1.1"


def test_a_template_without_a_schema_version_fails_the_check(tmp_path):
    project = _project(tmp_path, {"survey": OLD})
    path = project / "code/library/survey/survey-demo.json"
    template = json.loads(path.read_text(encoding="utf-8"))
    del template["Metadata"]["SchemaVersion"]
    path.write_text(json.dumps(template), encoding="utf-8")

    report = check_update(project, "survey")

    assert not report["ok"] and "SchemaVersion" in " ".join(report["templates"][0]["problems"])


def test_a_project_without_a_pin_is_checked_too(tmp_path):
    report = check_update(_project(tmp_path), "survey")

    assert report["pinned"] is None and report["target"] == current_version("survey") and report["ok"]


def test_update_refuses_while_a_template_fails_and_changes_nothing(tmp_path):
    project = _project(tmp_path, {"survey": OLD}, broken=("old",))
    before = (project / "project.json").read_text(encoding="utf-8")

    with pytest.raises(ModalityVersionError, match="survey-old.json"):
        update_modality(project, "survey")

    assert (project / "project.json").read_text(encoding="utf-8") == before
    assert json.loads((project / "code/library/survey/survey-demo.json").read_text(encoding="utf-8"))["Metadata"]["SchemaVersion"] == OLD


def test_update_pins_the_explicit_version_and_stamps_the_templates(tmp_path):
    project = _project(tmp_path, {"survey": OLD})

    assert update_modality(project, "survey") == current_version("survey")

    pins, acknowledged = read_pins(project)
    assert pins == acknowledged == {"survey": current_version("survey")}
    stamped = json.loads((project / "code/library/survey/survey-demo.json").read_text(encoding="utf-8"))
    assert stamped["Metadata"]["SchemaVersion"] == current_version("survey")


def test_update_pins_a_project_that_had_no_pin(tmp_path):
    project = _project(tmp_path)

    assert update_modality(project, "survey") == current_version("survey")
    assert read_pins(project)[0] == {"survey": current_version("survey")}


def _args(project):
    return SimpleNamespace(project=str(project), name="survey", check=False, json=True)


def test_the_cli_check_reports_and_writes_nothing(tmp_path, capsys):
    from src.cli.commands.modality_version import cmd_modality_version_update

    project = _project(tmp_path, {"survey": OLD}, broken=("old",))
    before = (project / "project.json").read_text(encoding="utf-8")

    with pytest.raises(SystemExit) as stop:
        cmd_modality_version_update(SimpleNamespace(project=str(project), name="survey", check=True, json=True))

    out = json.loads(capsys.readouterr().out)
    assert stop.value.code == 1 and out["ok"] is False and out["target"] == current_version("survey")
    assert (project / "project.json").read_text(encoding="utf-8") == before


def test_the_cli_update_moves_the_pin_when_the_check_is_clean(tmp_path, capsys):
    from src.cli.commands.modality_version import cmd_modality_version_update

    project = _project(tmp_path, {"survey": OLD})
    cmd_modality_version_update(_args(project))

    assert json.loads(capsys.readouterr().out)["version"] == current_version("survey")
    assert read_pins(project)[0] == {"survey": current_version("survey")}
