"""Studio greys out the pages that write rawdata while a project's rawdata is closed.

Greying out is UI state only; what "closed" means is src.rawdata_state (the one rule for the CLI and Studio).
Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from src.web.rawdata_lock import LOCKED_ENDPOINTS, rawdata_lock_context  # noqa: E402

PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A"], "Keywords": ["k"]},
    "StudyDesign": {"Timepoints": "single"},
}
WRITER_PAGES = ["/converter", "/file-management", "/editor/"]


def _project(root, closed):
    data = dict(PROJECT)
    if closed:
        data["RawData"] = {"Status": "closed", "Version": 3}
    (root / "project.json").write_text(json.dumps(data), encoding="utf-8")
    return str(root)


# ---- the rule (no Flask) -------------------------------------------------------


def test_context_for_a_closed_project_on_a_writer_page(tmp_path):
    ctx = rawdata_lock_context(_project(tmp_path, True), "tools.converter")
    assert ctx == {"closed": True, "version": 3, "locked": True}


def test_closed_project_on_another_page_is_not_locked(tmp_path):
    ctx = rawdata_lock_context(_project(tmp_path, True), "tools.recipes")
    assert ctx["closed"] and not ctx["locked"]


def test_open_project_and_no_project_are_never_locked(tmp_path):
    assert not rawdata_lock_context(_project(tmp_path, False), "tools.converter")["locked"]
    assert not rawdata_lock_context(None, "tools.converter")["locked"]


def test_unreadable_project_json_does_not_break_pages(tmp_path):
    (tmp_path / "project.json").write_text("{not json", encoding="utf-8")
    assert not rawdata_lock_context(str(tmp_path), "tools.converter")["locked"]


# ---- the pages -----------------------------------------------------------------


@pytest.fixture(scope="module")
def studio():
    spec = importlib.util.spec_from_file_location("prism_studio_lock", ROOT / "app" / "prism-studio.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.app


def _get(studio, project, path):
    client = studio.test_client()
    with client.session_transaction() as s:
        s["_prism_startup_id"] = studio.config.get("PRISM_STARTUP_ID")  # else Studio drops the stale session
        s["current_project_path"] = project
        s["current_project_name"] = "Demo"
    return client.get(path)


def test_locked_endpoints_are_real_routes(studio):
    assert LOCKED_ENDPOINTS <= {r.endpoint for r in studio.url_map.iter_rules()}


@pytest.mark.parametrize("path", WRITER_PAGES)
def test_writer_pages_are_greyed_out_when_closed(studio, tmp_path, path):
    html = _get(studio, _project(tmp_path, True), path).get_data(as_text=True)
    assert 'id="rawdataLockBanner"' in html
    assert "Rawdata is closed" in html and "version 3" in html
    assert '<fieldset class="rawdata-locked" disabled>' in html


@pytest.mark.parametrize("path", WRITER_PAGES)
def test_writer_pages_are_normal_when_open(studio, tmp_path, path):
    html = _get(studio, _project(tmp_path, False), path).get_data(as_text=True)
    assert "rawdataLockBanner" not in html and "rawdata-locked" not in html


def test_the_rawdata_routes_are_registered(studio):
    rules = {r.rule for r in studio.url_map.iter_rules()}
    assert {"/api/rawdata", "/api/rawdata/close", "/api/rawdata/reopen"} <= rules


def test_projects_page_carries_the_rawdata_card(studio, tmp_path):
    html = _get(studio, _project(tmp_path, False), "/projects").get_data(as_text=True)
    for element in ("rawdataCard", "rawdataMissingSummary", "rawdataNoMissingData", "rawdataRefresh",
                    "rawdataDeviations", "rawdataNoDeviations", "rawdataClose", "rawdataReopen"):
        assert f'id="{element}"' in html
    assert 'id="rawdataExclusions"' not in html  # dropouts are entered once, in Missing Files


def test_other_pages_stay_usable_when_closed(studio, tmp_path):
    html = _get(studio, _project(tmp_path, True), "/projects").get_data(as_text=True)
    assert "rawdata-locked" not in html
