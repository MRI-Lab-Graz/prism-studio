"""Survey runs (run column or {item}_run-NN columns) are source labels, mapped by code/mapping/runs.json."""

import pytest

from src.run_map import RunsNotMappedError, set_run_entries
from tests.test_survey_code_maps import convert, project, write_map, written  # noqa: F401 - `project` is a fixture

COLUMN = "Code,session,run,PSS1\naaaa,pre,vorher,0\naaaa,pre,nachher,1\n"


def runs_in(project):
    return sorted(f.split("_")[-2] for f in written(project))


def test_a_run_column_is_mapped_in_the_file_name(project):
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    convert(project, COLUMN, run_column="run")
    assert runs_in(project) == ["run-post", "run-pre"]


def test_the_run_column_is_found_by_its_name(project):
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    convert(project, COLUMN)
    assert runs_in(project) == ["run-post", "run-pre"]


def test_run_suffix_columns_are_mapped(project):
    set_run_entries(project, {"1": "pre", "2": "post"})
    convert(project, "Code,session,PSS1_run-1,PSS1_run-2\naaaa,pre,0,1\n")
    assert runs_in(project) == ["run-post", "run-pre"]


def test_an_unmapped_run_stops_and_writes_nothing(project):
    set_run_entries(project, {"vorher": "pre"})
    with pytest.raises(RunsNotMappedError, match="'nachher'"):
        convert(project, COLUMN)
    assert written(project) == []


def test_no_run_writes_no_run_entity(project):
    convert(project)
    assert [f for f in written(project) if "_run-" in f] == [] and written(project)


def test_a_session_scope_applies_to_the_written_session(project):
    set_run_entries(project, {"vorher": "pre"})
    set_run_entries(project, {"vorher": "baseline"}, session="2")
    convert(project, "Code,session,run,PSS1\naaaa,pre,vorher,0\naaaa,post,vorher,1\n")
    assert runs_in(project) == ["run-baseline", "run-pre"]


def test_a_run_scoped_code_map_uses_the_written_run(project):
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    write_map(project, "survey_code_map.tsv", ("aaaa", "sub-001"))
    write_map(project, "survey_run-post_code_map.tsv", ("aaaa", "sub-002"))
    convert(project, COLUMN)
    assert sorted(p.name for p in project.glob("sub-*")) == ["sub-001", "sub-002"]
