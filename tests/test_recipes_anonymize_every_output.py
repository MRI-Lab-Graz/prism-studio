"""End-to-end privacy check for every Analysis Outputs selection.

The Recipes page lets a user pick format (csv / xlsx / sav) x output scope
(one file per survey / single combined file). Each of those six selections
writes a different set of files -- the data file plus codebook sidecars, a
Jamovi R helper, or extra workbook sheets. "Anonymize participant IDs" and
"Mask copyrighted question text" must hold for *all* of the files a given
selection produces, not just the main data file.

These tests run the real export pipeline and then assert that no original
participant ID and no question text survives anywhere under the output
folder (the mapping file excepted -- that is the key, by design).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.recipes_surveys import anonymize_recipe_output, compute_survey_recipes

QUESTION_TEXT = "I have felt cheerful and in good spirits"
PARTICIPANTS = ["sub-001", "sub-002"]


def _setup_project(tmp_path: Path) -> tuple[Path, Path]:
    project_root = tmp_path / "project"
    recipe_dir = tmp_path / "recipes"
    recipe_dir.mkdir(parents=True)

    project_root.mkdir(parents=True)
    (project_root / "participants.tsv").write_text(
        "participant_id\n" + "\n".join(PARTICIPANTS) + "\n", encoding="utf-8"
    )

    for idx, pid in enumerate(PARTICIPANTS, start=1):
        survey_dir = project_root / pid / "ses-1" / "survey"
        survey_dir.mkdir(parents=True)
        (survey_dir / f"{pid}_ses-1_task-wb_survey.tsv").write_text(
            f"WB01\n{idx}\n", encoding="utf-8"
        )

    sidecar_dir = project_root / "code" / "library" / "survey"
    sidecar_dir.mkdir(parents=True)
    (sidecar_dir / "survey-wb.json").write_text(
        json.dumps(
            {
                "Technical": {"TaskName": "wb"},
                "Questions": {
                    "WB01": {
                        "Description": QUESTION_TEXT,
                        "Levels": {"1": "Never", "2": "Always"},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    (recipe_dir / "recipe-wb.json").write_text(
        json.dumps(
            {
                "Kind": "survey",
                "RecipeVersion": "1.0",
                "Survey": {"TaskName": "wb"},
                "Scores": [{"Name": "Total", "Method": "sum", "Items": ["WB01"]}],
            }
        ),
        encoding="utf-8",
    )
    return project_root, recipe_dir


def _searchable_text(path: Path) -> str:
    """Readable text of an output file (xlsx is a zip -- expand its sheets)."""
    if path.suffix.lower() == ".xlsx":
        import pandas as pd

        sheets = pd.read_excel(path, sheet_name=None, dtype=str)
        return "\n".join(
            "\n".join(map(str, frame.columns)) + "\n" + frame.to_csv(index=False)
            for frame in sheets.values()
        )
    return path.read_bytes().decode("utf-8", errors="ignore")


def _leaking_files(out_root: Path, needles: list[str]) -> dict[str, list[str]]:
    """Map filename -> leaked needles found in its readable content."""
    leaks: dict[str, list[str]] = {}
    for path in sorted(out_root.rglob("*")):
        if not path.is_file() or path.name == "participants_mapping.json":
            continue
        text = _searchable_text(path)
        found = [needle for needle in needles if needle in text]
        if found:
            leaks[path.name] = found
    return leaks


@pytest.mark.parametrize("out_format", ["csv", "xlsx", "sav"])
@pytest.mark.parametrize("merge_all", [False, True])
def test_no_participant_id_or_question_text_survives(tmp_path, out_format, merge_all):
    if out_format == "sav":
        pytest.importorskip("pyreadstat")
    project_root, recipe_dir = _setup_project(tmp_path)

    result = compute_survey_recipes(
        prism_root=project_root,
        repo_root=tmp_path,
        recipe_dir=recipe_dir,
        out_format=out_format,
        include_raw=True,
        merge_all=merge_all,
        anonymized=True,
        mask_questions=True,
    )

    assert result.anonymized_count > 0
    assert result.mapping_file is not None and result.mapping_file.exists()

    leaks = _leaking_files(result.out_root, PARTICIPANTS + [QUESTION_TEXT])
    assert leaks == {}, f"{out_format}/merge_all={merge_all} leaked: {leaks}"


def test_score_and_participant_labels_survive_question_masking(tmp_path):
    """Masking must hit question text only -- not score or ID descriptions."""
    project_root, recipe_dir = _setup_project(tmp_path)
    recipe = json.loads((recipe_dir / "recipe-wb.json").read_text())
    recipe["Scores"][0]["Description"] = "Well-being sum score"
    (recipe_dir / "recipe-wb.json").write_text(json.dumps(recipe), encoding="utf-8")

    result = compute_survey_recipes(
        prism_root=project_root,
        repo_root=tmp_path,
        recipe_dir=recipe_dir,
        out_format="csv",
        include_raw=True,
    )
    anonymize_recipe_output(
        dataset_path=project_root,
        out_root=result.out_root,
        out_format="csv",
        anonymize_participant_ids=True,
        mask_questions=True,
    )

    codebook = json.loads((result.out_root / "wb_codebook.json").read_text())
    assert codebook["variables"]["Total"]["label"] == "Well-being sum score"
    assert codebook["variables"]["participant_id"]["label"] == "Participant identifier"
    assert codebook["variables"]["WB01"]["label"] == "[MASKED]"


def test_sav_export_falling_back_to_csv_is_still_anonymized(tmp_path):
    """An SPSS run that fell back to CSV must not skip anonymization."""
    project_root, _recipe_dir = _setup_project(tmp_path)
    out_root = tmp_path / "out"
    out_root.mkdir()
    (out_root / "wb.csv").write_text(
        "participant_id,Total\nsub-001,1\nsub-002,2\n", encoding="utf-8"
    )

    count, mapping_file = anonymize_recipe_output(
        dataset_path=project_root,
        out_root=out_root,
        out_format="sav",
    )

    assert count == 1
    written = (out_root / "wb.csv").read_text()
    assert "sub-001" not in written and "sub-002" not in written
    mapping = json.loads(mapping_file.read_text())["mapping"]
    assert all(pseudonym in written for pseudonym in mapping.values())


def test_participant_id_missing_from_participants_tsv_is_still_anonymized(tmp_path):
    """An ID present in the data but not in participants.tsv must not leak.

    Unlisted participants are common in half-curated datasets; passing them
    through unchanged silently ships a real ID inside an "anonymized" export.
    """
    project_root, _recipe_dir = _setup_project(tmp_path)
    out_root = tmp_path / "out"
    out_root.mkdir()
    (out_root / "wb.tsv").write_text(
        "participant_id\tTotal\nsub-001\t1\nsub-999\t9\n", encoding="utf-8"
    )

    _count, mapping_file = anonymize_recipe_output(
        dataset_path=project_root,
        out_root=out_root,
        out_format="tsv",
    )

    written = (out_root / "wb.tsv").read_text()
    assert "sub-999" not in written
    assert "sub-999" in json.loads(mapping_file.read_text())["mapping"]


def _ids_under_derivatives(project_root: Path) -> list[str]:
    """Files/folders under derivatives/ that name a real ID in path or content."""
    root = project_root / "derivatives"
    found = []
    for path in sorted(root.rglob("*")):
        text = str(path.relative_to(root))
        if path.is_file():
            text += _searchable_text(path)
        if any(pid in text for pid in PARTICIPANTS):
            found.append(str(path.relative_to(root)))
    return found


def _run_anonymized(tmp_path, project_root, recipe_dir, **kwargs):
    return compute_survey_recipes(
        prism_root=project_root,
        repo_root=tmp_path,
        recipe_dir=recipe_dir,
        anonymized=True,
        **kwargs,
    )


@pytest.mark.parametrize("out_format", ["flat", "prism", "csv", "xlsx", "sav"])
def test_anonymized_run_leaves_no_real_id_under_derivatives(tmp_path, out_format):
    if out_format == "sav":
        pytest.importorskip("pyreadstat")
    project_root, recipe_dir = _setup_project(tmp_path)

    result = _run_anonymized(tmp_path, project_root, recipe_dir, out_format=out_format)

    assert _ids_under_derivatives(project_root) == []
    assert result.anonymized_count > 0
    assert result.mapping_file.exists()
    if result.flat_out_path:
        assert result.flat_out_path.is_relative_to(result.out_root)
        assert result.flat_out_path.exists()


@pytest.mark.parametrize("out_format", ["flat", "prism", "csv"])
def test_failing_anonymizer_leaves_no_output(tmp_path, monkeypatch, out_format):
    import src.recipes_surveys as rs

    project_root, recipe_dir = _setup_project(tmp_path)

    def _boom(**_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(rs, "anonymize_recipe_output", _boom)

    with pytest.raises(ValueError, match="Anonymization failed: disk full"):
        _run_anonymized(tmp_path, project_root, recipe_dir, out_format=out_format)

    assert _ids_under_derivatives(project_root) == []
    assert not (project_root / "derivatives" / "survey" / "long_en_anon").exists()


def test_datalad_saves_only_after_anonymizing(tmp_path, monkeypatch):
    import src.recipes_surveys as rs

    project_root, recipe_dir = _setup_project(tmp_path)
    seen_at_save = []
    monkeypatch.setattr(rs, "is_datalad_dataset", lambda _root: True)
    monkeypatch.setattr(rs, "resolve_datalad_executable", lambda: "datalad")
    monkeypatch.setattr(
        rs,
        "run_datalad_save",
        lambda *_a, **_k: seen_at_save.append(_ids_under_derivatives(project_root))
        or {"success": True},
    )

    _run_anonymized(tmp_path, project_root, recipe_dir, out_format="csv")

    assert seen_at_save == [[]]


def test_anonymized_rerun_keeps_edits_and_pseudonyms(tmp_path):
    project_root, recipe_dir = _setup_project(tmp_path)
    first = _run_anonymized(tmp_path, project_root, recipe_dir, out_format="csv")
    desc = first.out_root / "dataset_description.json"
    edited = json.loads(desc.read_text())
    edited["Name"] = "My name"
    desc.write_text(json.dumps(edited), encoding="utf-8")
    scores = (first.out_root / "wb.csv").read_text()

    second = _run_anonymized(tmp_path, project_root, recipe_dir, out_format="csv")

    assert json.loads(desc.read_text())["Name"] == "My name"
    assert (second.out_root / "wb.csv").read_text() == scores


def test_mask_questions_works_without_anonymizing_ids(tmp_path):
    project_root, recipe_dir = _setup_project(tmp_path)

    result = compute_survey_recipes(
        prism_root=project_root,
        repo_root=tmp_path,
        recipe_dir=recipe_dir,
        out_format="csv",
        include_raw=True,
        mask_questions=True,
    )

    assert result.out_root.name == "long_en"
    assert result.mapping_file is None
    assert _leaking_files(result.out_root, [QUESTION_TEXT]) == {}
    assert "sub-001" in (result.out_root / "wb.csv").read_text()


def test_mapping_file_cannot_point_output_outside_the_project(tmp_path):
    """The mapping file travels with a shared project: its values become paths."""
    project_root, recipe_dir = _setup_project(tmp_path)
    key = project_root / "code" / "anonymization" / "participants_mapping.json"
    key.parent.mkdir(parents=True)
    escape = "../" * 20 + str(tmp_path / "escaped").lstrip("/")
    key.write_text(json.dumps({"mapping": {"sub-001": escape}}), encoding="utf-8")

    with pytest.raises(ValueError, match="not a valid participant ID"):
        _run_anonymized(tmp_path, project_root, recipe_dir, out_format="prism")

    assert not list(tmp_path.glob("escaped*"))


@pytest.mark.parametrize("flag", ["anonymized", "mask_questions"])
def test_only_participant_ids_differ_from_a_plain_run(tmp_path, flag):
    """n/a stays n/a and run-01 stays 01; a mask-only run keeps the flat file's place."""
    project_root, recipe_dir = _setup_project(tmp_path)
    survey_dir = project_root / "sub-001" / "ses-1" / "survey"
    (survey_dir / "sub-001_ses-1_task-wb_survey.tsv").unlink()
    (survey_dir / "sub-001_ses-1_task-wb_run-01_survey.tsv").write_text("WB01\nn/a\n", encoding="utf-8")
    run = dict(prism_root=project_root, repo_root=tmp_path, recipe_dir=recipe_dir, out_format="flat")

    plain = compute_survey_recipes(**run)
    plain_path, plain_text = plain.flat_out_path, plain.flat_out_path.read_text()
    changed = compute_survey_recipes(**run, **{flag: True})

    expected = plain_text
    if flag == "anonymized":
        for original, pseudonym in json.loads(changed.mapping_file.read_text())["mapping"].items():
            expected = expected.replace(original, pseudonym)
    else:
        assert changed.flat_out_path == plain_path
    assert changed.flat_out_path.read_text() == expected


def test_rerun_also_anonymizes_what_an_earlier_run_left_behind(tmp_path):
    project_root, recipe_dir = _setup_project(tmp_path)
    old = project_root / "derivatives" / "survey" / "long_en_anon" / "old" / "sub-002"
    old.mkdir(parents=True)
    (old / "sub-002_scores.tsv").write_text("participant_id\tTotal\nsub-002\t2\n", encoding="utf-8")

    _run_anonymized(tmp_path, project_root, recipe_dir, out_format="csv")

    assert _ids_under_derivatives(project_root) == []


def test_unusual_id_prefix_in_participants_tsv_still_anonymizes(tmp_path):
    project_root, recipe_dir = _setup_project(tmp_path)
    (project_root / "participants.tsv").write_text(
        "participant_id\nsub-001\nsub-002\nstudy.A-01\n", encoding="utf-8"
    )

    _run_anonymized(tmp_path, project_root, recipe_dir, out_format="csv")
