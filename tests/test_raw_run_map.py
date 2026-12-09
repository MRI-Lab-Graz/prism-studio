"""Raw-file batch import: the run in a file name (run-vorher) is a source label, mapped by the run map."""

import pytest

from src.batch_convert import map_file_names
from src.code_maps import CodeMapError
from src.run_map import set_run_entries
from tests.test_raw_file_code_maps import data_files, run, world, write_map  # noqa: F401 - `world` is a fixture


def test_a_run_in_the_name_is_written_as_its_target(world):
    set_run_entries(world[0], {"vorher": "pre"})
    run(world, "sub-p1_ses-1_task-rest_run-vorher.tsv")
    assert data_files(world[2]) == ["sub-p1/ses-1/eyetracking/sub-p1_ses-1_task-rest_run-pre_eyetracking.tsv"]


def test_a_name_without_a_run_keeps_none(world):
    run(world, "sub-p1_ses-1_task-rest.tsv")
    assert data_files(world[2]) == ["sub-p1/ses-1/eyetracking/sub-p1_ses-1_task-rest_eyetracking.tsv"]


def test_an_unmapped_run_stops_and_writes_nothing(world):
    set_run_entries(world[0], {"vorher": "pre"})
    with pytest.raises(CodeMapError, match="'zwischen'"):
        run(world, "sub-p1_ses-1_task-rest_run-zwischen.tsv")
    assert data_files(world[2]) == []


def test_the_session_scope_applies_to_the_written_session(world):
    set_run_entries(world[0], {"vorher": "pre"})
    set_run_entries(world[0], {"vorher": "baseline"}, session="2")
    run(world, "sub-p1_ses-1_task-rest_run-vorher.tsv", "sub-p1_ses-2_task-rest_run-vorher.tsv")
    assert [f.rsplit("_", 2)[1] for f in data_files(world[2])] == ["run-pre", "run-baseline"]


def test_a_run_scoped_code_map_uses_the_written_run(world):
    set_run_entries(world[0], {"vorher": "pre"})
    write_map(world[0], "eyetracking_code_map.tsv", ("QQAA", "sub-001"))
    write_map(world[0], "eyetracking_run-pre_code_map.tsv", ("QQAA", "sub-002"))
    run(world, "sub-QQAA_ses-1_task-rest_run-vorher.tsv")
    assert data_files(world[2])[0].startswith("sub-002/")


def test_a_renamed_file_carries_its_written_run(world):
    write_map(world[0], "eyetracking_code_map.tsv", ("QQAA", "sub-001"))
    write_map(world[0], "eyetracking_run-pre_code_map.tsv", ("QQAA", "sub-002"))
    names, _ = map_file_names(
        [("sub-QQAA_ses-1_task-rest_run-pre_eyetracking.tsv", "eyetracking")], world[0], session_rule=False
    )
    assert names == {0: "sub-002_ses-1_task-rest_run-pre_eyetracking.tsv"}
