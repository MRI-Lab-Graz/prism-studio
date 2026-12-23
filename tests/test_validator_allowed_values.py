"""Tests for DatasetValidator._check_allowed_values.

These lock in behavior after consolidating three independently-drifted
implementations of "resolve allowed values from a column definition" (see
CLAUDE.md's dual-tree note) onto one canonical function
(app/src/converters/survey_core.py::get_allowed_values). The validator used
to carry its own private copy of this logic; this file exists so a future
refactor can't silently regress it back to the weaker behavior that used to
live in the other two copies (e.g. returning None — and skipping the check
entirely — for a Levels column with non-numeric keys).
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "app", "src"))

from validator import DatasetValidator


def _issue_levels(issues):
    return [level for level, _ in issues]


class TestCheckAllowedValuesLevels:
    def test_numeric_levels_rejects_out_of_range_value(self):
        validator = DatasetValidator()
        col_def = {"Levels": {"0": "Never", "1": "Rarely", "2": "Often"}}
        issues = validator._check_allowed_values("5", "mood01", col_def, "sub-01_survey.tsv", 2)
        assert _issue_levels(issues) == ["ERROR"]
        assert "not in allowed values" in issues[0][1]

    def test_numeric_levels_accepts_in_range_value(self):
        validator = DatasetValidator()
        col_def = {"Levels": {"0": "Never", "1": "Rarely", "2": "Often"}}
        issues = validator._check_allowed_values("1", "mood01", col_def, "sub-01_survey.tsv", 2)
        assert issues == []

    def test_non_numeric_levels_still_enforced_not_skipped(self):
        # Regression guard: this column must not silently accept anything.
        # A prior, now-removed implementation returned None for non-numeric
        # Levels keys, which made _check_allowed_values treat the column as
        # unrestricted (`if not allowed: return []`) instead of validating it.
        validator = DatasetValidator()
        col_def = {"Levels": {"low": "Low risk", "high": "High risk"}}
        issues = validator._check_allowed_values("medium", "risk01", col_def, "sub-01_survey.tsv", 3)
        assert _issue_levels(issues) == ["ERROR"]
        assert "'low', 'high'" in issues[0][1]

    def test_non_numeric_levels_accepts_valid_value(self):
        validator = DatasetValidator()
        col_def = {"Levels": {"low": "Low risk", "high": "High risk"}}
        issues = validator._check_allowed_values("low", "risk01", col_def, "sub-01_survey.tsv", 3)
        assert issues == []

    def test_explicit_min_max_widens_allowed_range_beyond_level_keys(self):
        validator = DatasetValidator()
        col_def = {
            "Levels": {"0": "Not at all", "10": "Completely"},
            "MinValue": 0,
            "MaxValue": 10,
        }
        # 7 isn't a Levels key, but is within the declared MinValue/MaxValue range.
        issues = validator._check_allowed_values("7", "distress01", col_def, "sub-01_survey.tsv", 4)
        assert issues == []

    def test_numeric_normalization_accepts_float_form_of_int(self):
        validator = DatasetValidator()
        col_def = {"Levels": {"0": "Never", "1": "Rarely", "2": "Often"}}
        issues = validator._check_allowed_values("2.0", "mood01", col_def, "sub-01_survey.tsv", 2)
        assert issues == []

    def test_no_levels_or_allowed_values_skips_check(self):
        validator = DatasetValidator()
        col_def = {"Description": "free text field"}
        issues = validator._check_allowed_values("anything goes", "notes01", col_def, "sub-01_survey.tsv", 5)
        assert issues == []


def _dataset(tmp_path, rows="3\n"):
    survey = tmp_path / "sub-01" / "ses-1" / "survey"
    survey.mkdir(parents=True)
    (tmp_path / "dataset_description.json").write_text('{"Name": "N", "BIDSVersion": "1.10.0"}', encoding="utf-8")
    (tmp_path / "participants.tsv").write_text("participant_id\nsub-01\n", encoding="utf-8")
    (survey / "sub-01_ses-1_task-mood_survey.tsv").write_text("mood01\n" + rows, encoding="utf-8")
    (tmp_path / "task-mood_survey.json").write_text('{"mood01": {"Description": "d"}}', encoding="utf-8")
    return tmp_path


def _messages(root):
    from runner import validate_dataset

    return [(level, message) for level, message, *_ in validate_dataset(str(root), run_bids=False)[0]]


@pytest.mark.parametrize(
    ("relative", "content"),
    [
        ("project.json", "{ not json"),
        ("project.json", "[]"),
        ("code/mapping/sessions.json", "{ not json"),
        ("code/library/survey/survey-mood.json", "{ not json"),
    ],
)
def test_a_damaged_project_file_is_an_error_that_names_it(tmp_path, relative, content):
    root = _dataset(tmp_path)
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

    assert any(level == "ERROR" and relative in message for level, message in _messages(root))


def test_two_answer_rows_in_one_session_file_are_reported(tmp_path):
    root = _dataset(tmp_path, rows="3\n4\n")

    assert any("2 rows" in message for _, message in _messages(root))


def test_a_measurement_with_a_unit_that_is_not_a_number_is_reported():
    validator = DatasetValidator()

    for value, expected in (("abc", ["WARNING"]), ("41,3", ["WARNING"]), ("41.3", []), ("01:30", [])):
        issues = validator._check_data_type(value, "vo2max", {"Units": "ml"}, "f.tsv", 2)
        assert _issue_levels(issues) == expected, value


def test_a_date_unit_and_a_mac_resource_file_are_not_reported(tmp_path):
    assert DatasetValidator()._check_data_type("2024-03-01", "d", {"Units": "date"}, "f.tsv", 2) == []

    root = _dataset(tmp_path)
    (root / "code" / "library" / "survey").mkdir(parents=True)
    (root / "code" / "library" / "survey" / "._survey-mood.json").write_bytes(b"\x00\x05\x16\x07")

    assert not [m for _, m in _messages(root) if "cannot be read" in m]
