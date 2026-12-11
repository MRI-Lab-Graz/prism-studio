"""A project pinned to an older schema is told so, and decides: update or keep."""

import json

import pytest
from flask import Flask

from src.modality_versions import (
    _write_pins,
    current_version,
    freeze_modality,
    project_schema_summary,
    update_modality,
)
from src.runner import validate_dataset
from src.web.blueprints.validation import validation_bp


def _project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "dataset_description.json").write_text(json.dumps({"Name": "x", "BIDSVersion": "1.10.1"}))
    (root / "project.json").write_text("{}")
    _write_pins(root, {"survey": "1.1.1"}, {})
    (root / "sub-01" / "survey").mkdir(parents=True)
    (root / "sub-01" / "survey" / "sub-01_task-x_survey.tsv").write_text("q1\n1\n")
    return root


def _notices(root, **kwargs):
    issues, _stats = validate_dataset(str(root), run_bids=False, **kwargs)
    return [(i[0], i[1]) for i in issues if "Newer versions are available" in str(i[1])]


def test_validation_says_a_newer_schema_exists_and_how_to_decide(tmp_path):
    ((level, message),) = _notices(_project(tmp_path))
    assert level == "INFO"
    assert current_version("survey") in message and "1.1.1" in message
    assert f'modality-version update "{tmp_path}" survey' in message and "freeze" in message


def test_no_notice_once_the_user_chose_to_keep_the_old_version(tmp_path):
    freeze_modality(_project(tmp_path), "survey")
    assert _notices(tmp_path) == []


def test_no_notice_when_the_run_does_not_use_the_pin(tmp_path):
    assert _notices(_project(tmp_path), modality_versions={"survey": current_version("survey")}) == []


def test_the_summary_names_the_newer_version_until_decided(tmp_path):
    (entry,) = project_schema_summary(_project(tmp_path))["schemas"]
    assert entry["newer"] == current_version("survey")
    freeze_modality(tmp_path, "survey")
    (entry,) = project_schema_summary(tmp_path)["schemas"]
    assert "newer" not in entry


@pytest.mark.parametrize("choice, command", [("update", update_modality), ("freeze", freeze_modality)])
def test_studio_buttons_write_what_the_command_writes(tmp_path, choice, command):
    studio, cli = _project(tmp_path / "studio"), _project(tmp_path / "cli")
    app = Flask(__name__)
    app.secret_key = "test"  # pragma: allowlist secret
    app.register_blueprint(validation_bp)
    client = app.test_client()
    with client.session_transaction() as session:
        session["current_project_path"] = str(studio)

    response = client.post("/validate/schema-version", data={"choice": f"{choice} survey"})
    command(cli, "survey")

    assert response.status_code == 302
    assert (studio / "project.json").read_bytes() == (cli / "project.json").read_bytes()
