"""Opening a project pins the latest explicit version of every modality in use (data or templates) that has no pin;
a template the version rejects blocks that modality's pin and is named in the notice. Same text in CLI and Studio."""
import json

from test_modality_version_update_check import _project

from src.modality_versions import current_version, pin_unpinned_in_use, read_pins


def test_templates_without_a_pin_get_the_latest_exact_version(tmp_path):
    project = _project(tmp_path)

    result = pin_unpinned_in_use(project)

    latest = current_version("survey")
    assert result["pinned"] == {"survey": latest}
    assert read_pins(project)[0] == {"survey": latest}
    assert latest in result["notice"] and "SchemaVersion" in result["notice"]


def test_data_without_a_pin_is_pinned_too(tmp_path):
    (tmp_path / "project.json").write_text("{}", encoding="utf-8")
    folder = tmp_path / "sub-01" / "survey"
    folder.mkdir(parents=True)
    (folder / "sub-01_task-a_survey.tsv").write_text("x")

    assert pin_unpinned_in_use(tmp_path)["pinned"] == {"survey": current_version("survey")}


def test_a_rejected_template_blocks_the_pin_and_is_named(tmp_path):
    project = _project(tmp_path, broken=("old",))

    result = pin_unpinned_in_use(project)

    assert result["pinned"] == {} and read_pins(project)[0] == {}
    assert "survey-old.json" in result["notice"]


def test_nothing_in_use_or_already_pinned_is_silent(tmp_path):
    (tmp_path / "project.json").write_text("{}", encoding="utf-8")
    assert pin_unpinned_in_use(tmp_path) == {"pinned": {}, "blocked": {}, "notice": ""}
    (tmp_path / "p").mkdir()
    project = _project(tmp_path / "p", pins={"survey": "2.1.7"})
    assert pin_unpinned_in_use(project)["pinned"] == {}
    assert json.loads((project / "project.json").read_text(encoding="utf-8"))["SchemaVersions"] == {"survey": "2.1.7"}


def test_cli_ensure_prints_the_notice_and_pins(tmp_path, capsys):
    from types import SimpleNamespace

    import src.cli.commands.modality_version as cmds

    project = _project(tmp_path)
    cmds.cmd_modality_version_ensure(SimpleNamespace(project=str(project), json=True))

    out = json.loads(capsys.readouterr().out)
    assert out["success"] and out["pinned"] == {"survey": current_version("survey")}
    assert out["notice"].startswith("SchemaVersion is required")


def test_cli_pin_without_names_reports_a_blocked_modality_and_fails(tmp_path, capsys):
    from types import SimpleNamespace

    import pytest

    import src.cli.commands.modality_version as cmds

    project = _project(tmp_path, broken=("old",))
    with pytest.raises(SystemExit):
        cmds.cmd_modality_version_pin(SimpleNamespace(project=str(project), names=[], json=False))
    assert "survey-old.json" in capsys.readouterr().out


def test_a_write_error_is_a_blocked_modality_not_an_exception(tmp_path, monkeypatch):
    import src.modality_versions as mv

    def boom(*a, **k):
        raise OSError("read-only file system")

    monkeypatch.setattr(mv, "update_modality", boom)
    result = pin_unpinned_in_use(_project(tmp_path))

    assert "survey" in result["blocked"] and "read-only" in result["notice"]


def test_the_editor_starts_on_the_latest_version_when_the_pin_is_stale(tmp_path):
    from src.modality_versions import editor_versions

    project = _project(tmp_path, pins={"survey": "9.9.9"})

    assert editor_versions("survey", project)["selected"] == current_version("survey")
