"""CLI: rawdata close / reopen / methods / status (thin adapters over src.rawdata_state)."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A. Author"], "Keywords": ["stress"]},
    "StudyDesign": {"Type": "cross-sectional", "Timepoints": "single"},
}
ROWS = "sub-001 | ses-1 | survey | participant_withdrew | asked to leave"


def _run_cli(argv):
    from src.cli.entrypoint import main

    old = sys.argv
    sys.argv = ["prism_tools.py", *argv]
    try:
        main()
    finally:
        sys.argv = old


@pytest.fixture
def project(tmp_path, monkeypatch):
    import src.rawdata_state as rs

    monkeypatch.setattr(rs, "_default_validate", lambda root: [])
    (tmp_path / "project.json").write_text(json.dumps(PROJECT), encoding="utf-8")
    (tmp_path / "sub-001").mkdir()
    return tmp_path


def _with_missing_files(root, rows=ROWS):
    data = json.loads((root / "project.json").read_text(encoding="utf-8"))
    data["MissingData"] = {"MissingFiles": rows}
    (root / "project.json").write_text(json.dumps(data), encoding="utf-8")


def _marker(root):
    return json.loads((root / "project.json").read_text(encoding="utf-8"))["RawData"]


def _close(root, *extra):
    _run_cli(["rawdata", "close", "--project", str(root), *extra])


def test_close_with_explicit_nones(project):
    _close(project, "--no-missing-data", "--no-deviations")
    m = _marker(project)
    assert m["Status"] == "closed" and m["Exclusions"] == [] and m["Deviations"] == ""


def test_close_refused_without_declarations(project, capsys):
    with pytest.raises(SystemExit) as exc:
        _close(project)
    assert exc.value.code == 2
    out = capsys.readouterr().out
    assert "Missing Files" in out and "deviations" in out
    assert "RawData" not in json.loads((project / "project.json").read_text(encoding="utf-8"))


def test_missing_files_of_the_project_page_are_the_declaration(project):
    _with_missing_files(project)
    _close(project, "--deviations", "Scanner upgrade")
    m = _marker(project)
    assert m["Exclusions"] == [
        {"Participant": "sub-001", "Session": "ses-1", "Modality": "survey", "Category": "participant_withdrew", "Reason": "asked to leave"}
    ]
    assert m["Deviations"] == "Scanner upgrade"


def test_the_old_exclusion_option_is_gone(project):
    with pytest.raises(SystemExit):
        _close(project, "--exclusion", "sub-001:dropout:left", "--no-deviations")


def test_warnings_need_yes(project, monkeypatch, capsys):
    import src.rawdata_state as rs

    monkeypatch.setattr(rs, "_default_validate", lambda root: [("WARNING", "odd file")])
    with pytest.raises(SystemExit):
        _close(project, "--no-missing-data", "--no-deviations")
    assert "odd file" in capsys.readouterr().out
    _close(project, "--no-missing-data", "--no-deviations", "--yes")
    assert _marker(project)["Status"] == "closed"


def test_close_writes_generated_methods(project):
    _with_missing_files(project)
    _close(project, "--no-deviations")
    text = (project / "code" / "methods.md").read_text(encoding="utf-8")
    assert "generated" in text.lower()
    assert "asked to leave" in text


def test_methods_regenerates(project):
    _close(project, "--no-missing-data", "--no-deviations")
    (project / "code" / "methods.md").unlink()
    _run_cli(["rawdata", "methods", "--project", str(project)])
    assert (project / "code" / "methods.md").is_file()


def test_status_prints_the_state_studio_shows(project, capsys):
    _run_cli(["rawdata", "status", "--project", str(project), "--json"])
    assert json.loads(capsys.readouterr().out)["closed"] is False
    _with_missing_files(project)
    _close(project, "--no-deviations")
    capsys.readouterr()
    _run_cli(["rawdata", "status", "--project", str(project), "--json"])
    state = json.loads(capsys.readouterr().out)
    assert state["closed"] is True and state["version"] == 1 and state["missing_files"] == 1
    assert state["exclusions"][0]["Participant"] == "sub-001"
    _run_cli(["rawdata", "status", "--project", str(project)])
    assert "closed" in capsys.readouterr().out.lower()


def test_reopen(project, capsys):
    _close(project, "--no-missing-data", "--no-deviations")
    _run_cli(["rawdata", "reopen", "--project", str(project), "--reason", "late participant"])
    assert _marker(project)["Status"] == "open"
    with pytest.raises(SystemExit) as exc:
        _run_cli(["rawdata", "reopen", "--project", str(project), "--reason", "again"])
    assert exc.value.code == 2
    assert "not closed" in capsys.readouterr().out
