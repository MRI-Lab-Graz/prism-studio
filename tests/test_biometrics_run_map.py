"""Biometrics runs: an optional run column, mapped by code/mapping/runs.json."""

import pytest

from src.run_map import RunsNotMappedError, set_run_entries
from tests.test_biometrics_code_maps import convert, project, write_map  # noqa: F401 - `project` is a fixture

DATA = "participant_id,session,run,grip_strength,jump_height\nQQAA,pre,vorher,40,30\nQQAA,pre,nachher,41,31\n"


def files(out):
    return sorted(p.relative_to(out).as_posix() for p in out.glob("sub-*/ses-*/biometrics/*.tsv"))


def test_a_run_column_is_mapped_and_written_in_the_name(project):
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    out, result = convert(project, DATA)
    assert files(out) == [
        f"sub-QQAA/ses-1/biometrics/sub-QQAA_ses-1_task-{t}_run-{r}_biometrics.tsv"
        for t in ("grip", "jump")
        for r in ("post", "pre")
    ]
    assert "run" not in " ".join(result.unknown_columns)


def test_no_run_column_writes_no_run_entity(project):
    out, _ = convert(project)
    assert all("_run-" not in f for f in files(out)) and files(out)


def test_an_unmapped_run_stops_and_writes_nothing(project):
    set_run_entries(project, {"vorher": "pre"})
    with pytest.raises(RunsNotMappedError, match="'nachher'"):
        convert(project, DATA)
    assert not (project.parent / "staged" / "sub-QQAA").exists()


def test_the_run_column_can_be_named(project):
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    out, _ = convert(project, DATA.replace(",run,", ",Messung,"), run_column="Messung")
    assert len(files(out)) == 4


def test_a_run_scoped_code_map_uses_the_written_run(project):
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    write_map(project, "biometrics_code_map.tsv", ("QQAA", "sub-001"))
    write_map(project, "biometrics_run-post_code_map.tsv", ("QQAA", "sub-002"))
    out, _ = convert(project, DATA)
    assert sorted(p.name for p in out.glob("sub-*")) == ["sub-001", "sub-002"]
