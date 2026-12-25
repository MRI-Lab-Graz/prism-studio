"""An "anonymised" export must not leave real participant IDs anywhere.

Before: only the participant_id/subject_id/sub columns of .tsv files were
rewritten; scans.tsv `filename` cells and every non-TSV derivative (.csv, .txt,
.R, ...) kept the real ID next to the pseudonym, so the two were linkable
inside the shared ZIP.
"""

import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from src.project_export import export_project

REAL = "sub-001"


def _project(tmp_path: Path) -> Path:
    p = tmp_path / "study"
    (p / REAL).mkdir(parents=True)
    (p / "derivatives" / "survey").mkdir(parents=True)
    (p / "participants.tsv").write_text("participant_id\tage\nsub-001\t30\n", encoding="utf-8")
    (p / REAL / f"{REAL}_scans.tsv").write_text(
        f"filename\tacq_time\nsurvey/{REAL}_task-x_survey.tsv\t2020-01-01\n", encoding="utf-8"
    )
    (p / REAL / f"{REAL}_task-x_survey.tsv").write_text("participant_id\tv\nsub-001\t1\n", encoding="utf-8")
    d = p / "derivatives" / "survey"
    (d / "scores.csv").write_text("participant_id,score\nsub-001,5\n", encoding="utf-8")
    (d / "notes.txt").write_text("sub-001 did the task; sub-0010 untouched\n", encoding="utf-8")
    (d / "helper.R").write_text("df <- df[df$id == 'sub-001', ]\n", encoding="utf-8")
    (d / "scores.xlsx").write_bytes(b"PK\x03\x04 binary sub-001")
    (d / "scores.sav").write_bytes(b"$FL2 binary sub-001")
    return p


def _export(project: Path, tmp_path: Path, **kw):
    out = tmp_path / "out.zip"
    stats = export_project(
        project_path=project,
        output_zip=out,
        include_derivatives=True,
        include_code=False,
        include_analysis=False,
        **kw,
    )
    return stats, out


def test_anonymized_export_contains_no_real_id_in_names_or_contents(tmp_path):
    stats, out = _export(_project(tmp_path), tmp_path, anonymize=True, deterministic=True)
    with zipfile.ZipFile(out) as z:
        for info in z.infolist():
            assert REAL not in info.filename, info.filename
            # "sub-0010" is a different participant that merely starts with REAL
            assert REAL.encode() not in z.read(info).replace(b"sub-0010", b""), info.filename


def test_id_replacement_respects_token_boundaries(tmp_path):
    _stats, out = _export(_project(tmp_path), tmp_path, anonymize=True, deterministic=True)
    with zipfile.ZipFile(out) as z:
        notes = z.read("derivatives/survey/notes.txt").decode()
    assert "sub-0010 untouched" in notes


def test_binary_tabular_files_are_left_out_and_reported_when_anonymizing(tmp_path):
    stats, out = _export(_project(tmp_path), tmp_path, anonymize=True, deterministic=True)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    assert not any(n.endswith((".xlsx", ".sav")) for n in names)
    skipped = stats["unanonymizable_files_skipped"]
    assert sorted(Path(s).name for s in skipped) == ["scores.sav", "scores.xlsx"]


def test_without_anonymize_everything_is_copied_unchanged(tmp_path):
    stats, out = _export(_project(tmp_path), tmp_path, anonymize=False)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert "derivatives/survey/scores.xlsx" in names
        assert REAL.encode() in z.read("derivatives/survey/scores.csv")


LEDGER = '{"responses": {"sub-001": {"ses-1": ["TOKEN9"]}}}'


def _with_private_files(tmp_path):
    p = _project(tmp_path)
    (p / "project.json").write_text("{}", encoding="utf-8")
    (p / "README.md").write_text("sub-001 withdrew\n", encoding="utf-8")
    (p / "CHANGES").write_text("removed sub-001\n", encoding="utf-8")
    (p / "scores.xlsx").write_bytes(b"PK binary sub-001")
    (p / "code" / "mapping").mkdir(parents=True)
    (p / "code" / "survey_imports.json").write_text(LEDGER, encoding="utf-8")
    (p / "code" / "mapping" / "survey_code_map.tsv").write_text("code\tparticipant_id\nMUELLER\tsub-001\n", encoding="utf-8")
    (p / "code" / "notes.json").write_text('{"sub-001": {"note": "x"}}', encoding="utf-8")
    (p / "code" / "plot.py").write_text("drop = ['sub-001']\n", encoding="utf-8")
    (p / "task-x_survey.json").write_text('{"v": {"Description": "Secret question"}}', encoding="utf-8")
    return p


def _leaks(files):
    return [name for name, data in files.items() if any(s in name.encode() + data.replace(b"sub-0010", b"") for s in (b"sub-001", b"MUELLER", b"TOKEN9"))]


def _tree(root):
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def test_the_zip_has_no_id_in_root_files_json_keys_or_scripts(tmp_path):
    out = tmp_path / "out.zip"
    export_project(_with_private_files(tmp_path), out, include_code=True)
    with zipfile.ZipFile(out) as z:
        assert _leaks({n: z.read(n) for n in z.namelist()}) == []


def test_the_folder_and_git_lfs_exports_anonymize_like_the_zip(tmp_path):
    from src.export_options import run_folder_export, run_git_lfs_export

    project = _with_private_files(tmp_path)
    export_project(project, tmp_path / "earlier.zip")  # leaves the key in code/
    for n, run in enumerate((run_folder_export, run_git_lfs_export)):
        result = run(project, {"output_folder": str(tmp_path / f"o{n}"), "include_code": True, "init_git_lfs_repo": False, "validation_mode": "ignore"})
        assert result["success"], result
        files = _tree(Path(result["output_path"]))
        assert _leaks(files) == [] and "code/anonymization_map.json" not in files
        assert b"Secret question" not in files["task-x_survey.json"]
        assert any(name.startswith("sub-") for name in files)


def test_a_folder_export_with_anonymization_off_keeps_ids_but_never_the_key(tmp_path):
    from src.export_options import run_folder_export

    project = _with_private_files(tmp_path)
    export_project(project, tmp_path / "earlier.zip")
    result = run_folder_export(project, {"output_folder": str(tmp_path / "o"), "anonymize": False, "mask_questions": False, "include_code": True, "validation_mode": "ignore"})
    files = _tree(Path(result["output_path"]))
    assert f"{REAL}/{REAL}_task-x_survey.tsv" in files and "code/anonymization_map.json" not in files


def test_a_folder_export_stops_on_validation_errors_like_the_zip(tmp_path):
    from src.export_options import run_folder_export

    result = run_folder_export(_with_private_files(tmp_path), {"output_folder": str(tmp_path / "o"), "validation_mode": "prism"})
    assert result["success"] is False and "Export blocked" in result["error"] and not (tmp_path / "o").exists()


def test_the_anonymize_command_leaves_out_ledger_code_maps_and_the_key(tmp_path):
    from types import SimpleNamespace

    from src.cli.commands.anonymize import cmd_anonymize

    project = _with_private_files(tmp_path)
    cmd_anonymize(SimpleNamespace(dataset=str(project), output=str(tmp_path / "anon"), mapping=None, id_length=6, random=False, force=False, mask_questions=False))
    files = _tree(tmp_path / "anon")
    assert "participants.tsv" in files and _leaks(files) == []
    assert (project / "code" / "anonymization_map.json").is_file()


def test_labels_that_may_still_identify_someone_are_reported(tmp_path):
    project = _project(tmp_path)
    (project / "participants.tsv").write_text("participant_id\tage\nsub-KARLX01\t30\n", encoding="utf-8")
    (project / "derivatives" / "survey" / "helper.R").write_text("d <- d[d$id != 'KARLX01', ]\n", encoding="utf-8")
    stats, _ = _export(project, tmp_path)
    assert stats["files_still_naming_participants"] == ["derivatives/survey/helper.R"]


def test_an_odd_file_does_not_stop_the_folder_export(tmp_path):
    """One BOM, extra tab or old encoding used to delete the whole exported folder."""
    from src.export_options import run_folder_export

    project = _project(tmp_path)
    odd = project / "derivatives" / "survey"
    (odd / "bom.json").write_bytes(b'\xef\xbb\xbf{"IntendedFor": "sub-001/x"}')
    (odd / "extra.tsv").write_text('participant_id\tnote\nsub-001\t"open quote\t\n001\tx\n', encoding="utf-8", newline="\n")
    (odd / "old.tsv").write_bytes("participant_id\tnote\nsub-001\tM\xfcller\n".encode("cp1252"))
    result = run_folder_export(project, {"output_folder": str(tmp_path / "o"), "include_derivatives": True, "validation_mode": "ignore"})
    assert result["success"], result
    files = _tree(Path(result["output_path"]))
    assert _leaks(files) == []
    new = files["participants.tsv"].decode().splitlines()[1].split("\t")[0]
    assert files["derivatives/survey/extra.tsv"].decode() == f'participant_id\tnote\n{new}\t"open quote\t\n{new[4:]}\tx\n'
    assert files["derivatives/survey/old.tsv"].decode("cp1252") == f"participant_id\tnote\n{new}\tMüller\n"


def test_an_id_without_sub_is_replaced_in_id_columns_only(tmp_path):
    from src.project_export import anonymize_filename, shareable_bytes

    data = tmp_path / "data.tsv"
    data.write_text("participant_id\titem1\n1\t1\n", encoding="utf-8", newline="\n")
    sidecar = tmp_path / "data.json"
    sidecar.write_text('{"item1": {"Levels": {"1": "1 cup"}}}', encoding="utf-8")
    mapping = {"1": "sub-AAAA"}
    assert shareable_bytes(data, mapping, mask_questions=False) == b"participant_id\titem1\nAAAA\t1\n"
    assert b'"1": "1 cup"' in shareable_bytes(sidecar, mapping, mask_questions=False)
    assert anonymize_filename("run-1_x.tsv", mapping) == "run-1_x.tsv"


def test_files_to_check_are_named_as_they_are_in_the_export(tmp_path):
    from src.project_export import anonymize_folder

    (tmp_path / "sub-KARL001").mkdir()
    (tmp_path / "sub-KARL001" / "notes.txt").write_text("KARL001", encoding="utf-8")
    found = anonymize_folder(tmp_path, {"sub-KARL001": "sub-XYZ"}, mask_questions=False)
    assert found["files_still_naming_participants"] == ["sub-XYZ/notes.txt"]
