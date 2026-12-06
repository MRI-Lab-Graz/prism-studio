"""Studio's rawdata card routes are thin adapters over src.rawdata_state; the CLI runs the same function.

The parity tests run `prism_tools rawdata ...` and the route on identical copies of a project and compare
what they write and say (a difference is a bug in one of the two paths).
Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import json
import shutil
import sys
from pathlib import Path

import pytest
from flask import Flask

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

import src.rawdata_state as rs  # noqa: E402
from src.web.blueprints.rawdata_blueprint import rawdata_bp  # noqa: E402

PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A. Author"], "Keywords": ["stress"]},
    "StudyDesign": {"Type": "cross-sectional", "Timepoints": "single"},
    "MissingData": {"MissingFiles": "sub-001 | ses-1 | survey | participant_withdrew | left early"},
}


@pytest.fixture(autouse=True)
def _quiet_validator(monkeypatch):
    monkeypatch.setattr(rs, "_default_validate", lambda root: [])


@pytest.fixture
def client(tmp_path):
    app = Flask(__name__)
    app.register_blueprint(rawdata_bp)
    root = tmp_path / "proj"
    (root / "sub-001").mkdir(parents=True)
    (root / "project.json").write_text(json.dumps(PROJECT), encoding="utf-8")
    return app.test_client(), root


def _marker(root):
    return json.loads((root / "project.json").read_text(encoding="utf-8")).get("RawData", {})


def _close(http, root, **body):
    return http.post("/api/rawdata/close", json={"project_path": str(root), **body})


def test_get_state_of_an_open_project(client):
    http, root = client
    body = http.get("/api/rawdata", query_string={"project_path": str(root)}).get_json()
    assert body["ok"] and body["closed"] is False and body["version"] == 1 and body["missing_files"] == 1


def test_close_refused_lists_every_problem(client):
    http, root = client
    resp = _close(http, root)
    body = resp.get_json()
    assert resp.status_code == 400 and not body["ok"]
    assert any("deviation" in p for p in body["problems"])
    assert _marker(root) == {}


def test_close_with_declarations_then_state_shows_it(client):
    http, root = client
    resp = _close(http, root, deviations="Scanner upgrade")
    assert resp.status_code == 200 and resp.get_json()["ok"]
    state = http.get("/api/rawdata", query_string={"project_path": str(root)}).get_json()
    assert state["closed"] and state["deviations"] == "Scanner upgrade"
    assert state["exclusion_lines"] == ["sub-001 (session ses-1, survey): participant withdrew, left early"]


def test_explicit_none_closes_a_project_without_missing_files(client):
    http, root = client
    data = json.loads((root / "project.json").read_text(encoding="utf-8"))
    data.pop("MissingData")
    (root / "project.json").write_text(json.dumps(data), encoding="utf-8")
    assert _close(http, root, no_missing_data=True, no_deviations=True).status_code == 200
    assert _marker(root)["Exclusions"] == []


def test_warnings_need_confirmation(client, monkeypatch):
    http, root = client
    monkeypatch.setattr(rs, "_default_validate", lambda r: [("WARNING", "odd file")])
    resp = _close(http, root, no_deviations=True)
    assert resp.status_code == 400 and resp.get_json()["needs_confirmation"]
    assert _close(http, root, no_deviations=True, confirm_warnings=True).status_code == 200


def test_reopen(client):
    http, root = client
    _close(http, root, no_deviations=True)
    assert http.post("/api/rawdata/reopen", json={"project_path": str(root), "reason": " "}).status_code == 400
    resp = http.post("/api/rawdata/reopen", json={"project_path": str(root), "reason": "late participant"})
    assert resp.status_code == 200 and _marker(root)["Status"] == "open"


def test_no_project_is_a_400(client):
    http, _ = client
    assert http.get("/api/rawdata").status_code == 400
    assert http.post("/api/rawdata/close", json={}).status_code == 400


# ---- parity with the CLI -------------------------------------------------------


def _run_cli(argv):
    from src.cli.entrypoint import main

    old = sys.argv
    sys.argv = ["prism_tools.py", *argv]
    try:
        main()
    finally:
        sys.argv = old


def _twin(tmp_path, root):
    twin = tmp_path / "cli"
    shutil.copytree(root, twin)
    return twin


def _written(root):
    data = json.loads((root / "project.json").read_text(encoding="utf-8"))
    data.get("RawData", {}).pop("ClosedAt", None)  # the only value that depends on the moment
    methods = root / "code" / "methods.md"
    return data, methods.read_text(encoding="utf-8") if methods.is_file() else None


def test_close_writes_the_same_files_as_the_cli(client, tmp_path):
    http, studio_root = client
    cli_root = _twin(tmp_path, studio_root)
    _run_cli(["rawdata", "close", "--project", str(cli_root), "--deviations", "Scanner upgrade"])
    assert _close(http, studio_root, deviations="Scanner upgrade").status_code == 200
    studio_data, studio_methods = _written(studio_root)
    cli_data, cli_methods = _written(cli_root)
    assert studio_data == cli_data
    assert studio_methods is not None and studio_methods == cli_methods


def test_refusal_says_the_same_as_the_cli(client, tmp_path, capsys):
    http, studio_root = client
    cli_root = _twin(tmp_path, studio_root)
    with pytest.raises(SystemExit):
        _run_cli(["rawdata", "close", "--project", str(cli_root)])
    cli_problems = [
        line.strip()[2:] for line in capsys.readouterr().out.splitlines() if line.strip().startswith("- ")
    ]
    assert _close(http, studio_root).get_json()["problems"] == cli_problems


def test_success_message_and_warnings_are_the_clis(client, tmp_path, capsys):
    http, studio_root = client
    ghost = {"MissingFiles": "sub-099 | | | participant_withdrew | typo?"}
    data = json.loads((studio_root / "project.json").read_text(encoding="utf-8"))
    data["MissingData"] = ghost
    (studio_root / "project.json").write_text(json.dumps(data), encoding="utf-8")
    cli_root = _twin(tmp_path, studio_root)
    _run_cli(["rawdata", "close", "--project", str(cli_root), "--no-deviations"])
    captured = capsys.readouterr()
    body = _close(http, studio_root, no_deviations=True).get_json()
    assert captured.out.strip() == body["message"]
    assert [line.removeprefix("Warning: ") for line in captured.err.splitlines()] == body["warnings"]
    assert body["warnings"] == ["sub-099 is not in the dataset"]


def test_reopen_writes_the_same_as_the_cli(client, tmp_path):
    http, studio_root = client
    _close(http, studio_root, no_deviations=True)
    cli_root = _twin(tmp_path, studio_root)
    _run_cli(["rawdata", "reopen", "--project", str(cli_root), "--reason", "late participant"])
    http.post("/api/rawdata/reopen", json={"project_path": str(studio_root), "reason": "late participant"})
    strip = lambda root: _strip_times(_written(root)[0])  # noqa: E731
    assert strip(studio_root) == strip(cli_root)


def _strip_times(data):
    for entry in data.get("RawData", {}).get("ReopenLog", []):
        entry.pop("At", None)
    return data
