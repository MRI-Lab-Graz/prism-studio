"""Closing the rawdata of a project: gate, marker, reopen, writer guard.

The dropouts and missing data are the project page's Missing Files table (MissingData.MissingFiles);
closing declares them ("nothing is missing" is an answer) and keeps a copy in the marker.
Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

import src.rawdata_state as rs  # noqa: E402
from src.rawdata_state import (  # noqa: E402
    RawDataClosedError,
    RawDataGateError,
    close_rawdata,
    parse_missing_files,
    rawdata_status,
    reopen_rawdata,
    require_rawdata_open,
)

PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A. Author"], "Keywords": ["stress"]},
    "StudyDesign": {"Type": "cross-sectional", "Timepoints": "single"},
}
ROWS = "sub-001 | ses-1 | survey | participant_withdrew | left early\nsub-002 | | | excluded_quality | too noisy"


def _ok(_root):
    return []


def _write_project(root, missing_files=None):
    data = json.loads(json.dumps(PROJECT))
    if missing_files is not None:
        data["MissingData"] = {"MissingFiles": missing_files}
    (root / "project.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    _write_project(tmp_path)
    (tmp_path / "sub-001").mkdir()
    (tmp_path / "sub-002").mkdir()
    return tmp_path


def _marker(root):
    return json.loads((root / "project.json").read_text(encoding="utf-8"))["RawData"]


def _close(root, **kw):
    kw.setdefault("no_missing_data", True)
    kw.setdefault("no_deviations", True)
    kw.setdefault("validate", _ok)
    kw.setdefault("write_methods", False)
    return close_rawdata(root, **kw)


# ---- Missing Files rows --------------------------------------------------------------


def test_missing_files_rows_are_parsed_like_the_project_page_writes_them():
    assert parse_missing_files(ROWS) == [
        {"Participant": "sub-001", "Session": "ses-1", "Modality": "survey", "Category": "participant_withdrew", "Reason": "left early"},
        {"Participant": "sub-002", "Category": "excluded_quality", "Reason": "too noisy"},
    ]
    assert parse_missing_files("") == [] and parse_missing_files(None) == []
    assert parse_missing_files("\n  \n") == []


def test_a_detail_may_contain_the_separator_only_in_its_last_field():
    (row,) = parse_missing_files("sub-001 | | | other | a | b")
    assert row["Reason"] == "a | b"


# ---- the gate ------------------------------------------------------------------------


def test_status_is_open_without_marker(project):
    assert rawdata_status(project) == "open"


def test_close_writes_marker(project):
    _close(project)
    m = _marker(project)
    assert m["Status"] == "closed" and m["Version"] == 1
    assert m["Exclusions"] == [] and m["Deviations"] == ""
    assert m["ClosedAt"] and m["PrismVersion"]
    assert rawdata_status(project) == "closed"


def test_state_of_open_closed_and_unreadable_projects(project):
    state = rs.rawdata_state(project)
    assert state["closed"] is False and state["version"] == 1 and state["missing_files"] == 0
    _write_project(project, ROWS)
    _close(project, no_missing_data=False, deviations="Scanner upgrade")
    state = rs.rawdata_state(project)
    assert state["closed"] and state["deviations"] == "Scanner upgrade" and state["closed_at"]
    assert state["missing_files"] == 2 and len(state["exclusions"]) == 2
    assert state["exclusion_lines"][0] == "sub-001 (session ses-1, survey): participant withdrew, left early"
    (project / "project.json").write_text("{not json", encoding="utf-8")
    assert rs.rawdata_state(project)["closed"] is False


def test_missing_data_must_be_declared(project):
    with pytest.raises(RawDataGateError) as exc:
        _close(project, no_missing_data=False)
    assert any("Missing Files" in p for p in exc.value.problems)
    assert rawdata_status(project) == "open"


def test_filled_missing_files_declare_it_and_are_copied_into_the_marker(project):
    _write_project(project, ROWS)
    _close(project, no_missing_data=False)
    assert _marker(project)["Exclusions"] == parse_missing_files(ROWS)  # session kept as the exact string


def test_saying_nothing_is_missing_while_entries_exist_is_refused(project):
    _write_project(project, ROWS)
    with pytest.raises(RawDataGateError) as exc:
        _close(project, no_missing_data=True)
    assert any("2 entries" in p for p in exc.value.problems)


def test_a_row_without_a_subject_is_refused(project):
    _write_project(project, " | ses-1 | survey | other | x")
    with pytest.raises(RawDataGateError):
        _close(project, no_missing_data=False)


def test_a_row_without_a_reason_is_refused_so_the_marker_stays_schema_valid(project):
    _write_project(project, "sub-001 | ses-1 | survey")
    with pytest.raises(RawDataGateError) as exc:
        _close(project, no_missing_data=False)
    assert any("no reason" in p for p in exc.value.problems)


def test_deviations_must_be_declared(project):
    with pytest.raises(RawDataGateError) as exc:
        _close(project, no_deviations=False)
    assert any("deviation" in p.lower() for p in exc.value.problems)


def test_unknown_participant_is_a_warning_not_an_error(project):
    _write_project(project, "sub-099 | | | participant_withdrew | typo?")
    result = _close(project, no_missing_data=False)
    assert result.warnings == ["sub-099 is not in the dataset"]


def test_validator_errors_block_warnings_need_confirmation(project):
    with pytest.raises(RawDataGateError):
        _close(project, validate=lambda r: [("ERROR", "bad file")])
    with pytest.raises(RawDataGateError) as exc:
        _close(project, validate=lambda r: [("WARNING", "odd")])
    assert exc.value.needs_confirmation
    _close(project, validate=lambda r: [("WARNING", "odd")], confirm_warnings=True)
    assert rawdata_status(project) == "closed"


def test_required_project_metadata_blocks(project):
    (project / "project.json").write_text(json.dumps({"Basics": {"Name": "x"}}), encoding="utf-8")
    with pytest.raises(RawDataGateError):
        _close(project)


def test_needs_a_participant_with_data(tmp_path):
    _write_project(tmp_path)
    with pytest.raises(RawDataGateError):
        _close(tmp_path)


def test_close_twice_is_idempotent(project):
    _close(project)
    before = (project / "project.json").read_text(encoding="utf-8")
    result = _close(project)
    assert result.already_closed
    assert (project / "project.json").read_text(encoding="utf-8") == before


# ---- reopen and the guard ------------------------------------------------------------


def test_reopen_bumps_version_and_logs(project):
    _close(project)
    reopen_rawdata(project, reason="late participant")
    m = _marker(project)
    assert m["Status"] == "open" and m["Version"] == 2
    assert m["ReopenLog"][0]["Reason"] == "late participant"
    assert m["ReopenLog"][0]["FromVersion"] == 1


def test_reopen_needs_reason_and_closed_state(project):
    with pytest.raises(ValueError):
        reopen_rawdata(project, reason="x")  # not closed
    _close(project)
    with pytest.raises(ValueError):
        reopen_rawdata(project, reason="  ")


def test_closed_again_after_reopen_keeps_version(project):
    _close(project)
    reopen_rawdata(project, reason="r")
    _close(project)
    assert _marker(project)["Version"] == 2


def test_guard_refuses_writers_when_closed(project):
    require_rawdata_open(project)  # open: fine
    _close(project)
    with pytest.raises(RawDataClosedError) as exc:
        require_rawdata_open(project)
    assert "rawdata reopen" in str(exc.value)


def test_guard_ignores_folder_without_project_json(tmp_path):
    require_rawdata_open(tmp_path)


# ---- found in review of the Missing Files change -----------------------------------------


def test_only_a_row_for_the_whole_participant_takes_them_out_of_the_sample(project, tmp_path):
    (project / "sub-003").mkdir()
    _write_project(
        project,
        "sub-003 | ses-2 | eeg | excluded_quality | noisy\nsub-002 | | | participant_withdrew | left",
    )
    _close(project, write_methods=True, no_missing_data=False)
    text = (project / "code" / "methods.md").read_text(encoding="utf-8")
    assert "2 participants remain" in text  # sub-001 and sub-003; only sub-002 is out as a whole


def test_a_null_exclusions_value_does_not_crash_the_state(project):
    data = json.loads((project / "project.json").read_text(encoding="utf-8"))
    data["RawData"] = {"Status": "closed", "Version": 1, "Exclusions": None}
    (project / "project.json").write_text(json.dumps(data), encoding="utf-8")
    state = rs.rawdata_state(project)
    assert state["closed"] and state["exclusions"] == [] and state["exclusion_lines"] == []


def test_every_reason_that_excludes_is_offered_by_the_project_page():
    options = (REPO / "app/static/js/modules/projects/missing-files-row.js").read_text(encoding="utf-8")
    for code in rs.EXCLUDING_REASONS:
        assert f"value: '{code}'" in options, f"{code} is not a reason of the Missing Files table"


# ---- found in review -----------------------------------------------------------------


def test_the_real_validators_three_part_issues_are_understood(project, monkeypatch):
    import src.runner as runner

    monkeypatch.setattr(
        runner, "validate_dataset", lambda *a, **k: ([("WARNING", "odd file", "/p/x"), ("INFO", "fyi", "/p")], None)
    )
    assert rs._default_validate(project) == [("WARNING", "odd file"), ("INFO", "fyi")]


def test_closing_runs_the_real_validator_without_crashing(project, monkeypatch):
    monkeypatch.setattr(rs, "write_methods_summary", lambda root: None)
    try:
        close_rawdata(project, no_missing_data=True, no_deviations=True, confirm_warnings=True)
    except RawDataGateError:
        pass  # a refusal is fine; only a crash (an exception that is not a refusal) is the bug


def test_a_failing_methods_summary_leaves_the_project_open(project, monkeypatch):
    def boom(root):
        raise RuntimeError("no methods today")

    monkeypatch.setattr(rs, "_default_validate", lambda root: [])
    monkeypatch.setattr(rs, "write_methods_summary", boom)
    before = (project / "project.json").read_text(encoding="utf-8")
    with pytest.raises(RawDataGateError) as exc:
        close_rawdata(project, no_missing_data=True, no_deviations=True)
    assert "no methods today" in str(exc.value)
    assert (project / "project.json").read_text(encoding="utf-8") == before
    assert rawdata_status(project) == "open"


def test_a_hand_edited_marker_does_not_crash_status_or_methods(project):
    data = json.loads((project / "project.json").read_text(encoding="utf-8"))
    data["RawData"] = {"Status": "closed", "Version": 1, "Exclusions": [{"Participant": "sub-001"}]}
    (project / "project.json").write_text(json.dumps(data), encoding="utf-8")
    assert rs.rawdata_state(project)["closed"]
    rs.write_methods_summary(project)  # must not raise KeyError


def test_an_unreadable_project_json_does_not_crash_the_guard(tmp_path):
    (tmp_path / "project.json").write_text("{not json", encoding="utf-8")
    require_rawdata_open(tmp_path)  # unreadable counts as open, like rawdata_state


def test_a_later_dropout_keeps_the_earlier_sessions_in_the_sample(project):
    for session in ("sub-001/ses-1", "sub-001/ses-2", "sub-002/ses-1"):
        (project / session).mkdir()
    _write_project(
        project,
        "sub-001 | ses-2 | | participant_withdrew\nsub-002 | ses-1 | | excluded_quality",
    )
    _close(project, write_methods=True, no_missing_data=False)
    text = (project / "code" / "methods.md").read_text(encoding="utf-8")
    assert "1 participants remain" in text  # sub-001 has ses-1; all of sub-002 is from the excluded session on


def test_an_excluded_participant_is_out_when_the_session_order_is_unknown(project):
    for session in ("sub-001/ses-pre", "sub-001/ses-post", "sub-002/ses-pre", "sub-002/ses-post"):
        (project / session).mkdir()
    # excluded data stays, so ses-post may be later; a withdrawn participant's other data is from before
    _write_project(
        project,
        "sub-001 | ses-pre | | excluded_criteria\nsub-002 | ses-post | | participant_withdrew",
    )
    _close(project, write_methods=True, no_missing_data=False)
    text = (project / "code" / "methods.md").read_text(encoding="utf-8")
    assert "1 participants remain" in text
