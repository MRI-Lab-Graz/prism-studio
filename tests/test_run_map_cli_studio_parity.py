"""`run-map` / `mapping migrate` and Studio's /api/run-map, /api/mapping/* write the same files and answer the same."""

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from src.cli.commands.mapping import cmd_mapping_migrate  # noqa: E402
from src.cli.commands.run_map import cmd_run_map_set, cmd_run_map_show, cmd_run_map_unset  # noqa: E402
from src.web.blueprints.run_map_blueprint import run_map_bp  # noqa: E402
from tests.test_cli_studio_parity_survey import _tree  # noqa: E402


@pytest.fixture
def setup(tmp_path):
    cli = tmp_path / "cli"
    (cli / "code").mkdir(parents=True)
    (cli / "project.json").write_text("{}", encoding="utf-8")
    studio = tmp_path / "studio"
    shutil.copytree(cli, studio)
    app = Flask(__name__)
    app.register_blueprint(run_map_bp)
    return cli, studio, app.test_client()


def _cli(fn, cli, **kw):
    fn(SimpleNamespace(**{"project": str(cli), "session": None, **kw}))


def test_set_and_scoped_set_write_the_same_file(setup):
    cli, studio, http = setup
    _cli(cmd_run_map_set, cli, label="vorher", target="pre")
    _cli(cmd_run_map_set, cli, label="vorher", target="baseline", session="3")
    assert http.post("/api/run-map", json={"project_path": str(studio), "entries": {"vorher": "pre"}}).status_code == 200
    resp = http.post("/api/run-map", json={"project_path": str(studio), "entries": {"vorher": "baseline"}, "session": "3"})
    assert resp.get_json() == {"ok": True, "map": {"*": {"vorher": "pre"}, "ses-3": {"vorher": "baseline"}}}
    assert _tree(cli) == _tree(studio)
    assert "code/mapping/runs.json" in _tree(studio)


def test_show_returns_what_the_cli_prints(setup, capsys):
    cli, _, http = setup
    _cli(cmd_run_map_set, cli, label="vorher", target="pre")
    capsys.readouterr()
    _cli(cmd_run_map_show, cli, json=True)
    expected = json.loads(capsys.readouterr().out)
    assert http.get("/api/run-map", query_string={"project_path": str(cli)}).get_json() == {"ok": True, **expected}  # same project: a read


def test_unset_removes_the_same_entry(setup):
    cli, studio, http = setup
    for root in (cli,):
        _cli(cmd_run_map_set, root, label="a", target="x")
        _cli(cmd_run_map_set, root, label="b", target="y")
    http.post("/api/run-map", json={"project_path": str(studio), "entries": {"a": "x", "b": "y"}})
    _cli(cmd_run_map_unset, cli, label="a")
    resp = http.delete("/api/run-map", json={"project_path": str(studio), "labels": ["a"]})
    assert resp.status_code == 200
    assert _tree(cli) == _tree(studio)


def test_a_bad_target_is_400_and_writes_nothing(setup):
    _, studio, http = setup
    resp = http.post("/api/run-map", json={"project_path": str(studio), "entries": {"a": "run-1"}})
    assert resp.status_code == 400 and "letters and digits" in resp.get_json()["error"]
    assert "code/mapping/runs.json" not in _tree(studio)


def test_no_project_is_400(setup, tmp_path):
    _, _, http = setup
    assert http.post("/api/run-map", json={"project_path": str(tmp_path / "nope"), "entries": {"a": "x"}}).status_code == 400


def test_migrate_moves_the_same_files(setup):
    cli, studio, http = setup
    for root in (cli, studio):
        (root / "code" / "session_map.json").write_text('{"eins": "1"}', encoding="utf-8")
        (root / "code" / "survey_code_map.tsv").write_text("code\tparticipant_id\nA\tsub-001\n", encoding="utf-8")
    status = http.get("/api/mapping/status", query_string={"project_path": str(studio)}).get_json()
    assert status == {"ok": True, "legacy": ["code/session_map.json", "code/survey_code_map.tsv"]}
    _cli(cmd_mapping_migrate, cli)
    resp = http.post("/api/mapping/migrate", json={"project_path": str(studio)})
    assert resp.get_json()["moved"] == [
        "moved code/session_map.json -> code/mapping/sessions.json",
        "moved code/survey_code_map.tsv -> code/mapping/survey_code_map.tsv",
    ]
    assert _tree(cli) == _tree(studio)


def test_migrate_conflict_is_400(setup):
    _, studio, http = setup
    (studio / "code" / "mapping").mkdir()
    for p in (studio / "code" / "session_map.json", studio / "code" / "mapping" / "sessions.json"):
        p.write_text("{}", encoding="utf-8")
    resp = http.post("/api/mapping/migrate", json={"project_path": str(studio)})
    assert resp.status_code == 400 and "already exist" in resp.get_json()["error"]
