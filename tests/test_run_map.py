"""code/mapping/runs.json: source run label -> written run label, project-wide ("*") or for one written session."""

import json

import pytest

from src.run_map import (
    RunMapError,
    RunsNotMappedError,
    check_run_collisions,
    load_run_map,
    remove_run_entries,
    run_target,
    set_run_entries,
)


def test_star_entry_applies_to_every_session(tmp_path):
    set_run_entries(tmp_path, {"vorher": "pre", "nachher": "post"})
    assert run_target(tmp_path, "vorher", "1") == "pre"
    assert run_target(tmp_path, "nachher", None) == "post"
    assert json.loads((tmp_path / "code" / "mapping" / "runs.json").read_text()) == {"*": {"vorher": "pre", "nachher": "post"}}


def test_session_entry_overrides_star_and_does_not_hide_the_rest(tmp_path):
    set_run_entries(tmp_path, {"vorher": "pre", "nachher": "post"})
    set_run_entries(tmp_path, {"vorher": "baseline", "messung2": "post"}, session="3")
    assert run_target(tmp_path, "vorher", "3") == "baseline"
    assert run_target(tmp_path, "nachher", "3") == "post"
    assert run_target(tmp_path, "messung2", "3") == "post"
    assert run_target(tmp_path, "vorher", "2") == "pre"
    assert load_run_map(tmp_path)["ses-3"] == {"vorher": "baseline", "messung2": "post"}


def test_a_session_only_label_is_unmapped_elsewhere(tmp_path):
    set_run_entries(tmp_path, {"messung2": "post"}, session="3")
    with pytest.raises(RunsNotMappedError):
        run_target(tmp_path, "messung2", "1")


def test_unmapped_label_names_the_label_and_the_fix(tmp_path):
    set_run_entries(tmp_path, {"vorher": "pre"})
    with pytest.raises(RunsNotMappedError, match=r"'zwischen'.*run-map set --project <project> --label "zwischen" --target"):
        run_target(tmp_path, "zwischen", "1")


def test_empty_label_means_no_run(tmp_path):
    assert run_target(tmp_path, "", "1") is None
    assert run_target(tmp_path, float("nan"), "1") is None


def test_labels_are_exact_strings(tmp_path):
    set_run_entries(tmp_path, {"1": "a", "01": "b"})
    assert (run_target(tmp_path, "1", None), run_target(tmp_path, "01", None), run_target(tmp_path, 1.0, None)) == ("a", "b", "a")


@pytest.mark.parametrize("target", ["run-1", "a b", ""])
def test_target_is_letters_and_digits(tmp_path, target):
    with pytest.raises(RunMapError, match="letters and digits"):
        set_run_entries(tmp_path, {"x": target})
    assert not (tmp_path / "code" / "mapping" / "runs.json").exists()


@pytest.mark.parametrize("session", ["ses-3", "", "a-b"])
def test_session_scope_is_a_plain_written_label(tmp_path, session):
    with pytest.raises(RunMapError, match="session"):
        set_run_entries(tmp_path, {"x": "a"}, session=session)


def test_a_bad_file_is_reported(tmp_path):
    (tmp_path / "code" / "mapping").mkdir(parents=True)
    path = tmp_path / "code" / "mapping" / "runs.json"
    for bad in ('{"vorher": "pre"}', '{"ses3": {"a": "b"}}', "["):
        path.write_text(bad, encoding="utf-8")
        with pytest.raises(RunMapError, match="runs.json"):
            load_run_map(tmp_path)


def test_remove_by_exact_label_and_scope(tmp_path):
    set_run_entries(tmp_path, {"vorher": "pre"})
    set_run_entries(tmp_path, {"vorher": "baseline"}, session="3")
    remove_run_entries(tmp_path, ["vorher"], session="3")
    assert load_run_map(tmp_path) == {"*": {"vorher": "pre"}}
    with pytest.raises(RunMapError, match="Not in the run map"):
        remove_run_entries(tmp_path, ["vorher"], session="3")


def test_two_source_labels_for_one_written_run_stop(tmp_path):
    set_run_entries(tmp_path, {"vorher": "pre"})
    set_run_entries(tmp_path, {"messung1": "pre"}, session="3")
    check_run_collisions(tmp_path, ["vorher"], "3")
    with pytest.raises(RunMapError, match="both become run-pre"):
        check_run_collisions(tmp_path, ["vorher", "messung1"], "3")
    check_run_collisions(tmp_path, ["vorher", "vorher"], "1")  # the same label twice is fine


def test_old_location_is_not_read(tmp_path):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "session_map.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RunMapError, match="mapping migrate"):
        load_run_map(tmp_path)


def _project(root):
    (root / "project.json").write_text("{}", encoding="utf-8")
    return root


def test_import_runs_maps_in_a_project_and_records_labels(tmp_path):
    from src.run_map import ImportRuns

    set_run_entries(_project(tmp_path), {"vorher": "pre", "messung1": "pre"})
    runs = ImportRuns(tmp_path)
    assert runs.resolve("vorher", "1") == "pre"
    assert runs.resolve("", "1") is None
    with pytest.raises(RunsNotMappedError):
        runs.resolve("zwischen", "1")
    runs.resolve("messung1", "1")
    with pytest.raises(RunMapError, match="both become run-pre"):
        runs.check()


def test_import_runs_keeps_the_label_outside_a_project(tmp_path):
    from src.run_map import ImportRuns

    runs = ImportRuns(tmp_path)  # no project.json: there is no map to consult
    assert (runs.resolve("vorher", "1"), runs.resolve(2.0, None), runs.resolve(None, None)) == ("vorher", "2", None)
    runs.check()
