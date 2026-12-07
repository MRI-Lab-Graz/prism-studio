"""A numeric sentinel is written into the .sav as a user-defined missing value, so SPSS leaves it out of statistics."""

import pytest

from src.recipes_surveys import compute_survey_recipes
from tests.test_recipes_anonymize_every_output import _setup_project

pyreadstat = pytest.importorskip("pyreadstat")


def _sav(tmp_path, merge_all, **options):
    project, recipes = _setup_project(tmp_path)
    survey = project / "sub-002" / "ses-1" / "survey" / "sub-002_ses-1_task-wb_survey.tsv"
    survey.write_text("WB01\nn/a\n", encoding="utf-8")
    result = compute_survey_recipes(
        prism_root=project, repo_root=tmp_path, recipe_dir=recipes, out_format="sav",
        include_raw=True, merge_all=merge_all, **options,
    )
    path = result.flat_out_path or next(result.out_root.rglob("*.sav"))
    return pyreadstat.read_sav(str(path), user_missing=True)


@pytest.mark.parametrize("merge_all", [False, True])
def test_the_sentinel_is_a_declared_missing_value_in_the_sav(tmp_path, merge_all):
    df, meta = _sav(tmp_path, merge_all, missing_policy="numeric-sentinel", missing_numeric_value=-99)

    declared = {col: r for col, r in meta.missing_ranges.items() if {"lo": -99.0, "hi": -99.0} in r}
    assert declared and set(declared) <= set(df.columns)
    assert any(df[col].eq(-99).any() for col in declared)


@pytest.mark.parametrize("policy", ["system-missing", "text-na"])
def test_other_policies_declare_no_missing_value(tmp_path, policy):
    _, meta = _sav(tmp_path, False, missing_policy=policy)

    assert not meta.missing_ranges


@pytest.mark.parametrize("merge_all", [False, True])
def test_whole_number_columns_are_shown_without_decimals_in_spss(tmp_path, merge_all):
    _, meta = _sav(tmp_path, merge_all, missing_policy="numeric-sentinel", missing_numeric_value=-99)

    numeric = {col: fmt for col, fmt in meta.original_variable_types.items() if fmt.startswith("F")}
    assert len(numeric) == 2 and all(fmt.endswith(".0") for fmt in numeric.values())


def test_decimal_columns_keep_their_decimals(tmp_path):
    project, recipes = _setup_project(tmp_path)
    for pid, value in (("sub-001", "1.5"), ("sub-002", "2")):
        (project / pid / "ses-1" / "survey" / f"{pid}_ses-1_task-wb_survey.tsv").write_text(
            f"WB01\n{value}\n", encoding="utf-8"
        )
    result = compute_survey_recipes(
        prism_root=project, repo_root=tmp_path, recipe_dir=recipes, out_format="sav", include_raw=True,
    )
    _, meta = pyreadstat.read_sav(str(next(result.out_root.rglob("*.sav"))))

    assert not meta.original_variable_types["WB01"].endswith(".0")


def test_a_value_too_wide_for_an_spss_format_is_left_to_the_default(tmp_path):
    import pandas as pd

    from src.recipes_export_helpers import _build_sav_variable_format

    df = pd.DataFrame({"small": [1.0, 2.0], "huge": [1e300, 1.0]})
    formats = _build_sav_variable_format(df)

    assert "small" in formats and "huge" not in formats
    pyreadstat.write_sav(df, str(tmp_path / "x.sav"), variable_format=formats or None)
