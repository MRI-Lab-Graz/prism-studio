"""Warnings a user could not act on: cut-off text, no code, an unnamed version pin."""

import json

import pytest

from src.issues import get_fix_hint, infer_code_from_message
from src.modality_versions import _write_pins
from src.participants_levels import check_participants_levels
from src.runner import validate_dataset
from src.web.path_utils import strip_temp_path_from_message
from src.web.reporting_utils import format_validation_results


def _wrong_code_issue(tmp_path):
    (tmp_path / "participants.tsv").write_text("participant_id\teducation\nsub-01\t2\n")
    (tmp_path / "participants.json").write_text(
        json.dumps({"education": {"Levels": {"2": "x"}, "Annotations": {"TermURL": "ncit:C17782"}}})
    )
    (issue,) = check_participants_levels(str(tmp_path))
    return issue


def _shown(issue, tmp_path):
    results = format_validation_results([issue], type("S", (), {"total_files": 1})(), str(tmp_path))
    (group,) = results["warning_groups"].values()
    return group


def test_studio_shows_the_whole_message_not_only_what_follows_the_colon(tmp_path):
    shown = "".join(_shown(_wrong_code_issue(tmp_path), tmp_path)["messages"])
    assert "'education'" in shown and "ncit:C17782" in shown


def test_a_message_starting_with_the_file_path_is_still_grouped_without_it(tmp_path):
    for message in ("sub-01/x_survey.json schema error: bad", "sub-01_x.tsv: bad"):
        assert list(_shown(("WARNING", message), tmp_path)["messages"]) == ["bad"]


def test_a_withdrawn_term_code_has_its_own_error_code(tmp_path):
    code = infer_code_from_message(_wrong_code_issue(tmp_path)[1])
    assert code == "PRISM711"
    assert "TermURL" in get_fix_hint(code)


def _version_warning(tmp_path, declared):
    (tmp_path / "dataset_description.json").write_text(json.dumps({"Name": "x", "BIDSVersion": "1.10.1"}))
    (tmp_path / "project.json").write_text("{}")
    _write_pins(tmp_path, {"survey": "1.1.1"}, {})
    (tmp_path / "task-x_survey.json").write_text(json.dumps({"Metadata": {"SchemaVersion": declared}}))
    folder = tmp_path / "sub-01" / "survey"
    folder.mkdir(parents=True)
    (folder / "sub-01_task-x_survey.tsv").write_text("q1\n1\n")

    issues, _stats = validate_dataset(str(tmp_path), run_bids=False)

    (message,) = [str(i[1]) for i in issues if "Schema version mismatch" in str(i[1])]
    return message


def test_the_version_warning_names_the_projects_pin_and_the_update_command(tmp_path):
    message = _version_warning(tmp_path, "2.1.7")

    assert "This project uses survey schema 1.1.1" in message
    assert "modality-version update" in message
    assert ".." not in message.split("Consider upgrading metadata")[1][:3]
    assert infer_code_from_message(message) == "PRISM005"


@pytest.mark.parametrize(
    "prefix",
    ["sub-01_x.tsv line 5", "/My Study/sub-01/a.json schema error", "/My Study/dataset_description.json"],
)
def test_line_numbers_and_spaces_in_folder_names_still_group(tmp_path, prefix):
    assert list(_shown(("WARNING", f"{prefix}: bad"), tmp_path)["messages"]) == ["bad"]


def test_studio_does_not_shorten_the_project_path_inside_a_command():
    message = (
        "/Users/k/study/task-x.json: old. Run: "
        'python prism_tools.py modality-version update "/Users/k/study" survey'
    )
    shown = strip_temp_path_from_message(message, "/Users/k/study")
    assert shown.endswith('modality-version update "/Users/k/study" survey')
    assert not shown.startswith("/Users/k/")


@pytest.mark.parametrize("declared", ["abc", "9.0.0"])
def test_no_update_command_when_updating_would_not_remove_the_warning(tmp_path, declared):
    assert "modality-version" not in _version_warning(tmp_path, declared)
