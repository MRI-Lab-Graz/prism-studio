"""code/mapping/ holds every mapping file; old projects are moved by `mapping migrate`, never read in place."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from src.code_maps import CodeMapError, find_code_map_files, is_code_map, load_code_maps
from src.git_exclude import SENSITIVE_PATHS, ensure_git_excluded
from src.mapping_dir import MappingMigrationError, legacy_files, migrate
from src.session_map import SessionMapError, load_session_map, save_session_map

TSV = "code\tparticipant_id\nAAAA\tsub-001\n"


def legacy_project(tmp_path):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "session_map.json").write_text('{"eins": "1"}', encoding="utf-8")
    (tmp_path / "code" / "survey_code_map.tsv").write_text(TSV, encoding="utf-8")
    (tmp_path / "code" / "notes.md").write_text("x", encoding="utf-8")
    return tmp_path


def test_session_map_lives_in_code_mapping(tmp_path):
    save_session_map(tmp_path, {"eins": "1"})
    assert json.loads((tmp_path / "code" / "mapping" / "sessions.json").read_text()) == {"eins": "1"}


def test_code_maps_are_read_from_code_mapping(tmp_path):
    (tmp_path / "code" / "mapping").mkdir(parents=True)
    (tmp_path / "code" / "mapping" / "survey_ses-2_code_map.tsv").write_text(TSV, encoding="utf-8")
    (maps,) = load_code_maps(tmp_path, "survey")
    assert (maps.name, maps.session) == ("survey_ses-2_code_map.tsv", "2")


def test_a_miswritten_name_in_the_folder_still_stops(tmp_path):
    (tmp_path / "code" / "mapping").mkdir(parents=True)
    (tmp_path / "code" / "mapping" / "survey_code_map - Kopie.tsv").write_text(TSV, encoding="utf-8")
    with pytest.raises(CodeMapError, match="is not a code map name"):
        load_code_maps(tmp_path, "survey")


def test_legacy_files_are_listed(tmp_path):
    legacy_project(tmp_path)
    assert legacy_files(tmp_path) == ["code/session_map.json", "code/survey_code_map.tsv"]


def test_old_session_map_is_not_read_in_place(tmp_path):
    legacy_project(tmp_path)
    with pytest.raises(SessionMapError, match="mapping migrate"):
        load_session_map(tmp_path)


def test_old_code_map_is_not_read_in_place(tmp_path):
    legacy_project(tmp_path)
    with pytest.raises(CodeMapError, match="mapping migrate"):
        load_code_maps(tmp_path, "survey")


def test_migrate_moves_and_reports_then_reads(tmp_path):
    legacy_project(tmp_path)
    assert migrate(tmp_path) == [
        "moved code/session_map.json -> code/mapping/sessions.json",
        "moved code/survey_code_map.tsv -> code/mapping/survey_code_map.tsv",
    ]
    assert load_session_map(tmp_path) == {"eins": "1"}
    assert [m.name for m in load_code_maps(tmp_path, "survey")] == ["survey_code_map.tsv"]
    assert (tmp_path / "code" / "notes.md").is_file()
    assert migrate(tmp_path) == []


def test_migrate_never_overwrites(tmp_path):
    legacy_project(tmp_path)
    (tmp_path / "code" / "mapping").mkdir()
    (tmp_path / "code" / "mapping" / "survey_code_map.tsv").write_text(TSV, encoding="utf-8")
    with pytest.raises(MappingMigrationError, match="survey_code_map.tsv"):
        migrate(tmp_path)
    assert (tmp_path / "code" / "session_map.json").is_file()  # nothing was moved


def test_maps_in_the_folder_stay_private(tmp_path):
    assert is_code_map(("code", "mapping", "survey_code_map.tsv"))
    (tmp_path / "code" / "mapping").mkdir(parents=True)
    (tmp_path / "code" / "mapping" / "survey_code_map.tsv").write_text(TSV, encoding="utf-8")
    assert find_code_map_files(tmp_path) == ["code/mapping/survey_code_map.tsv"]
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    ensure_git_excluded(tmp_path, *SENSITIVE_PATHS)
    out = subprocess.run(
        ["git", "-C", str(tmp_path), "check-ignore", "code/mapping/survey_code_map.tsv"], capture_output=True, check=False
    )
    assert out.returncode == 0
