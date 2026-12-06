"""Studio refuses the routes that write rawdata while a project's rawdata is closed, like the CLI does.

Which routes write is not decided here: tests/route_cli_map.json names the CLI command behind each route, and
RAWDATA_WRITERS (app/src/cli/dispatch.py) lists the commands that change rawdata. The guard's list must be
exactly the routes whose command is a writer.
Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from flask import Flask, jsonify

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from src.cli.dispatch import RAWDATA_WRITERS  # noqa: E402
from src.web.rawdata_lock import RAWDATA_WRITER_ENDPOINTS, install_rawdata_guard  # noqa: E402

ROUTE_MAP = json.loads((ROOT / "tests/route_cli_map.json").read_text(encoding="utf-8"))
PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A"], "Keywords": ["k"]},
    "StudyDesign": {"Timepoints": "single"},
}
WRITER = "tools.api_file_management_delete"  # a real writer endpoint name


def _command_key(cli):
    parts = cli.split()
    return (parts[0], parts[1] if len(parts) > 1 else None)


def _project(root, closed):
    data = dict(PROJECT)
    if closed:
        data["RawData"] = {"Status": "closed", "Version": 2}
    root.mkdir(exist_ok=True)
    (root / "project.json").write_text(json.dumps(data), encoding="utf-8")
    return str(root)


# ---- which routes ------------------------------------------------------------------


def test_the_guarded_routes_are_exactly_the_routes_of_writer_commands():
    derived = {
        endpoint
        for endpoint, target in ROUTE_MAP.items()
        if target.startswith("cli: ") and _command_key(target[5:]) in RAWDATA_WRITERS
    }
    assert RAWDATA_WRITER_ENDPOINTS == derived, (
        "A Studio route runs a command that changes rawdata but is not guarded (or the reverse). "
        f"Missing: {sorted(derived - RAWDATA_WRITER_ENDPOINTS)}; extra: {sorted(RAWDATA_WRITER_ENDPOINTS - derived)}"
    )


# ---- the guard itself (a bare app) -------------------------------------------------


@pytest.fixture
def bare(tmp_path):
    app = Flask(__name__)
    app.secret_key = "t"
    install_rawdata_guard(app)

    def ok():
        return jsonify(ok=True)

    app.add_url_rule("/writer", endpoint=WRITER, view_func=ok, methods=["GET", "POST"])
    app.add_url_rule("/reader", endpoint="tools.api_fs_list", view_func=ok, methods=["GET", "POST"])
    return app.test_client(), tmp_path


def _session(client, path):
    with client.session_transaction() as s:
        s["current_project_path"] = path


def test_a_writer_route_is_refused_on_a_closed_project(bare):
    client, tmp = bare
    _session(client, _project(tmp / "p", closed=True))
    response = client.post("/writer", json={})
    body = response.get_json()
    assert response.status_code == 409
    assert body["code"] == "rawdata_closed" and body["success"] is False
    assert "rawdata reopen" in body["error"]


def test_a_writer_route_works_on_an_open_project_and_without_a_project(bare):
    client, tmp = bare
    assert client.post("/writer", json={}).status_code == 200
    _session(client, _project(tmp / "p", closed=False))
    assert client.post("/writer", json={}).status_code == 200


def test_other_routes_and_reads_stay_open_on_a_closed_project(bare):
    client, tmp = bare
    _session(client, _project(tmp / "p", closed=True))
    assert client.post("/reader", json={}).status_code == 200
    assert client.get("/writer").status_code == 200  # reading never writes


def test_an_explicit_project_path_is_the_target_not_the_session_project(bare):
    client, tmp = bare
    closed = _project(tmp / "closed", closed=True)
    other = _project(tmp / "open", closed=False)
    _session(client, closed)
    assert client.post("/writer", json={"project_path": other}).status_code == 200
    _session(client, other)
    assert client.post("/writer", json={"project_path": closed}).status_code == 409
    assert client.post("/writer?project_path=" + closed).status_code == 409
    assert client.post("/writer", data={"project_path": closed}).status_code == 409  # form upload


@pytest.mark.parametrize("key", ["project_path", "dataset_path", "path", "file_path"])
def test_every_key_a_route_names_its_target_with_is_checked(bare, key):
    client, tmp = bare
    closed = _project(tmp / "closed", closed=True)
    other = _project(tmp / "open", closed=False)
    _session(client, other)  # the open project is open; the request names another one
    assert client.post("/writer", json={key: closed}).status_code == 409
    assert client.post("/writer", json={key: str(Path(closed) / "sub-001" / "x.tsv")}).status_code == 409  # inside it
    _session(client, closed)
    assert client.post("/writer", json={key: other}).status_code == 200


def test_every_named_target_is_checked_not_only_the_first(bare):
    client, tmp = bare
    closed = _project(tmp / "closed", closed=True)
    other = _project(tmp / "open", closed=False)
    assert client.post("/writer", json={"project_path": other, "path": closed}).status_code == 409


def test_a_malformed_target_is_ignored_not_a_crash(bare):
    client, tmp = bare
    _session(client, _project(tmp / "p", closed=True))
    for bad in (123, ["x"], {"a": 1}, "\0", ""):
        response = client.post("/writer", json={"project_path": bad})
        assert response.status_code == 409  # falls back to the open (closed) project; never a 500
    assert client.post("/writer?project_path=%00").status_code == 409


def test_a_nul_in_a_target_does_not_pass_where_resolving_it_does_not_raise(bare, monkeypatch):
    """Windows resolves such a path without an error: it then looked like a writable folder outside any project."""
    client, tmp = bare
    _session(client, _project(tmp / "p", closed=True))
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: self.absolute())
    assert client.post("/writer", json={"project_path": "\0"}).status_code == 409


def test_a_reopened_project_is_writable_again(bare):
    client, tmp = bare
    path = _project(tmp / "p", closed=True)
    _session(client, path)
    assert client.post("/writer", json={}).status_code == 409
    from src.rawdata_state import reopen_rawdata

    reopen_rawdata(path, reason="late participant")
    assert client.post("/writer", json={}).status_code == 200


# ---- the real app ------------------------------------------------------------------


@pytest.fixture(scope="module")
def studio():
    spec = importlib.util.spec_from_file_location("prism_studio_guard", ROOT / "app" / "prism-studio.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.app


def test_every_guarded_endpoint_is_a_real_route(studio):
    assert RAWDATA_WRITER_ENDPOINTS <= {r.endpoint for r in studio.url_map.iter_rules()}


def test_the_real_app_refuses_every_writer_route_on_a_closed_project(studio, tmp_path):
    project = _project(tmp_path / "p", closed=True)
    client = studio.test_client()
    with client.session_transaction() as s:
        s["_prism_startup_id"] = studio.config.get("PRISM_STARTUP_ID")  # else Studio drops the stale session
        s["current_project_path"] = project
    refused = {}
    for rule in studio.url_map.iter_rules():
        if rule.endpoint in RAWDATA_WRITER_ENDPOINTS and rule.methods & {"POST", "PUT", "PATCH", "DELETE"}:
            url = rule.rule
            for arg in rule.arguments:
                url = url.replace(f"<{arg}>", "x").replace(f"<path:{arg}>", "x").replace(f"<string:{arg}>", "x")
            method = "DELETE" if "DELETE" in rule.methods and "POST" not in rule.methods else "POST"
            response = client.open(url, method=method, json={})
            refused[rule.endpoint] = (response.status_code, (response.get_json(silent=True) or {}).get("code"))
    assert set(refused) == RAWDATA_WRITER_ENDPOINTS
    assert {e: r for e, r in refused.items() if r != (409, "rawdata_closed")} == {}


def test_the_real_app_still_lets_a_closed_project_be_reopened(studio, tmp_path):
    project = _project(tmp_path / "p", closed=True)
    client = studio.test_client()
    with client.session_transaction() as s:
        s["_prism_startup_id"] = studio.config.get("PRISM_STARTUP_ID")
        s["current_project_path"] = project
    response = client.post("/api/rawdata/reopen", json={"project_path": project, "reason": "late participant"})
    assert response.status_code == 200


def test_a_null_byte_target_is_ignored_where_resolve_accepts_it(bare, monkeypatch):
    """Windows' resolve() returns a path with a null byte as it is instead of raising (the nightly Windows failure)."""
    resolve = Path.resolve
    monkeypatch.setattr(
        Path, "resolve", lambda self, strict=False: self.absolute() if "\0" in str(self) else resolve(self, strict)
    )
    client, tmp = bare
    _session(client, _project(tmp / "p", closed=True))
    assert client.post("/writer", json={"project_path": "\0"}).status_code == 409
    assert client.post("/writer?project_path=%00").status_code == 409
