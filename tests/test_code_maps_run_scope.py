"""A code map can be scoped to a run: <modality>[_task-X][_ses-Y][_run-Z]_code_map.tsv (written labels)."""

import pytest

from src.code_maps import CodeMapError, ProjectCodeMaps, load_code_maps, resolve_row

HEADER = "code\tparticipant_id\n"


def write(root, name, *rows):
    folder = root / "code" / "mapping"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(HEADER + "".join(f"{c}\t{p}\n" for c, p in rows), encoding="utf-8")


def resolve(root, code, session=None, run=None, tasks=("ads",)):
    hit = resolve_row(load_code_maps(root, "survey"), code, tasks, session, run)
    return hit and hit[0]


def test_a_run_file_applies_only_to_that_run(tmp_path):
    write(tmp_path, "survey_run-post_code_map.tsv", ("x7q", "sub-001"))
    assert resolve(tmp_path, "x7q", "1", "post") == "sub-001"
    assert resolve(tmp_path, "x7q", "1", "pre") is None


def test_run_file_beats_the_general_map(tmp_path):
    write(tmp_path, "survey_code_map.tsv", ("AAAA", "sub-001"))
    write(tmp_path, "survey_run-post_code_map.tsv", ("AAAA", "sub-002"))
    assert resolve(tmp_path, "AAAA", "1", "pre") == "sub-001"
    assert resolve(tmp_path, "AAAA", "1", "post") == "sub-002"


def test_more_scopes_win(tmp_path):
    write(tmp_path, "survey_ses-2_code_map.tsv", ("AAAA", "sub-002"))
    write(tmp_path, "survey_ses-2_run-post_code_map.tsv", ("AAAA", "sub-003"))
    write(tmp_path, "survey_task-ads_ses-2_run-post_code_map.tsv", ("AAAA", "sub-004"))
    assert resolve(tmp_path, "AAAA", "2", "pre") == "sub-002"
    assert resolve(tmp_path, "AAAA", "2", "post", tasks=("pss",)) == "sub-003"
    assert resolve(tmp_path, "AAAA", "2", "post") == "sub-004"


def test_equally_specific_files_that_disagree_stop(tmp_path):
    write(tmp_path, "survey_ses-2_code_map.tsv", ("AAAA", "sub-002"))
    write(tmp_path, "survey_run-post_code_map.tsv", ("AAAA", "sub-003"))
    with pytest.raises(CodeMapError, match="equally specific"):
        resolve(tmp_path, "AAAA", "2", "post")


def test_a_row_without_a_run_cannot_use_a_run_file(tmp_path):
    write(tmp_path, "survey_run-post_code_map.tsv", ("AAAA", "sub-002"))
    with pytest.raises(CodeMapError, match=r"survey_run-post_code_map.tsv, but this row has no run"):
        resolve(tmp_path, "AAAA", "1", None)


def test_a_run_file_of_another_session_does_not_need_a_run(tmp_path):
    write(tmp_path, "survey_code_map.tsv", ("AAAA", "sub-001"))
    write(tmp_path, "survey_ses-2_run-post_code_map.tsv", ("AAAA", "sub-002"))
    assert resolve(tmp_path, "AAAA", "1", None) == "sub-001"


def test_scopes_in_the_wrong_order_are_not_a_map_name(tmp_path):
    write(tmp_path, "survey_run-post_ses-2_code_map.tsv", ("AAAA", "sub-002"))
    with pytest.raises(CodeMapError, match=r"\[_run-<label>\]_code_map.tsv"):
        load_code_maps(tmp_path, "survey")


def test_project_maps_resolve_with_a_run_and_name_the_file(tmp_path):
    write(tmp_path, "survey_run-post_code_map.tsv", ("x7q", "sub-001"))
    maps = ProjectCodeMaps.open(tmp_path, "survey")
    assert maps.resolve("x7q", ["ads"], "1", "post") == "sub-001"
    assert maps.resolve_all([("x7q", ["ads"], "1", "post")]) == ["sub-001"]
    assert "Applied code map survey_run-post_code_map.tsv: 1 code(s)." in maps.notes()
