"""A project validates with the versions pinned in project.json; only the user switches them."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.modality_versions as mv
import src.spec_fetch as spec_fetch
from src.cli.commands import modality_version as cmds
from src.runner import _load_schemas, validate_dataset
from src.schema_manager import DEFAULT_SCHEMA_DIR
from src.specification import load_specification
from test_spec_fetch import fake_release  # noqa: F401 - fixture

SHIPPED = mv.current_version("survey", DEFAULT_SCHEMA_DIR)
SHIPPED_TAG = spec_fetch.shipped_tag()


@pytest.fixture
def fetched(fake_release):  # noqa: F811
    """The cache holds v9.0.0: survey schema 9.9.9 and one term Studio does not ship."""
    fake_release()
    spec_fetch.fetch_release("v9.0.0")


def _project(tmp_path, **pins):
    (tmp_path / "dataset_description.json").write_text(json.dumps({"Name": "x", "BIDSVersion": "1.10.1"}))
    (tmp_path / "project.json").write_text(json.dumps(pins))
    folder = tmp_path / "sub-01" / "survey"
    folder.mkdir(parents=True)
    (folder / "sub-01_task-x_survey.tsv").write_text("q1\n1\n")
    return tmp_path


def _read(project):
    return json.loads((project / "project.json").read_text(encoding="utf-8"))


def _new_term(project):
    return "new-term" in load_specification(project_root=project).terms["biometrics"]


def test_project_versions_lists_what_the_project_uses_and_the_terms(tmp_path, fetched):
    project = _project(tmp_path, SchemaVersions={"survey": SHIPPED})

    rows = {row["name"]: row for row in mv.project_versions(project)}

    assert sorted(rows) == ["survey", "terms"]  # no physio: the project has no physio data, template or pin
    assert rows["survey"] == {
        "name": "survey", "selected": SHIPPED, "newest": "9.9.9", "newer": True, "pinned": True,
        "versions": mv.available_versions("survey"),
    }
    # not pinned yet: what validation uses, the newest
    assert (rows["terms"]["selected"], rows["terms"]["pinned"], rows["terms"]["newer"]) == ("v9.0.0", False, False)


def test_pinned_project_keeps_its_terms_and_schema_after_a_fetch(tmp_path, fetched):
    project = _project(tmp_path, SchemaVersions={"survey": SHIPPED}, TermsVersion=SHIPPED_TAG)

    assert not _new_term(project)
    schemas, sources = _load_schemas(str(project), None, None)
    assert schemas["survey"]["_validator_info"]["schema_version"] == SHIPPED
    assert sources["survey"] == "project.json"


def test_an_unpinned_project_gets_the_newest(tmp_path, fetched):
    project = _project(tmp_path)

    assert _new_term(project)
    assert _load_schemas(str(project), None, None)[0]["survey"]["version"] == "9.9.9"


def test_dataset_without_project_json_uses_shipped_versions(tmp_path, fetched):
    assert _load_schemas(str(tmp_path), None, None)[0]["survey"]["version"] == SHIPPED
    assert not _new_term(tmp_path)


def test_writers_keep_the_shipped_survey_version(fetched):
    assert mv.current_survey_schema_version() == SHIPPED


def test_the_template_editor_reads_the_projects_versions(tmp_path, fetched):
    project = _project(tmp_path, SchemaVersions={"survey": "9.9.9"})

    assert mv.load_schema_for_project("survey", project, DEFAULT_SCHEMA_DIR)["version"] == "9.9.9"
    assert mv.load_schema_for_project("survey", None, DEFAULT_SCHEMA_DIR)["version"] == SHIPPED


@pytest.mark.parametrize("pin", ["../..", "v8.8.8"])
def test_a_bad_or_missing_terms_pin_warns_and_uses_shipped(tmp_path, fetched, pin):
    project = _project(tmp_path, TermsVersion=pin)

    assert not _new_term(project)
    issues, _ = validate_dataset(str(project), run_bids=False)
    assert [i for i in issues if i[0] == "WARNING" and "TermsVersion" in i[1]]


def test_an_unavailable_schema_pin_warns_and_validates_with_shipped(tmp_path):
    project = _project(tmp_path, SchemaVersions={"survey": "7.7.7"})

    issues, stats = validate_dataset(str(project), run_bids=False)

    assert [i for i in issues if i[0] == "WARNING" and "7.7.7" in i[1]]
    assert not [i for i in issues if "Schema version problem" in i[1]]


def test_a_pinned_release_that_is_not_cached_is_fetched(tmp_path, monkeypatch, fake_release):  # noqa: F811
    fake_release()
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")
    monkeypatch.setattr(spec_fetch, "list_tags", lambda **_: [])
    project = _project(tmp_path, TermsVersion="v9.0.0")

    issues, _ = validate_dataset(str(project), run_bids=False)

    assert "v9.0.0" in spec_fetch.available_tags()
    assert not [i for i in issues if "TermsVersion" in i[1]]


def test_opening_a_project_leaves_the_terms_unpinned(tmp_path, fetched):
    project = _project(tmp_path)

    assert "TermsVersion" not in mv.pin_unpinned_in_use(project)["notice"]
    assert "TermsVersion" not in _read(project)
    assert _new_term(project)  # the newest terms are what an unpinned project reads


def test_set_switches_down_and_up(tmp_path, fetched, capsys):
    project = _project(tmp_path, SchemaVersions={"survey": "9.9.9"}, TermsVersion="v9.0.0")
    args = lambda name, version: SimpleNamespace(project=str(project), name=name, version=version, json=False)

    cmds.cmd_modality_version_set(args("survey", SHIPPED))
    cmds.cmd_modality_version_set(args("terms", SHIPPED_TAG))
    assert _read(project)["SchemaVersions"]["survey"] == SHIPPED
    assert _read(project)["TermsVersion"] == SHIPPED_TAG

    cmds.cmd_modality_version_set(args("survey", "9.9.9"))
    cmds.cmd_modality_version_set(args("terms", "v9.0.0"))
    assert _read(project)["SchemaVersions"]["survey"] == "9.9.9"
    assert _read(project)["TermsVersion"] == "v9.0.0"

    cmds.cmd_modality_version_set(args("terms", "latest"))  # back to following the specification
    assert "TermsVersion" not in _read(project)


@pytest.mark.parametrize("name,version", [("survey", "7.7.7"), ("terms", "v8.8.8")])
def test_set_refuses_an_unavailable_version_and_lists_the_available(tmp_path, fetched, name, version):
    project = _project(tmp_path)
    before = (project / "project.json").read_bytes()

    with pytest.raises(mv.ModalityVersionError, match="available: "):
        mv.set_version(project, name, version)

    assert (project / "project.json").read_bytes() == before


def test_a_newer_schema_gives_one_note_until_kept_and_newer_terms_none(tmp_path, fetched):
    project = _project(tmp_path, SchemaVersions={"survey": SHIPPED}, TermsVersion=SHIPPED_TAG)

    issues, _ = validate_dataset(str(project), run_bids=False)
    (note,) = [i[1] for i in issues if "modality-version" in i[1] and "available" in i[1]]
    assert "survey 9.9.9" in note and "terms" not in note
    (pinned,) = [i[1] for i in issues if "terms latest" in i[1]]  # a pinned project is told how to follow again
    assert SHIPPED_TAG in pinned

    mv.freeze_modality(project, "survey")
    assert mv.pending_updates(project) == []

    (tmp_path / "newest").mkdir()
    assert mv.terms_pin_note(_project(tmp_path / "newest", TermsVersion="v9.0.0")) == []  # nothing newer to miss


def test_an_overridden_unavailable_pin_is_not_reported_as_replaced(tmp_path):
    project = _project(tmp_path, SchemaVersions={"survey": "7.7.7"})

    issues, _ = validate_dataset(str(project), run_bids=False, modality_versions={"survey": SHIPPED})

    assert not [i for i in issues if "is used" in i[1] and "7.7.7" in i[1]]


def test_the_validate_page_summary_shows_the_versions_validation_uses(tmp_path, fetched):
    project = _project(tmp_path, SchemaVersions={"survey": SHIPPED})

    (row,) = mv.project_schema_summary(project, DEFAULT_SCHEMA_DIR)["schemas"]  # what the page passes

    assert row["newer"] == "9.9.9"


def test_an_import_pins_the_version_its_writers_wrote(tmp_path, fetched):
    project = _project(tmp_path)

    mv.pin_after_import(project)

    assert _read(project)["SchemaVersions"] == {"survey": SHIPPED}


@pytest.mark.parametrize("use", [
    lambda project: mv.load_schema_for_project("survey", project, DEFAULT_SCHEMA_DIR),  # template editor, save
    lambda project: _new_term(project),  # an importer's terms
], ids=["schema", "terms"])
def test_a_pinned_release_is_fetched_outside_validation_too(tmp_path, monkeypatch, fake_release, use):  # noqa: F811
    fake_release()
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")
    project = _project(tmp_path, SchemaVersions={"survey": "9.9.9"}, TermsVersion="v9.0.0")

    assert use(project)
    assert "v9.0.0" in spec_fetch.available_tags()


def test_a_failed_download_of_a_pin_is_not_repeated_at_once(monkeypatch):
    calls = []

    def offline(*_args, **_kwargs):
        calls.append(1)
        raise OSError("offline")

    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")
    monkeypatch.setattr(spec_fetch, "download", offline)

    spec_fetch.fetch_if_missing("v9.9.0")
    spec_fetch.fetch_if_missing("v9.9.0")

    assert len(calls) == 1


def test_list_versions_includes_the_downloaded_ones(fetched, capsys, monkeypatch):
    import runpy
    import sys

    monkeypatch.setenv("PRISM_SKIP_VENV_CHECK", "1")
    monkeypatch.setattr(sys, "argv", ["prism.py", "--list-versions"])
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "app" / "prism.py"), run_name="__main__")

    assert "9.9.9" in capsys.readouterr().out


def test_a_new_project_leaves_the_terms_unpinned(tmp_path, fetched):
    from src.project_manager import ProjectManager

    root = tmp_path / "study"
    result = ProjectManager().create_project(str(root), {"name": "study"})
    assert result["success"], result

    assert "TermsVersion" not in _read(root)


def test_cli_names_terms(tmp_path, fetched, capsys):
    cmds.cmd_modality_version_list(SimpleNamespace(name="terms", project=None, json=True))
    assert json.loads(capsys.readouterr().out)["versions"]["terms"] == [SHIPPED_TAG, "v9.0.0"]

    project = _project(tmp_path, TermsVersion=SHIPPED_TAG)
    cmds.cmd_modality_version_status(SimpleNamespace(project=str(project), json=True))
    assert json.loads(capsys.readouterr().out)["terms"] == SHIPPED_TAG
