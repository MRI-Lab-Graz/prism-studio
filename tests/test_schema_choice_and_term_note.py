"""A newer schema must be decided before a person validates; unofficial columns give one note, not one each."""

import json
import sys

import pytest
from flask import Flask

import src.modality_versions as mv
from src.runner import validate_dataset
from src.web.blueprints.validation import validation_bp
from test_validator_biosample_terms import _project as _biosample


def _project(tmp_path, survey_version="1.1.1"):
    (tmp_path / "dataset_description.json").write_text(json.dumps({"Name": "x", "BIDSVersion": "1.10.1"}))
    (tmp_path / "project.json").write_text(json.dumps({"SchemaVersions": {"survey": survey_version}}))
    folder = tmp_path / "sub-01" / "survey"
    folder.mkdir(parents=True)
    (folder / "sub-01_task-x_survey.tsv").write_text("q1\n1\n")
    return tmp_path


def _prism(monkeypatch, capsys, *args, terminal=True):
    import prism_validator_cli_under_test as prism  # loaded by the fixture below

    monkeypatch.setattr(sys, "argv", ["prism.py", *args, "--no-bids"])
    monkeypatch.setattr(sys.stdout, "isatty", lambda: terminal, raising=False)
    with pytest.raises(SystemExit) as stop:
        prism.main()
    return stop.value.code, capsys.readouterr().out


@pytest.fixture(autouse=True)
def _load_prism(monkeypatch):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "app" / "prism.py"
    spec = importlib.util.spec_from_file_location("prism_validator_cli_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setitem(sys.modules, spec.name, module)


def test_in_a_terminal_an_undecided_newer_schema_stops_the_validation(tmp_path, monkeypatch, capsys):
    code, out = _prism(monkeypatch, capsys, str(_project(tmp_path)))

    assert code == 2
    assert "Choose before validating" in out and "modality-version freeze" in out
    assert "Validating dataset" not in out


def test_after_keep_the_validation_runs(tmp_path, monkeypatch, capsys):
    project = _project(tmp_path)
    mv.freeze_modality(project, "survey")

    _code, out = _prism(monkeypatch, capsys, str(project))

    assert "Validating dataset" in out and "newer survey schema" not in out


@pytest.mark.parametrize("args,terminal", [((), False), (("--json",), True), (("--modality-version", "survey=1.1.1"), True)])
def test_scripts_and_an_explicit_version_are_not_stopped(tmp_path, monkeypatch, capsys, args, terminal):
    _code, out = _prism(monkeypatch, capsys, str(_project(tmp_path)), *args, terminal=terminal)

    assert "Choose before validating" not in out


def test_studio_refuses_to_validate_until_the_choice_is_made(tmp_path):
    project = _project(tmp_path)
    app = Flask(__name__)
    app.secret_key = "test"  # pragma: allowlist secret
    app.register_blueprint(validation_bp)

    reply = app.test_client().post(
        "/validate_folder", data={"folder_path": str(project)}, headers={"X-Requested-With": "XMLHttpRequest"}
    )

    assert reply.status_code == 400
    assert "Choose before validating" in reply.get_json()["error"]


def test_unofficial_columns_of_all_files_give_one_note(tmp_path):
    (tmp_path / "dataset_description.json").write_text(json.dumps({"Name": "x", "BIDSVersion": "1.10.1"}))
    (tmp_path / "participants.tsv").write_text("participant_id\tzorbleness\tquuxity\nsub-01\t1\t2\n")
    (tmp_path / "participants.json").write_text(
        json.dumps({"zorbleness": {"Units": "au"}, "quuxity": {"Units": "au"}})
    )
    _biosample(tmp_path, {"flurb_left": {"Description": "d", "Units": "kg"}}, rows="flurb_left\n1\n")

    issues, _stats = validate_dataset(str(tmp_path), run_bids=False)

    (note,) = [str(i[1]) for i in issues if "official" in str(i[1])]
    assert note.startswith("3 columns are not official terms:")
    assert all(name in note for name in ("zorbleness", "quuxity", "flurb_left"))
    assert note.count("terms propose") == 1 and note.count("spec local add-term") == 1


def test_a_pinned_modality_without_data_asks_for_no_choice(tmp_path):
    """The Validate page has Update/Keep only for modalities with data: never block without a button."""
    (tmp_path / "project.json").write_text(json.dumps({"SchemaVersions": {"survey": "1.1.1"}}))

    assert mv.choice_required(tmp_path) == ""
