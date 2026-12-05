"""The RawData block of project.json: the schema knows it, and saving study metadata keeps it.

Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path

import jsonschema
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

import src.rawdata_state as rs  # noqa: E402

SCHEMA = json.loads((REPO / "app/schemas/stable/project.schema.json").read_text(encoding="utf-8"))
PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A. Author"], "Keywords": ["stress"]},
    "StudyDesign": {"Type": "cross-sectional", "Timepoints": "single"},
    "Metadata": {"SchemaVersion": "1.0.0"},
    "Sessions": [],
    "TaskDefinitions": {},
    "PRISM": {"Version": "1.0.0"},
}
MISSING_FILES = "sub-001 | ses-1 | survey | participant_withdrew | left\nsub-001 | | | excluded_quality |"


def _closed_project(root):
    (root / "sub-001").mkdir()
    (root / "project.json").write_text(
        json.dumps({**PROJECT, "MissingData": {"MissingFiles": MISSING_FILES}}), encoding="utf-8"
    )
    rs.close_rawdata(root, deviations="Scanner upgrade", validate=lambda r: [], write_methods=False)
    return json.loads((root / "project.json").read_text(encoding="utf-8"))


def _block_schema():
    return SCHEMA["properties"]["RawData"]


def test_a_real_closed_block_is_schema_valid(tmp_path):
    jsonschema.validate(_closed_project(tmp_path)["RawData"], _block_schema())


def test_a_reopened_block_is_schema_valid(tmp_path):
    _closed_project(tmp_path)
    rs.reopen_rawdata(tmp_path, reason="late participant")
    data = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    jsonschema.validate(data["RawData"], _block_schema())


def test_the_block_is_optional():
    assert "RawData" not in SCHEMA.get("required", [])


def test_the_copied_rows_keep_what_the_project_page_wrote(tmp_path):
    block = _closed_project(tmp_path)["RawData"]
    assert block["Exclusions"][0] == {
        "Participant": "sub-001", "Session": "ses-1", "Modality": "survey",
        "Category": "participant_withdrew", "Reason": "left",
    }
    assert block["Exclusions"][1] == {"Participant": "sub-001", "Category": "excluded_quality"}  # detail is optional


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b.update(Status="sealed"),
        lambda b: b.update(Version=0),
        lambda b: b["Exclusions"][0].pop("Participant"),
        lambda b: b["Exclusions"][0].pop("Category"),
        lambda b: b["Exclusions"][0].update(Foo="bar"),
        lambda b: b.update(Surprise=1),
    ],
)
def test_a_malformed_block_is_rejected(tmp_path, change):
    block = copy.deepcopy(_closed_project(tmp_path)["RawData"])
    change(block)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(block, _block_schema())


# ---- saving the project metadata keeps the marker ---------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["dataset", "cleanup-project-metadata", "--project", "{project}"],  # drops Sessions
        ["modality-version", "pin", "{project}", "survey"],  # adds the pin
    ],
)
def test_commands_that_edit_project_json_keep_the_marker(tmp_path, argv):
    from src.cli.entrypoint import main

    document = _closed_project(tmp_path)
    old = sys.argv
    sys.argv = ["prism_tools.py", *[a.format(project=tmp_path) for a in argv]]
    try:
        main()
    finally:
        sys.argv = old
    saved = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert saved != document, "the command must really have edited project.json, or this test proves nothing"
    assert saved["RawData"] == document["RawData"]
    assert saved["PRISM"] == document["PRISM"]


@pytest.fixture(scope="module")
def studio():
    spec = importlib.util.spec_from_file_location("prism_studio_save", REPO / "app" / "prism-studio.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.app


def test_saving_study_metadata_keeps_the_marker(studio, tmp_path):
    before = _closed_project(tmp_path)["RawData"]
    client = studio.test_client()
    with client.session_transaction() as s:
        s["_prism_startup_id"] = studio.config.get("PRISM_STARTUP_ID")
        s["current_project_path"] = str(tmp_path)
    response = client.post(
        "/api/projects/study-metadata",
        json={"project_path": str(tmp_path), "Basics": {**PROJECT["Basics"], "Name": "Renamed"}},
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    saved = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert saved["Basics"]["Name"] == "Renamed"
    assert saved["RawData"] == before
    assert saved["PRISM"] == PROJECT["PRISM"]
