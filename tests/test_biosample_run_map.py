"""Biosample runs go through code/mapping/runs.json."""

from src.biosample_import import import_biosample
from src.run_map import set_run_entries
from tests.test_biosample_import import _book, _project, _row

NAME = "sub-01/ses-1/biosample/sub-01_ses-1_biosample-hormones{run}_biosample.tsv"


def tsvs(res):
    return sorted(p for p in res.written if p.endswith(".tsv"))


def test_a_mapped_run_is_written_with_its_target(tmp_path):
    project = _project(tmp_path)
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    res = import_biosample(_book(tmp_path, [_row(run="vorher"), _row(run="nachher", value=3)]), project)
    assert res.errors == []
    assert tsvs(res) == [NAME.format(run="_run-post"), NAME.format(run="_run-pre")]


def test_no_run_writes_no_run_entity(tmp_path):
    res = import_biosample(_book(tmp_path, [_row()]), _project(tmp_path))
    assert tsvs(res) == [NAME.format(run="")]


def test_an_unmapped_run_stops_and_writes_nothing(tmp_path):
    project = _project(tmp_path)
    set_run_entries(project, {"vorher": "pre"})
    res = import_biosample(_book(tmp_path, [_row(run="zwischen")]), project)
    assert res.written == [] and any("row 2" in e and "'zwischen'" in e and "run-map set" in e for e in res.errors), res.errors
    assert not (project / "sub-01").exists()


def test_a_session_scope_applies_to_that_written_session_only(tmp_path):
    project = _project(tmp_path)
    set_run_entries(project, {"vorher": "pre"})
    set_run_entries(project, {"vorher": "baseline"}, session="2")
    res = import_biosample(_book(tmp_path, [_row(run="vorher"), _row(ses="T2", run="vorher")]), project)
    assert res.errors == []
    assert tsvs(res) == [
        NAME.format(run="_run-pre"),
        NAME.format(run="_run-baseline").replace("ses-1", "ses-2"),
    ]


def test_two_source_labels_for_one_run_stop(tmp_path):
    project = _project(tmp_path)
    set_run_entries(project, {"vorher": "pre", "messung1": "pre"})
    res = import_biosample(_book(tmp_path, [_row(run="vorher"), _row(run="messung1", value=3)]), project)
    assert res.written == [] and any("both become run-pre" in e for e in res.errors), res.errors


def test_a_run_scoped_code_map_uses_the_written_run(tmp_path):
    project = _project(tmp_path)
    set_run_entries(project, {"vorher": "pre", "nachher": "post"})
    maps = project / "code" / "mapping"
    maps.mkdir(parents=True, exist_ok=True)
    (maps / "biosample_code_map.tsv").write_text("code\tparticipant_id\nx7q\tsub-01\nAAA\tsub-01\n", encoding="utf-8")
    (maps / "biosample_run-post_code_map.tsv").write_text("code\tparticipant_id\nx7q\tsub-02\n", encoding="utf-8")
    res = import_biosample(_book(tmp_path, [_row(pid="x7q", run="vorher"), _row(pid="x7q", run="nachher")]), project)
    assert res.errors == []
    assert sorted(p.split("/")[0] for p in res.written if p.endswith(".tsv")) == ["sub-01", "sub-02"]
