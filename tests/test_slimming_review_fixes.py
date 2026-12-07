"""Faults found in the review of the template slimming branch."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

from src.recipe_builder import draft_from_template, save_recipe_to_project  # noqa: E402
from src.reporting import _count_items  # noqa: E402
from src.reversed_migration import migrate_library, migrate_reversed  # noqa: E402
from src.survey_input_checks import collect_multivariant_tasks_from_library  # noqa: E402
from src.template_info import count_items  # noqa: E402
from tests.test_recipe_score_label import _methods, _score  # noqa: E402

ITEM = {"Description": {"en": "q"}, "MinValue": 1, "MaxValue": 4}


def test_count_items_reads_questions_and_items_shapes_and_skips_aliases():
    assert count_items({"Study": {}, "Questions": {"a": ITEM, "b": ITEM, "c": ITEM}}) == 3
    assert count_items({"Study": {}, "Items": [{"ItemID": "a"}, {"ItemID": "b"}]}) == 2
    assert count_items({"Study": {}, "a": ITEM, "b": {"AliasOf": "a"}}) == 1


def test_methods_text_does_not_call_irv_a_subscale():
    irv = {"Name": "IRV", "Method": "irv", "Items": ["a", "b"]}
    assert "subscales" not in _methods([_score("Total"), irv])


def test_methods_count_is_omitted_for_several_forms():
    t = {"Study": {"VariantDefinitions": [{"VariantID": "short"}, {"VariantID": "long"}]}, "a": ITEM, "b": ITEM}
    assert _count_items(t) is None


def _library(tmp_path, recipe_extra):
    (tmp_path / "templates").mkdir()
    (tmp_path / "recipes").mkdir()
    template = {"Technical": {}, "Study": {"TaskName": "ads"}, "A1": {**ITEM, "Reversed": True}, "A2": ITEM}
    (tmp_path / "templates" / "survey-ads.json").write_text(json.dumps(template), encoding="utf-8")
    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"Name": "ADS", "TaskName": "ads"},
        "Scores": [{"Name": "Total", "Items": ["A1", "A2"], "Method": "sum"}],
        **recipe_extra,
    }
    path = tmp_path / "recipes" / "recipe-ads.json"
    path.write_text(json.dumps(recipe, indent=2), encoding="utf-8")
    return tmp_path / "templates" / "survey-ads.json", path


def test_migration_accepts_a_recipe_that_already_uses_participant_variables(tmp_path):
    template, recipe = _library(
        tmp_path, {"Transforms": {"Derived": [{"Name": "x", "Method": "formula", "Formula": "{age}+{A2}", "Items": ["age", "A2"]}]}}
    )
    result = migrate_reversed(template, recipe, dry_run=False)
    assert "invalid" not in result
    assert json.loads(recipe.read_text())["Transforms"]["Invert"]["Items"] == ["A1"]


def test_migration_fails_on_a_missing_folder(tmp_path):
    with pytest.raises(ValueError, match="not found"):
        migrate_library(tmp_path / "nope", tmp_path, dry_run=True)


def test_new_recipe_draft_warns_about_legacy_reversed_items(tmp_path):
    folder = tmp_path / "code" / "library" / "survey"
    folder.mkdir(parents=True)
    (folder / "survey-ads.json").write_text(
        json.dumps({"Technical": {}, "Study": {"TaskName": "ads"}, "A1": {**ITEM, "Reversed": True}}), encoding="utf-8"
    )
    warnings = draft_from_template(tmp_path, "ads")["warnings"]
    assert len(warnings) == 1 and "A1" in warnings[0]


def test_save_trims_labels_and_drops_empty_languages(tmp_path):
    folder = tmp_path / "code" / "library" / "survey"
    folder.mkdir(parents=True)
    (folder / "survey-ads.json").write_text(
        json.dumps({"Technical": {}, "Study": {"TaskName": "ads"}, "A1": ITEM}), encoding="utf-8"
    )
    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"Name": "ADS", "TaskName": "ads"},
        "Scores": [{"Name": "Total", "Items": ["A1"], "Method": "sum", "Label": {"en": " X ", "de": ""}}],
    }
    save_recipe_to_project(str(tmp_path), recipe)
    saved = json.loads((tmp_path / "code" / "recipes" / "survey" / "recipe-ads.json").read_text())
    assert saved["Scores"][0]["Label"] == {"en": "X"}


def test_version_picker_gets_a_derived_item_count_per_form(tmp_path):
    template = {
        "Study": {"TaskName": "x", "Versions": ["s", "l"], "VariantDefinitions": [{"VariantID": "s"}, {"VariantID": "l"}]},
        "a": ITEM,
        "b": {**ITEM, "ApplicableVersions": ["l"]},
    }
    (tmp_path / "survey-x.json").write_text(json.dumps(template), encoding="utf-8")
    defs = collect_multivariant_tasks_from_library(library_dir=tmp_path)["x"]["variant_definitions"]
    assert [d["ItemCount"] for d in defs] == [1, 2]
