"""A project pinned to an older schema is told so, and decides: update or keep."""

import json


from src.modality_versions import (
    _write_pins,
    current_version,
    freeze_modality,
    project_schema_summary,
)
from src.runner import validate_dataset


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
