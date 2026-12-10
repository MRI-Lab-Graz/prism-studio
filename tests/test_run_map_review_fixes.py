"""Fixes from the review of the run map branch."""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from src.batch_convert import _build_physio_base_name, batch_convert_folder, map_file_names  # noqa: E402
from src.converters.csv import process_dataframe  # noqa: E402
from src.mapping_dir import legacy_files  # noqa: E402
from src.run_map import ImportRuns, RunMapError, RunsNotMappedError, set_run_entries  # noqa: E402
from tests.test_biometrics_code_maps import convert, project  # noqa: E402,F401 - `project` is a fixture
from tests.test_raw_file_code_maps import world, write_map  # noqa: E402,F401 - `world` is a fixture

REPO = Path(__file__).resolve().parents[1]


def test_a_run_only_rename_is_not_a_code_map_participant(world):
    set_run_entries(world[0], {"vorher": "1"})
    of_maps = set()
    names, _ = map_file_names(
        [("sub-12345_ses-1_task-rest_run-vorher.edf", "physio")], world[0], session_rule=True, of_maps=of_maps
    )
    assert names == {0: "sub-12345_ses-1_task-rest_run-1.edf"} and of_maps == set()


def test_codes_that_differ_by_run_do_not_collide(world):
    set_run_entries(world[0], {"1": "1", "2": "2"})
    write_map(world[0], "eyetracking_run-1_code_map.tsv", ("AB", "sub-001"))
    write_map(world[0], "eyetracking_run-2_code_map.tsv", ("CD", "sub-001"))
    names, _ = map_file_names(
        [("sub-AB_ses-1_task-x_run-1.tsv", "eyetracking"), ("sub-CD_ses-1_task-x_run-2.tsv", "eyetracking")],
        world[0],
        session_rule=True,
    )
    assert len(names) == 2


@pytest.mark.parametrize("cell", ["run-2", "RUN-2", "2"])
def test_without_a_project_the_prefix_is_not_doubled(tmp_path, cell):
    assert ImportRuns(tmp_path).resolve(cell, "1") == "2"


def test_csv_checks_the_hinted_session_before_writing(tmp_path):
    out = tmp_path / "proj"
    out.mkdir()
    (out / "project.json").write_text(json.dumps({}), encoding="utf-8")
    set_run_entries(out, {"a": "1"}, session="1")
    schema = {"pss": {"I1": {"Description": "x"}, "I2": {"Description": "x", "SessionHint": "ses-3"}}}
    df = pd.DataFrame({"participant_id": ["001"], "run": ["a"], "I1": [1], "I2": [2]})
    with pytest.raises(RunsNotMappedError):
        process_dataframe(df, schema, str(out), str(tmp_path))
    assert not list(out.glob("sub-*")) and not (out / "participants.tsv").exists()


def test_a_script_in_code_is_not_a_legacy_map(tmp_path):
    (tmp_path / "code").mkdir()
    for name in ("make_code_map.py", "code_map_notes.md", "survey_code_map.tsv"):
        (tmp_path / "code" / name).write_text("x", encoding="utf-8")
    assert legacy_files(tmp_path) == ["code/survey_code_map.tsv"]


def test_a_measurement_named_run_is_not_the_run_column(project):
    library = next(p.parent for p in project.parent.rglob("biometrics-*.json"))
    (library / "biometrics-sprint.json").write_text(
        json.dumps({"Study": {"TaskName": "sprint"}, "run": {"Description": "running time"}}), encoding="utf-8"
    )
    out, _ = convert(project, "participant_id,session,run\nQQAA,pre,12.4\n")
    assert all("_run-" not in p.name for p in out.glob("sub-*/ses-*/biometrics/*.tsv"))


def test_the_error_names_a_command_that_runs():
    message = str(RunsNotMappedError(["a b"]))
    assert "--project <project>" in message and '--label "a b"' in message


def test_the_studio_cards_after_a_failed_load_and_a_migration():
    js = REPO / "app" / "static" / "js" / "modules" / "projects"
    run_card = (js / "run-map-card.js").read_text(encoding="utf-8")
    assert "render({});" in run_card and "show(false, body.error" in run_card
    assert "prism-mappings-moved" in run_card
    assert "prism-mappings-moved" in (js / "session-map-card.js").read_text(encoding="utf-8")
    html = (REPO / "app" / "templates" / "includes" / "projects" / "run_map_section.html").read_text(encoding="utf-8")
    assert html.index('id="mappingLegacyNotice"') < html.index('id="runMapBody"')


def test_physio_output_keeps_the_run():
    assert _build_physio_base_name("sub-1", "ses-1", "task-x", "ecg", "pre") == "sub-1_ses-1_task-x_run-pre_recording-ecg_physio"


def test_two_runs_of_one_physio_recording_are_two_files(world, make_edf):
    project_root, source, out = world
    set_run_entries(project_root, {"vorher": "pre", "nachher": "post"})
    for label in ("vorher", "nachher"):
        make_edf(source / f"sub-p1_ses-1_run-{label}_recording-ecg.edf", {"ECG": ([0.0] * 100, 100)})
    batch_convert_folder(source, out, project_root=project_root, modality_filter="physio")
    assert sorted(p.name for p in out.rglob("*.edf")) == [
        "sub-p1_ses-1_run-post_recording-ecg_physio.edf",
        "sub-p1_ses-1_run-pre_recording-ecg_physio.edf",
    ]


@pytest.mark.parametrize("name", ["survey_code_map.txt", "survey_code_map.xls", "survey_code_map.tsv.bak"])
def test_a_map_with_another_extension_still_stops(tmp_path, name):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / name).write_text("x", encoding="utf-8")
    assert legacy_files(tmp_path) == [f"code/{name}"]


def test_another_templates_item_does_not_hide_the_run_column(project):
    library = next(p.parent for p in project.parent.rglob("biometrics-*.json"))
    (library / "biometrics-sprint.json").write_text(
        json.dumps({"Study": {"TaskName": "sprint"}, "run": {"Description": "running time"}}), encoding="utf-8"
    )
    set_run_entries(project, {"1": "1", "2": "2"})
    out, _ = convert(project, "participant_id,session,run,grip_strength\nQQAA,pre,1,40\nQQAA,pre,2,41\n")
    assert len(list(out.glob("sub-*/ses-*/biometrics/*task-grip*.tsv"))) == 2


@pytest.mark.parametrize("cell", ["pre-1", "1.5", "-"])
def test_without_a_project_a_label_that_cannot_be_written_stops(tmp_path, cell):
    with pytest.raises(RunMapError, match="letters and digits"):
        ImportRuns(tmp_path).resolve(cell, "1")


def test_a_label_with_shell_characters_is_not_put_into_the_command():
    message = str(RunsNotMappedError(["$(x)"]))
    assert "--label <label>" in message and '--label "$(x)"' not in message


def test_the_migration_message_is_outside_the_collapsed_body():
    html = (REPO / "app" / "templates" / "includes" / "projects" / "run_map_section.html").read_text(encoding="utf-8")
    assert html.index('id="runMapFeedback"') < html.index('id="runMapBody"')


@pytest.mark.parametrize(
    "path,method",
    [("/api/run-map", "GET"), ("/api/run-map", "POST"), ("/api/run-map", "DELETE"),
     ("/api/mapping/status", "GET"), ("/api/mapping/migrate", "POST")],
)
def test_mapping_routes_are_open_for_an_unfinished_project_like_their_cli(path, method):
    from src.web.project_ready_guard import is_gate_exempt

    assert is_gate_exempt(path, method)
