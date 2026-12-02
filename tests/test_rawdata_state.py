"""Closing the rawdata of a project: gate, marker, reopen, writer guard.

Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

from src.rawdata_state import (  # noqa: E402
    RawDataClosedError,
    RawDataGateError,
    close_rawdata,
    rawdata_status,
    reopen_rawdata,
    require_rawdata_open,
)

PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A. Author"], "Keywords": ["stress"]},
    "StudyDesign": {"Type": "cross-sectional", "Timepoints": "single"},
}


def _ok(_root):
    return []


@pytest.fixture
def project(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps(PROJECT), encoding="utf-8")
    (tmp_path / "sub-001").mkdir()
    return tmp_path


def _marker(root):
    return json.loads((root / "project.json").read_text(encoding="utf-8"))["RawData"]


def _close(root, **kw):
    kw.setdefault("no_exclusions", True)
    kw.setdefault("no_deviations", True)
    kw.setdefault("validate", _ok)
    kw.setdefault("write_methods", False)
    return close_rawdata(root, **kw)


def test_status_is_open_without_marker(project):
    assert rawdata_status(project) == "open"


def test_state_of_open_closed_and_unreadable_projects(project):
    from src.rawdata_state import CATEGORIES, rawdata_state

    state = rawdata_state(project)
    assert state == {
        "closed": False, "version": 1, "exclusions": [], "deviations": "", "closed_at": "",
        "categories": list(CATEGORIES),
    }
    ex = [{"Participant": "sub-001", "Category": "dropout", "Reason": "left"}]
    _close(project, no_exclusions=False, exclusions=ex, no_deviations=False, deviations="Scanner upgrade")
    state = rawdata_state(project)
    assert state["closed"] and state["exclusions"] == ex and state["deviations"] == "Scanner upgrade"
    assert state["closed_at"]
    (project / "project.json").write_text("{not json", encoding="utf-8")
    assert rawdata_state(project)["closed"] is False


def test_close_writes_marker(project):
    _close(project)
    m = _marker(project)
    assert m["Status"] == "closed" and m["Version"] == 1
    assert m["Exclusions"] == [] and m["Deviations"] == ""
    assert m["ClosedAt"] and m["PrismVersion"]
    assert rawdata_status(project) == "closed"


def test_exclusions_must_be_declared(project):
    with pytest.raises(RawDataGateError) as exc:
        _close(project, no_exclusions=False)
    assert any("exclusion" in p.lower() for p in exc.value.problems)
    assert rawdata_status(project) == "open"


def test_deviations_must_be_declared(project):
    with pytest.raises(RawDataGateError) as exc:
        _close(project, no_deviations=False)
    assert any("deviation" in p.lower() for p in exc.value.problems)


def test_exclusion_entry_needs_reason_and_known_category(project):
    bad = [{"Participant": "sub-002", "Category": "dropout", "Reason": " "}]
    with pytest.raises(RawDataGateError):
        _close(project, no_exclusions=False, exclusions=bad)
    bad = [{"Participant": "sub-002", "Category": "nope", "Reason": "x"}]
    with pytest.raises(RawDataGateError):
        _close(project, no_exclusions=False, exclusions=bad)


def test_unknown_participant_is_a_warning_not_an_error(project):
    ex = [{"Participant": "sub-099", "Category": "dropout", "Reason": "left", "Session": "1"}]
    result = _close(project, no_exclusions=False, exclusions=ex)
    assert any("sub-099" in w for w in result.warnings)
    assert _marker(project)["Exclusions"] == ex  # session string kept exactly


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
    (tmp_path / "project.json").write_text(json.dumps(PROJECT), encoding="utf-8")
    with pytest.raises(RawDataGateError):
        _close(tmp_path)


def test_close_twice_is_idempotent(project):
    _close(project)
    before = (project / "project.json").read_text(encoding="utf-8")
    result = _close(project)
    assert result.already_closed
    assert (project / "project.json").read_text(encoding="utf-8") == before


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
