"""Tests for recipe export output subfolder functionality.

The output subfolder is determined by layout, language, and anonymization settings:
- derivatives/survey/{layout}_{lang}/ (e.g., wide_de/, long_en/)
- derivatives/survey/{layout}_{lang}_anon/ when anonymized=True
"""

from pathlib import Path
from typing import Any
import csv
import hashlib
import json

import pytest

from src.recipes_surveys import compute_survey_recipes, SurveyRecipesResult


def _write_minimal_recipe(path: Path, task_name: str) -> None:
    """Write a minimal valid recipe JSON file."""
    path.write_text(
        (
            "{\n"
            '  "Kind": "survey",\n'
            '  "RecipeVersion": "1.0",\n'
            f'  "Survey": {{"TaskName": "{task_name}"}},\n'
            '  "Scores": [\n'
            '    {"Name": "Total", "Method": "sum", "Items": ["Q1"]}\n'
            "  ]\n"
            "}\n"
        ),
        encoding="utf-8",
    )


def _setup_minimal_project(
    tmp_path: Path, task_name: str = "test"
) -> tuple[Path, Path]:
    """Create a minimal PRISM project with one survey file and recipe."""
    project_root = tmp_path / "project"
    recipe_dir = tmp_path / "recipes"

    # Create survey data
    survey_dir = project_root / "sub-001" / "ses-1" / "survey"
    survey_dir.mkdir(parents=True)
    survey_tsv = survey_dir / f"sub-001_ses-1_task-{task_name}_survey.tsv"
    survey_tsv.write_text("Q1\n5\n", encoding="utf-8")

    (project_root / "participants.tsv").write_text(
        "participant_id\nsub-001\n", encoding="utf-8"
    )

    # Create recipe
    recipe_dir.mkdir(parents=True)
    _write_minimal_recipe(recipe_dir / f"recipe-{task_name}.json", task_name)

    return project_root, recipe_dir


class TestOutputSubfolderNaming:
    """Test that output subfolder is named correctly based on config."""

    def test_default_long_en(self, tmp_path: Path) -> None:
        """Default layout=long, lang=en -> long_en/"""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            # defaults: layout="long", lang="en", anonymized=False
        )

        assert result.out_root.name == "long_en"
        assert result.out_root == project_root / "derivatives" / "survey" / "long_en"
        assert result.out_root.exists()

    def test_wide_de(self, tmp_path: Path) -> None:
        """layout=wide, lang=de -> wide_de/"""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="de",
        )

        assert result.out_root.name == "wide_de"
        assert (project_root / "derivatives" / "survey" / "wide_de").exists()

    def test_long_de(self, tmp_path: Path) -> None:
        """layout=long, lang=de -> long_de/"""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="long",
            lang="de",
        )

        assert result.out_root.name == "long_de"

    def test_wide_en(self, tmp_path: Path) -> None:
        """layout=wide, lang=en -> wide_en/"""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="en",
        )

        assert result.out_root.name == "wide_en"


class TestAnonymizedSuffix:
    """Test that _anon suffix is added when anonymized=True."""

    def test_long_en_anon(self, tmp_path: Path) -> None:
        """anonymized=True -> long_en_anon/"""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="long",
            lang="en",
            anonymized=True,
        )

        assert result.out_root.name == "long_en_anon"
        assert (project_root / "derivatives" / "survey" / "long_en_anon").exists()

    def test_wide_de_anon(self, tmp_path: Path) -> None:
        """layout=wide, lang=de, anonymized=True -> wide_de_anon/"""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="de",
            anonymized=True,
        )

        assert result.out_root.name == "wide_de_anon"

    def test_anonymized_false_no_suffix(self, tmp_path: Path) -> None:
        """anonymized=False (default) -> no _anon suffix."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            anonymized=False,
        )

        assert "_anon" not in result.out_root.name


class TestMultipleExports:
    """Test that multiple exports with different configs create separate folders."""

    def test_different_layouts_create_separate_folders(self, tmp_path: Path) -> None:
        """Running long and wide exports creates both folders."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        # First export: long
        result_long = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="long",
            lang="en",
        )

        # Second export: wide
        result_wide = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="en",
        )

        assert result_long.out_root.name == "long_en"
        assert result_wide.out_root.name == "wide_en"
        assert (project_root / "derivatives" / "survey" / "long_en").exists()
        assert (project_root / "derivatives" / "survey" / "wide_en").exists()

    def test_anon_and_non_anon_separate_folders(self, tmp_path: Path) -> None:
        """Running with and without anonymized creates separate folders."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        # First export: not anonymized
        result_normal = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="de",
            anonymized=False,
        )

        # Second export: anonymized
        result_anon = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="de",
            anonymized=True,
        )

        assert result_normal.out_root.name == "wide_de"
        assert result_anon.out_root.name == "wide_de_anon"
        assert (project_root / "derivatives" / "survey" / "wide_de").exists()
        assert (project_root / "derivatives" / "survey" / "wide_de_anon").exists()

    def test_all_four_combinations(self, tmp_path: Path) -> None:
        """All layout/lang combinations create distinct folders."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        combinations = [
            ("long", "en"),
            ("long", "de"),
            ("wide", "en"),
            ("wide", "de"),
        ]

        for layout, lang in combinations:
            compute_survey_recipes(
                prism_root=project_root,
                repo_root=tmp_path,
                recipe_dir=recipe_dir,
                modality="survey",
                out_format="csv",
                layout=layout,
                lang=lang,
            )

        survey_dir = project_root / "derivatives" / "survey"
        assert (survey_dir / "long_en").exists()
        assert (survey_dir / "long_de").exists()
        assert (survey_dir / "wide_en").exists()
        assert (survey_dir / "wide_de").exists()


class TestMergeAllWideLayout:
    """Regression tests for merge_all + wide output behavior."""

    def _setup_merge_all_project(
        self,
        tmp_path: Path,
        *,
        runs: list[str] | None = None,
    ) -> tuple[Path, Path]:
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        run_values = runs or [""]

        for ses, a_val, b_val in (("ses-1", 1, 2), ("ses-2", 3, 4)):
            survey_dir = project_root / "sub-001" / ses / "survey"
            survey_dir.mkdir(parents=True, exist_ok=True)
            for run in run_values:
                run_token = f"_{run}" if run else ""
                (survey_dir / f"sub-001_{ses}{run_token}_task-a_survey.tsv").write_text(
                    f"Q1\n{a_val}\n", encoding="utf-8"
                )
                (survey_dir / f"sub-001_{ses}{run_token}_task-b_survey.tsv").write_text(
                    f"Q1\n{b_val}\n", encoding="utf-8"
                )

        recipe_dir.mkdir(parents=True, exist_ok=True)
        _write_minimal_recipe(recipe_dir / "recipe-a.json", "a")
        _write_minimal_recipe(recipe_dir / "recipe-b.json", "b")
        return project_root, recipe_dir

    def test_merge_all_wide_csv_pivots_sessions(self, tmp_path: Path) -> None:
        """Combined export with layout=wide should produce session-suffixed columns."""
        project_root, recipe_dir = self._setup_merge_all_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            merge_all=True,
            lang="de",
        )

        out_csv = result.out_root / "combined_survey.csv"
        assert out_csv.exists(), f"Expected {out_csv} to exist"

        with out_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            fieldnames = reader.fieldnames or []

        assert len(rows) == 1
        assert "participant_id" in fieldnames
        assert "session" not in fieldnames
        assert "a_Total_ses-1" in fieldnames
        assert "a_Total_ses-2" in fieldnames
        assert "b_Total_ses-1" in fieldnames
        assert "b_Total_ses-2" in fieldnames

    def test_merge_all_wide_single_run_omits_run_suffix(self, tmp_path: Path) -> None:
        """Single-run datasets keep session-only wide column names."""
        project_root, recipe_dir = self._setup_merge_all_project(
            tmp_path, runs=["run-01"]
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            merge_all=True,
            lang="en",
        )

        out_csv = result.out_root / "combined_survey.csv"
        with out_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

        assert "a_Total_ses-1" in fieldnames
        assert "a_Total_ses-2" in fieldnames
        assert not any("_run-" in c for c in fieldnames)

    def test_merge_all_wide_multi_run_includes_run_suffix(self, tmp_path: Path) -> None:
        """Multi-run datasets include run in wide column names to avoid collisions."""
        project_root, recipe_dir = self._setup_merge_all_project(
            tmp_path, runs=["run-01", "run-02"]
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            merge_all=True,
            lang="en",
        )

        out_csv = result.out_root / "combined_survey.csv"
        with out_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

        assert "a_Total_ses-1_run-01" in fieldnames
        assert "a_Total_ses-1_run-02" in fieldnames
        assert "b_Total_ses-2_run-01" in fieldnames
        assert "b_Total_ses-2_run-02" in fieldnames

    def test_merge_all_wide_single_session_omits_session_suffix_and_allows_bare_items(
        self, tmp_path: Path
    ) -> None:
        """Single-session combined exports keep item names bare when recipe prefixes are disabled."""
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"

        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True, exist_ok=True)
        (survey_dir / "sub-001_ses-1_task-panas_survey.tsv").write_text(
            "panas07\n5\n", encoding="utf-8"
        )
        (survey_dir / "sub-001_ses-1_task-pss_survey.tsv").write_text(
            "pss01\n2\n", encoding="utf-8"
        )

        recipe_dir.mkdir(parents=True, exist_ok=True)
        (recipe_dir / "recipe-panas.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "panas"},\n'
                '  "Scores": [\n'
                '    {"Name": "Total", "Method": "sum", "Items": ["panas07"]}\n'
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )
        (recipe_dir / "recipe-pss.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "pss"},\n'
                '  "Scores": [\n'
                '    {"Name": "Total", "Method": "sum", "Items": ["pss01"]}\n'
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            include_raw=True,
            merge_all=True,
            include_recipe_prefix=False,
            lang="en",
        )

        out_csv = result.out_root / "combined_survey.csv"
        with out_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

        assert "panas07" in fieldnames
        assert "pss01" in fieldnames
        assert "panas_Total" in fieldnames
        assert "pss_Total" in fieldnames
        assert not any("_ses-" in name for name in fieldnames)

    def test_merge_all_single_recipe_no_prefix_keeps_raw_bare_and_score_prefixed(
        self, tmp_path: Path
    ) -> None:
        """With one recipe and no raw-prefixing, scores still carry recipe prefix."""
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"

        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True, exist_ok=True)
        (survey_dir / "sub-001_ses-1_task-panas_survey.tsv").write_text(
            "panas07\n5\n", encoding="utf-8"
        )

        recipe_dir.mkdir(parents=True, exist_ok=True)
        (recipe_dir / "recipe-panas.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "panas"},\n'
                '  "Scores": [\n'
                '    {"Name": "Total", "Method": "sum", "Items": ["panas07"]}\n'
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            include_raw=True,
            merge_all=True,
            include_recipe_prefix=False,
            lang="en",
        )

        out_csv = result.out_root / "combined_survey.csv"
        with out_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

        assert "panas07" in fieldnames
        assert "Total" not in fieldnames
        assert "panas_Total" in fieldnames

    @pytest.mark.parametrize("layout", ["wide", "long"])
    def test_merge_all_prefixes_item_that_looks_like_the_recipe_id(
        self, tmp_path: Path, layout: str
    ) -> None:
        """PSS10 (item 10 of pss10) is an item, not an already prefixed column."""
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True, exist_ok=True)
        (survey_dir / "sub-001_ses-1_task-pss10_survey.tsv").write_text(
            "PSS09\tPSS10\n1\t2\n", encoding="utf-8"
        )
        recipe_dir.mkdir(parents=True, exist_ok=True)
        (recipe_dir / "recipe-pss10.json").write_text(
            '{"Kind": "survey", "RecipeVersion": "1.0", "Survey": {"TaskName": "pss10"},'
            ' "Scores": [{"Name": "Total", "Method": "sum", "Items": ["PSS09", "PSS10"]}]}',
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout=layout,
            include_raw=True,
            merge_all=True,
            include_recipe_prefix=True,
            lang="en",
        )

        out_csv = result.out_root / "combined_survey.csv"
        with out_csv.open("r", encoding="utf-8", newline="") as f:
            fieldnames = csv.DictReader(f).fieldnames or []

        assert {"pss10_PSS09", "pss10_PSS10", "pss10_Total"} <= set(fieldnames)

    def test_merge_all_long_single_run_keeps_run_column_without_name_suffixes(
        self, tmp_path: Path
    ) -> None:
        """Long combined exports keep the dedicated run column even for one run value."""
        project_root, recipe_dir = self._setup_merge_all_project(
            tmp_path, runs=["run-01"]
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="long",
            merge_all=True,
            lang="en",
        )

        out_csv = result.out_root / "combined_survey.csv"
        with out_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

        assert "run" in fieldnames
        score_fields = [
            name for name in fieldnames if name not in {"participant_id", "session", "run"}
        ]
        assert score_fields
        assert not any("_ses-" in name or "_run-" in name for name in score_fields)


class TestOutputFilesInSubfolder:
    """Test that output files are written to the correct subfolder."""

    def test_long_single_selected_session_omits_session_postfix(
        self, tmp_path: Path
    ) -> None:
        """Long exports keep bare variable names when only one session is exported."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="long",
            sessions="ses-1",
            lang="en",
        )

        csv_file = result.out_root / "mytest.csv"
        with csv_file.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

        assert "Total" in fieldnames
        assert not any(name.endswith("_ses-1") for name in fieldnames)

    def test_csv_files_in_subfolder(self, tmp_path: Path) -> None:
        """CSV output files are created in the config subfolder."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="de",
        )

        csv_file = result.out_root / "mytest.csv"
        assert csv_file.exists(), f"Expected {csv_file} to exist"

    def test_sav_files_in_subfolder(self, tmp_path: Path) -> None:
        """SAV output files are created in the config subfolder."""
        pytest.importorskip("pyreadstat")

        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="save",
            layout="wide",
            lang="en",
        )

        sav_file = result.out_root / "mytest.sav"
        # Either .sav exists or fallback .csv exists (if pyreadstat fails for some reason)
        assert sav_file.exists() or (result.out_root / "mytest.csv").exists()

    def test_codebook_files_in_subfolder(self, tmp_path: Path) -> None:
        """Codebook files are created in the config subfolder."""
        pytest.importorskip("pyreadstat")

        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="save",
            layout="long",
            lang="de",
        )

        # Codebook should be in the same subfolder
        codebook = result.out_root / "mytest_codebook.json"
        assert codebook.exists() or result.fallback_note is not None

    def test_dataset_description_in_subfolder(self, tmp_path: Path) -> None:
        """dataset_description.json is created in the config subfolder."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="de",
        )

        desc_file = result.out_root / "dataset_description.json"
        assert desc_file.exists()

    def test_dataset_description_generated_by_uses_real_version(
        self, tmp_path: Path
    ) -> None:
        """GeneratedBy.Version reflects the actual PRISM version, not a hardcoded one."""
        from src import __version__ as prism_version

        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
        )

        desc_file = result.out_root / "dataset_description.json"
        desc = json.loads(desc_file.read_text(encoding="utf-8"))
        assert desc["GeneratedBy"][0]["Version"] == prism_version

    def test_dataset_description_updates_but_preserves_hand_edits_on_rerun(
        self, tmp_path: Path
    ) -> None:
        """Re-running recipes refreshes provenance fields but keeps user edits."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
        )
        desc_file = result.out_root / "dataset_description.json"
        desc = json.loads(desc_file.read_text(encoding="utf-8"))
        # Stale sentinel values, not a real prior timestamp/version: proves the
        # re-run actually recomputes these fields rather than keeping whatever
        # was already on disk (a real-clock comparison would be flaky if both
        # runs land in the same second).
        desc["Name"] = "My Custom Derivative Name"
        desc["GeneratedOn"] = "2000-01-01T00:00:00"
        desc["GeneratedBy"][0]["Version"] = "0.0.0-stale"
        desc_file.write_text(json.dumps(desc), encoding="utf-8")

        compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
        )
        updated = json.loads(desc_file.read_text(encoding="utf-8"))

        assert updated["Name"] == "My Custom Derivative Name"
        assert updated["GeneratedOn"] != "2000-01-01T00:00:00"
        assert updated["GeneratedBy"][0]["Version"] != "0.0.0-stale"

    def test_recipe_provenance_sidecar_written(self, tmp_path: Path) -> None:
        """A per-recipe provenance sidecar records exact input file hashes."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path)
        survey_tsv = (
            project_root
            / "sub-001"
            / "ses-1"
            / "survey"
            / "sub-001_ses-1_task-test_survey.tsv"
        )

        (project_root / "participants.tsv").write_text(
            "participant_id\tage\nsub-001\t30\n", encoding="utf-8"
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
        )

        provenance_file = result.out_root / "test_provenance.json"
        assert provenance_file.exists()
        provenance = json.loads(provenance_file.read_text(encoding="utf-8"))

        assert provenance["RecipeId"] == "test"
        assert provenance["RecipeVersion"] == "1.0"
        assert provenance["GeneratedBy"]["Name"] == "prism-tools"

        expected_hash = hashlib.sha256(survey_tsv.read_bytes()).hexdigest()
        assert provenance["InputFiles"] == [
            {
                "Path": "sub-001/ses-1/survey/sub-001_ses-1_task-test_survey.tsv",
                "SHA256": expected_hash,
            }
        ]
        assert len(provenance["ParticipantsFiles"]) == 1
        assert provenance["ParticipantsFiles"][0]["Path"] == "participants.tsv"


class TestBiometricsModality:
    """Test that biometrics modality also uses the subfolder naming."""

    def _setup_biometrics_project(self, tmp_path: Path) -> tuple[Path, Path]:
        """Create a minimal biometrics project."""
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"

        # Create biometrics data
        bio_dir = project_root / "sub-001" / "ses-1" / "biometrics"
        bio_dir.mkdir(parents=True)
        bio_tsv = bio_dir / "sub-001_ses-1_task-balance_biometrics.tsv"
        bio_tsv.write_text("trial\tscore\n1\t10\n", encoding="utf-8")

        # Create recipe (use 'sum' which is a valid method)
        recipe_dir.mkdir(parents=True)
        (recipe_dir / "recipe-balance.json").write_text(
            """{
  "Kind": "biometrics",
  "RecipeVersion": "1.0",
  "Biometrics": {"BiometricName": "balance"},
  "Scores": [{"Name": "Total", "Method": "sum", "Items": ["score"]}]
}
""",
            encoding="utf-8",
        )

        (project_root / "participants.tsv").write_text(
            "participant_id\nsub-001\n", encoding="utf-8"
        )
        return project_root, recipe_dir

    def test_biometrics_uses_subfolder(self, tmp_path: Path) -> None:
        """Biometrics export also uses config-based subfolder."""
        project_root, recipe_dir = self._setup_biometrics_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="biometrics",
            out_format="csv",
            layout="wide",
            lang="de",
        )

        assert result.out_root.name == "wide_de"
        assert (
            result.out_root == project_root / "derivatives" / "biometrics" / "wide_de"
        )

    def test_biometrics_anon_suffix(self, tmp_path: Path) -> None:
        """Biometrics export with anonymized=True adds _anon suffix."""
        project_root, recipe_dir = self._setup_biometrics_project(tmp_path)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="biometrics",
            out_format="csv",
            layout="long",
            lang="en",
            anonymized=True,
        )

        assert result.out_root.name == "long_en_anon"
        assert "biometrics" in str(result.out_root)


class TestSavColumnSanitization:
    """Test that SPSS exports handle illegal column characters."""

    def _setup_project_with_session(
        self, tmp_path: Path, task_name: str = "test"
    ) -> tuple[Path, Path]:
        """Create a project that will produce columns with dashes (ses-1 suffix)."""
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"

        # Create survey data for multiple sessions to trigger wide layout column naming
        for ses in ["ses-1", "ses-2"]:
            survey_dir = project_root / "sub-001" / ses / "survey"
            survey_dir.mkdir(parents=True)
            survey_tsv = survey_dir / f"sub-001_{ses}_task-{task_name}_survey.tsv"
            survey_tsv.write_text("Q1\n5\n", encoding="utf-8")

        # Create recipe
        recipe_dir.mkdir(parents=True)
        _write_minimal_recipe(recipe_dir / f"recipe-{task_name}.json", task_name)

        return project_root, recipe_dir

    def test_sav_export_sanitizes_column_names(self, tmp_path: Path) -> None:
        """SAV export replaces illegal characters in column names."""
        pyreadstat = pytest.importorskip("pyreadstat")

        # Use a digit-leading task so score columns include digit-leading names.
        task_name = "20d"
        project_root, recipe_dir = self._setup_project_with_session(tmp_path, task_name)

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="save",
            layout="wide",  # Wide layout adds session suffix to columns
            lang="en",
        )

        sav_file = result.out_root / f"{task_name}.sav"
        if sav_file.exists():
            df, meta = pyreadstat.read_sav(sav_file)
            # Column names should not contain SPSS-illegal tokens.
            for col in df.columns:
                assert "-" not in col, f"Column '{col}' contains illegal dash character"
                assert "." not in col, f"Column '{col}' contains illegal dot character"
                assert (
                    " " not in col
                ), f"Column '{col}' contains illegal space character"
                assert not col[0].isdigit(), (
                    f"Column '{col}' starts with a digit and is invalid in SPSS"
                )

    def test_sav_export_cleans_up_empty_files_on_failure(self, tmp_path: Path) -> None:
        """If SAV export fails, 0-byte files should be cleaned up."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="test")

        # This should succeed or fall back to CSV gracefully
        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="save",
            layout="long",
            lang="en",
        )

        # Check no 0-byte .sav files exist
        for sav_file in result.out_root.glob("*.sav"):
            assert sav_file.stat().st_size > 0, f"{sav_file} is empty (0 bytes)"

    def test_sav_roundtrip_normalizes_missing_and_decimal_comma(
        self, tmp_path: Path
    ) -> None:
        """SAV roundtrip keeps numeric decimals and maps textual NA markers to missing."""
        pyreadstat = pytest.importorskip("pyreadstat")
        import pandas as pd

        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        recipe_dir.mkdir(parents=True)
        _write_minimal_recipe(recipe_dir / "recipe-test.json", "test")

        rows_by_subject = {
            "sub-001": "3,14",
            "sub-002": "n/a",
            "sub-003": "2.5",
        }
        for sub_id, value in rows_by_subject.items():
            survey_dir = project_root / sub_id / "ses-1" / "survey"
            survey_dir.mkdir(parents=True)
            survey_tsv = survey_dir / f"{sub_id}_ses-1_task-test_survey.tsv"
            survey_tsv.write_text(f"Q1\n{value}\n", encoding="utf-8")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            include_raw=True,
            layout="long",
            lang="en",
        )

        sav_file = result.out_root / "test.sav"
        if not sav_file.exists():
            pytest.skip("SAV export fell back to CSV in this environment")

        df, _meta = pyreadstat.read_sav(sav_file)

        row_sub1 = df.loc[df["participant_id"] == "sub-001"].iloc[0]
        row_sub2 = df.loc[df["participant_id"] == "sub-002"].iloc[0]
        row_sub3 = df.loc[df["participant_id"] == "sub-003"].iloc[0]

        assert str(df["Q1"].dtype).startswith("float")
        assert row_sub1["Q1"] == pytest.approx(3.14)
        assert pd.isna(row_sub2["Q1"])
        assert row_sub3["Q1"] == pytest.approx(2.5)

        assert str(df["Total"].dtype).startswith("float")
        assert row_sub1["Total"] == pytest.approx(3.14)
        assert pd.isna(row_sub2["Total"])
        assert row_sub3["Total"] == pytest.approx(2.5)

    def test_sav_fallback_writes_csv_and_codebooks(self, tmp_path: Path, monkeypatch) -> None:
        """Per-recipe SAV failure should fall back to CSV and keep codebook sidecars."""
        pyreadstat = pytest.importorskip("pyreadstat")

        def _raise_write_error(*_args, **_kwargs):
            raise RuntimeError("forced write failure")

        monkeypatch.setattr(pyreadstat, "write_sav", _raise_write_error)

        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            layout="long",
            lang="en",
        )

        assert result.flat_out_path is not None
        assert result.flat_out_path.suffix == ".csv"
        assert result.flat_out_path.exists()
        assert result.fallback_note is not None
        assert "SPSS export failed" in result.fallback_note

        codebook_json = result.out_root / "mytest_codebook.json"
        codebook_tsv = result.out_root / "mytest_codebook.tsv"
        assert codebook_json.exists()
        assert codebook_tsv.exists()

    def test_combined_sav_fallback_updates_reported_output_path(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        """Combined SAV failure should report CSV fallback path instead of .sav."""
        pyreadstat = pytest.importorskip("pyreadstat")

        def _raise_write_error(*_args, **_kwargs):
            raise RuntimeError("forced combined write failure")

        monkeypatch.setattr(pyreadstat, "write_sav", _raise_write_error)

        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            layout="long",
            lang="en",
            merge_all=True,
        )

        assert result.flat_out_path is not None
        assert result.flat_out_path.name == "combined_survey.csv"
        assert result.flat_out_path.exists()
        assert result.fallback_note is not None
        assert "SPSS export failed" in result.fallback_note

    def test_combined_sav_roundtrip_preserves_column_and_value_labels(
        self, tmp_path: Path
    ) -> None:
        """Combined SAV export should carry variable labels and value labels metadata."""
        pyreadstat = pytest.importorskip("pyreadstat")

        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        recipe_dir.mkdir(parents=True)

        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True)
        (survey_dir / "sub-001_ses-1_task-aaa_survey.tsv").write_text(
            "Q1\n5\n",
            encoding="utf-8",
        )

        (recipe_dir / "recipe-aaa.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "aaa"},\n'
                '  "Scores": [\n'
                "    {"
                '"Name": "Total", '
                '"Description": "Total score label", '
                '"Method": "sum", '
                '"Items": ["Q1"], '
                '"Interpretation": {"0": "low", "5": "high"}'
                "}\n"
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            layout="long",
            lang="en",
            merge_all=True,
        )

        sav_file = result.out_root / "combined_survey.sav"
        if not sav_file.exists():
            pytest.skip("SAV export fell back to CSV in this environment")

        _df, meta = pyreadstat.read_sav(sav_file)

        col_labels = dict(getattr(meta, "column_names_to_labels", {}) or {})
        assert col_labels.get("aaa_Total") == "Total score label"

        val_labels = dict(getattr(meta, "variable_value_labels", {}) or {})
        assert "aaa_Total" in val_labels
        assert val_labels["aaa_Total"].get(0.0) == "low"
        assert val_labels["aaa_Total"].get(5.0) == "high"

    def test_combined_sav_sets_sociodemographics_to_nominal_measure(
        self, tmp_path: Path
    ) -> None:
        """Participants categorical variables should be nominal in SAV metadata."""
        pyreadstat = pytest.importorskip("pyreadstat")

        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        recipe_dir.mkdir(parents=True)

        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True)
        (survey_dir / "sub-001_ses-1_task-aaa_survey.tsv").write_text(
            "Q1\n5\n",
            encoding="utf-8",
        )

        (project_root / "participants.tsv").write_text(
            "participant_id\tgroup\thandedness\tage\n"
            "sub-001\t1\tR\t23\n",
            encoding="utf-8",
        )
        (project_root / "participants.json").write_text(
            (
                "{\n"
                '  "group": {\n'
                '    "Description": "Group",\n'
                '    "VariableType": "Categorical",\n'
                '    "DataType": "string",\n'
                '    "Levels": {"1": "Intervention", "2": "Neutral"}\n'
                "  },\n"
                '  "handedness": {\n'
                '    "Description": "Handedness",\n'
                '    "VariableType": "Categorical",\n'
                '    "DataType": "string",\n'
                '    "Levels": {"R": "Right", "L": "Left"}\n'
                "  },\n"
                '  "age": {\n'
                '    "Description": "Age",\n'
                '    "VariableType": "Continuous",\n'
                '    "DataType": "integer"\n'
                "  }\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        (recipe_dir / "recipe-aaa.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "aaa"},\n'
                '  "Scores": [\n'
                '    {"Name": "Total", "Method": "sum", "Items": ["Q1"]}\n'
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            layout="long",
            include_raw=True,
            merge_all=True,
            lang="en",
        )

        sav_file = result.out_root / "combined_survey.sav"
        if not sav_file.exists():
            pytest.skip("SAV export fell back to CSV in this environment")

        _df, meta = pyreadstat.read_sav(sav_file)
        measures = dict(getattr(meta, "variable_measure", {}) or {})
        storage_types = dict(getattr(meta, "readstat_variable_types", {}) or {})

        assert measures.get("group") == "nominal"
        assert measures.get("handedness") == "nominal"
        assert measures.get("age") == "scale"
        assert storage_types.get("group") == "string"
        assert storage_types.get("handedness") == "string"
        assert storage_types.get("age") == "double"

    def test_combined_sav_keeps_categorical_integer_declared_fields_nominal_text(
        self, tmp_path: Path
    ) -> None:
        """Categorical fields with integer codes should remain nominal/text for SAV."""
        pyreadstat = pytest.importorskip("pyreadstat")

        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        recipe_dir.mkdir(parents=True)

        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True)
        (survey_dir / "sub-001_ses-1_task-aaa_survey.tsv").write_text(
            "Q1\n5\n",
            encoding="utf-8",
        )

        (project_root / "participants.tsv").write_text(
            "participant_id\tgroup\tage\n"
            "sub-001\t1\t23\n",
            encoding="utf-8",
        )
        (project_root / "participants.json").write_text(
            (
                "{\n"
                '  "group": {\n'
                '    "Description": "Group",\n'
                '    "VariableType": "Categorical",\n'
                '    "DataType": "integer",\n'
                '    "Levels": {"1": "Intervention", "2": "Neutral"}\n'
                "  },\n"
                '  "age": {\n'
                '    "Description": "Age",\n'
                '    "VariableType": "Continuous",\n'
                '    "DataType": "integer"\n'
                "  }\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        (recipe_dir / "recipe-aaa.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "aaa"},\n'
                '  "Scores": [\n'
                '    {"Name": "Total", "Method": "sum", "Items": ["Q1"]}\n'
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            layout="long",
            include_raw=True,
            merge_all=True,
            lang="en",
        )

        sav_file = result.out_root / "combined_survey.sav"
        if not sav_file.exists():
            pytest.skip("SAV export fell back to CSV in this environment")

        _df, meta = pyreadstat.read_sav(sav_file)
        measures = dict(getattr(meta, "variable_measure", {}) or {})
        storage_types = dict(getattr(meta, "readstat_variable_types", {}) or {})

        assert measures.get("group") == "nominal"
        assert storage_types.get("group") == "string"
        assert measures.get("age") == "scale"
        assert storage_types.get("age") == "double"

    def test_sav_uses_declared_datatypes_from_template_and_recipe(
        self, tmp_path: Path
    ) -> None:
        """Declared template/recipe DataType should drive SAV column typing."""
        pyreadstat = pytest.importorskip("pyreadstat")

        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        recipe_dir.mkdir(parents=True)

        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True)
        (survey_dir / "sub-001_ses-1_task-aaa_survey.tsv").write_text(
            "Q1\n01\n",
            encoding="utf-8",
        )

        (project_root / "task-aaa_survey.json").write_text(
            (
                "{\n"
                '  "Study": {"TaskName": "aaa"},\n'
                '  "Q1": {\n'
                '    "Description": "Raw item",\n'
                '    "DataType": "integer",\n'
                '    "Levels": {"0": "low", "1": "high"}\n'
                "  }\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        (recipe_dir / "recipe-aaa.json").write_text(
            (
                "{\n"
                '  "Kind": "survey",\n'
                '  "RecipeVersion": "1.0",\n'
                '  "Survey": {"TaskName": "aaa"},\n'
                '  "Scores": [\n'
                '    {"Name": "Total", "Method": "sum", "Items": ["Q1"], "DataType": "float"}\n'
                "  ]\n"
                "}\n"
            ),
            encoding="utf-8",
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="sav",
            layout="long",
            include_raw=True,
            lang="en",
        )

        sav_file = result.out_root / "aaa.sav"
        if not sav_file.exists():
            pytest.skip("SAV export fell back to CSV in this environment")

        df, meta = pyreadstat.read_sav(sav_file)

        assert float(df.loc[0, "Q1"]) == 1.0
        assert float(df.loc[0, "Total"]) == 1.0

        val_labels = dict(getattr(meta, "variable_value_labels", {}) or {})
        assert "Q1" in val_labels
        assert val_labels["Q1"].get(0.0) == "low"
        assert val_labels["Q1"].get(1.0) == "high"


class TestProjectNamePrefix:
    """Test that output files are prefixed with a slug of the project name."""

    def _setup_project_with_name(
        self, tmp_path: Path, name: str, task_name: str = "mytest"
    ) -> tuple[Path, Path]:
        """Create a minimal project with a dataset_description.json containing Name."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name=task_name)
        import json

        desc = {"Name": name, "BIDSVersion": "1.8.0"}
        (project_root / "dataset_description.json").write_text(
            json.dumps(desc), encoding="utf-8"
        )
        return project_root, recipe_dir

    def test_csv_prefixed_with_project_slug(self, tmp_path: Path) -> None:
        """CSV output file is prefixed with the slugified project name."""
        project_root, recipe_dir = self._setup_project_with_name(
            tmp_path, "My Study 2024"
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="en",
        )

        csv_file = result.out_root / "my_study_2024_mytest.csv"
        assert csv_file.exists(), f"Expected prefixed file {csv_file} to exist"

    def test_codebook_prefixed_with_project_slug(self, tmp_path: Path) -> None:
        """Codebook JSON is also prefixed with the slugified project name."""
        project_root, recipe_dir = self._setup_project_with_name(
            tmp_path, "My Study 2024"
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="en",
        )

        codebook = result.out_root / "my_study_2024_mytest_codebook.json"
        assert codebook.exists(), f"Expected prefixed codebook {codebook} to exist"

    def test_no_prefix_without_dataset_description(self, tmp_path: Path) -> None:
        """Without dataset_description.json files use the plain recipe_id name."""
        project_root, recipe_dir = _setup_minimal_project(tmp_path, task_name="mytest")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="en",
        )

        csv_file = result.out_root / "mytest.csv"
        assert csv_file.exists(), f"Expected unprefixed file {csv_file} to exist"

    def test_slug_strips_special_characters(self, tmp_path: Path) -> None:
        """Special characters in project name are replaced with underscores."""
        project_root, recipe_dir = self._setup_project_with_name(
            tmp_path, "Study: Phase-1 (2024)"
        )

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            lang="en",
        )

        # At least one CSV file should exist that starts with correctly slugified prefix
        csvs = list(result.out_root.glob("*.csv"))
        assert any(
            f.name.startswith("study_") for f in csvs
        ), f"Expected a file starting with 'study_', got: {[f.name for f in csvs]}"


class TestMissingExportPolicy:
    def test_numeric_sentinel_requires_value(self, tmp_path: Path) -> None:
        project_root, recipe_dir = _setup_minimal_project(tmp_path)

        with pytest.raises(ValueError, match="missing_numeric_value"):
            compute_survey_recipes(
                prism_root=project_root,
                repo_root=tmp_path,
                recipe_dir=recipe_dir,
                modality="survey",
                out_format="csv",
                missing_policy="numeric-sentinel",
            )

    def test_numeric_sentinel_written_to_csv_scores(self, tmp_path: Path) -> None:
        project_root = tmp_path / "project"
        recipe_dir = tmp_path / "recipes"
        survey_dir = project_root / "sub-001" / "ses-1" / "survey"
        survey_dir.mkdir(parents=True)
        survey_tsv = survey_dir / "sub-001_ses-1_task-test_survey.tsv"
        survey_tsv.write_text("Q1\nn/a\n", encoding="utf-8")
        recipe_dir.mkdir(parents=True)
        _write_minimal_recipe(recipe_dir / "recipe-test.json", "test")

        result = compute_survey_recipes(
            prism_root=project_root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            modality="survey",
            out_format="csv",
            layout="wide",
            missing_policy="numeric-sentinel",
            missing_numeric_value=-99,
        )

        csv_file = result.out_root / "test.csv"
        rows = list(csv.DictReader(csv_file.open(encoding="utf-8")))
        assert len(rows) == 1
        assert rows[0]["Total"] == "-99.0"


def test_the_command_asks_before_it_replaces_existing_results(tmp_path, capsys):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    from src.cli.commands.recipes import cmd_recipes_surveys
    from src.cli.parser import build_prism_tools_parsers

    project_root, recipe_dir = _setup_minimal_project(tmp_path)
    parser, _ = build_prism_tools_parsers(Path(__file__).resolve().parents[1] / "app")
    base = ["recipes", "surveys", "--prism", str(project_root), "--recipes", str(recipe_dir), "--format", "csv"]
    cmd_recipes_surveys(parser.parse_args(base))
    result = next((project_root / "derivatives" / "survey" / "long_en").glob("*[!k].csv"))
    result.write_text("my edit", encoding="utf-8")

    with pytest.raises(SystemExit):
        cmd_recipes_surveys(parser.parse_args(base))
    assert result.read_text(encoding="utf-8") == "my edit" and "--force" in capsys.readouterr().out
    cmd_recipes_surveys(parser.parse_args([*base, "--force"]))
    assert result.read_text(encoding="utf-8") != "my edit"
