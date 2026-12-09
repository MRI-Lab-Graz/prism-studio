"""Environment import: --run is a source run label, mapped by code/mapping/runs.json."""

import json

import pytest

from src.run_map import RunsNotMappedError, set_run_entries
from tests.test_environment_code_maps import GENERAL, _run, folders


def files(project):
    return sorted(p.relative_to(project).as_posix() for p in project.glob("sub-*/ses-*/environment/*.tsv"))


def with_runs(entries, session=None):
    def prepare(tmp_path):
        project = tmp_path / "p"
        project.mkdir(exist_ok=True)
        set_run_entries(project, entries, session=session)
    return prepare


def test_a_run_is_written_before_the_recording(tmp_path, monkeypatch):
    with_runs({"vorher": "pre"})(tmp_path)
    project, _ = _run(tmp_path, monkeypatch, [("p1", "pre")], {}, run="vorher")
    assert files(project) == ["sub-p1/ses-1/environment/sub-p1_ses-1_run-pre_recording-weather_environment.tsv"]


def test_no_run_changes_nothing(tmp_path, monkeypatch):
    project, _ = _run(tmp_path, monkeypatch, [("p1", "pre")], {})
    assert files(project) == ["sub-p1/ses-1/environment/sub-p1_ses-1_recording-weather_environment.tsv"]


def test_an_unmapped_run_stops_before_any_request_or_file(tmp_path, monkeypatch):
    with_runs({"vorher": "pre"})(tmp_path)
    with pytest.raises(RunsNotMappedError):
        _run(tmp_path, monkeypatch, [("p1", "pre")], {}, run="zwischen")
    assert not list((tmp_path / "p").glob("sub-*"))


def test_the_session_scope_picks_the_run_name(tmp_path, monkeypatch):
    with_runs({"vorher": "pre"})(tmp_path)
    set_run_entries(tmp_path / "p", {"vorher": "baseline"}, session="2")
    project, _ = _run(tmp_path, monkeypatch, [("p1", "pre"), ("p1", "post")], {}, run="vorher")
    assert [f.split("_")[2] for f in files(project)] == ["run-pre", "run-baseline"]


def test_a_run_scoped_code_map_uses_the_written_run(tmp_path, monkeypatch):
    with_runs({"vorher": "pre"})(tmp_path)
    maps = {**GENERAL, "environment_run-pre_code_map.tsv": [("QQAA", "sub-002")]}
    project, _ = _run(tmp_path, monkeypatch, [("qqaa", "pre")], maps, run="vorher")
    assert folders(project) == ["sub-002/ses-1"]
