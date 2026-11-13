"""`recipes migrate-reversed`: copy a template's Reversed items into its recipe's Transforms.Invert.

A reversal must never be lost or guessed: items without one clear scale are reported, never written.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from src.recipe_validation import validate_recipe  # noqa: E402
from src.reversed_migration import build_invert_transform, migrate_library, migrate_reversed  # noqa: E402


def _item(reversed_=False, lo=1, hi=4, **extra):
    item = {"Description": {"en": "x"}, "Reversed": reversed_}
    if lo is not None:
        item.update(MinValue=lo, MaxValue=hi)
    item.update(extra)
    return item


def _template(tmp_path, items, task="ads"):
    path = tmp_path / "templates" / f"survey-{task}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"Technical": {}, "Study": {"TaskName": task}, **items}), encoding="utf-8")
    return path


def _recipe(tmp_path, transforms=None, task="ads"):
    recipe = {
        "RecipeVersion": "1.0.0",
        "Kind": "survey",
        "Survey": {"Name": "ADS", "TaskName": task},
        "Scores": [{"Name": "Total", "Items": ["ADS01", "ADS02"], "Method": "sum"}],
    }
    if transforms is not None:
        recipe["Transforms"] = transforms
    path = tmp_path / "recipes" / f"recipe-{task}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


ADS_ITEMS = {"ADS01": _item(), "ADS02": _item(True), "ADS03": _item(), "ADS05": _item(True)}


def test_a_adds_reversed_items_with_their_scale(tmp_path):
    tpl, rec = _template(tmp_path, ADS_ITEMS), _recipe(tmp_path)
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert result["task"] == "ads"
    assert result["added"] == ["ADS02", "ADS05"]
    assert result["already"] == [] and result["no_scale"] == []
    recipe = _load(rec)
    assert recipe["Transforms"]["Invert"] == {"Scale": {"min": 1, "max": 4}, "Items": ["ADS02", "ADS05"]}
    assert validate_recipe(recipe, known_items=set(ADS_ITEMS)) == []


def test_b_merges_into_existing_invert_without_duplicates(tmp_path):
    tpl = _template(tmp_path, ADS_ITEMS)
    rec = _recipe(tmp_path, {"Invert": {"Items": ["ADS02"], "Scale": {"min": 1, "max": 4}, "Note": "kept"}, "Derived": []})
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert result["already"] == ["ADS02"] and result["added"] == ["ADS05"]
    transforms = _load(rec)["Transforms"]
    assert transforms["Invert"] == {"Items": ["ADS02", "ADS05"], "Scale": {"min": 1, "max": 4}, "Note": "kept"}
    assert transforms["Derived"] == []


def test_b_keeps_existing_items_the_template_does_not_mark(tmp_path):
    tpl = _template(tmp_path, ADS_ITEMS)
    rec = _recipe(tmp_path, {"Invert": {"Items": ["ADS03"], "Scale": {"min": 1, "max": 4}}})
    migrate_reversed(tpl, rec, dry_run=False)
    assert _load(rec)["Transforms"]["Invert"]["Items"] == ["ADS03", "ADS02", "ADS05"]


def test_b_scale_conflict_writes_nothing(tmp_path):
    tpl = _template(tmp_path, ADS_ITEMS)
    rec = _recipe(tmp_path, {"Invert": {"Items": ["ADS02"], "Scale": {"min": 0, "max": 3}}})
    before = rec.read_bytes()
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert result["scale_conflict"] == ["ADS02"]
    assert rec.read_bytes() == before


def test_b_new_item_with_another_range_gets_an_item_scale(tmp_path):
    items = {"ADS01": _item(), "ADS02": _item(True), "ADS05": _item(True, 0, 3)}
    tpl = _template(tmp_path, items)
    rec = _recipe(tmp_path, {"Invert": {"Items": ["ADS02"], "Scale": {"min": 1, "max": 4}}})
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert result["added"] == ["ADS05"] and not result.get("scale_conflict")
    invert = _load(rec)["Transforms"]["Invert"]
    assert invert["Scale"] == {"min": 1, "max": 4}
    assert invert["ItemScales"] == {"ADS05": {"min": 0, "max": 3}}


def test_c_second_run_is_byte_identical(tmp_path):
    tpl, rec = _template(tmp_path, ADS_ITEMS), _recipe(tmp_path)
    migrate_reversed(tpl, rec, dry_run=False)
    first = rec.read_bytes()
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert rec.read_bytes() == first
    assert result["added"] == [] and result["already"] == ["ADS02", "ADS05"]


def test_d_item_without_scale_is_reported_not_written(tmp_path):
    items = {"ADS01": _item(), "ADS02": _item(True), "ADS05": _item(True, lo=None)}
    tpl, rec = _template(tmp_path, items), _recipe(tmp_path)
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert result["added"] == ["ADS02"] and result["no_scale"] == ["ADS05"]
    assert _load(rec)["Transforms"]["Invert"]["Items"] == ["ADS02"]


def test_d_item_with_different_variant_ranges_is_ambiguous(tmp_path):
    variants = [
        {"VariantID": "likert", "MinValue": 1, "MaxValue": 5},
        {"VariantID": "vas", "MinValue": 0, "MaxValue": 100},
    ]
    items = {"ADS02": _item(True, 1, 5, VariantScales=variants)}
    tpl, rec = _template(tmp_path, items), _recipe(tmp_path)
    before = rec.read_bytes()
    result = migrate_reversed(tpl, rec, dry_run=False)
    assert result["no_scale"] == ["ADS02"] and result["ambiguous_scale"] == ["ADS02"]
    assert rec.read_bytes() == before


def test_d_variant_ranges_that_agree_are_one_scale(tmp_path):
    variants = [{"VariantID": "short", "MinValue": 1, "MaxValue": 5}]
    tpl, rec = _template(tmp_path, {"ADS02": _item(True, 1, 5, VariantScales=variants)}), _recipe(tmp_path)
    assert migrate_reversed(tpl, rec, dry_run=False)["added"] == ["ADS02"]


def test_e_dry_run_writes_nothing(tmp_path):
    tpl, rec = _template(tmp_path, ADS_ITEMS), _recipe(tmp_path)
    before = rec.read_bytes()
    assert migrate_reversed(tpl, rec, dry_run=True)["added"] == ["ADS02", "ADS05"]
    assert rec.read_bytes() == before


def test_f_library_reports_task_without_recipe(tmp_path):
    _template(tmp_path, ADS_ITEMS)
    _template(tmp_path, {"PSS01": _item(True)}, task="pss")
    _template(tmp_path, {"X01": _item()}, task="plain")
    _recipe(tmp_path)
    results = migrate_library(tmp_path / "templates", tmp_path / "recipes", dry_run=True)
    by_task = {r["task"]: r for r in results}
    assert by_task["pss"] == {"task": "pss", "no_recipe": ["PSS01"]}
    assert by_task["ads"]["added"] == ["ADS02", "ADS05"]
    assert "plain" not in by_task
    assert not (tmp_path / "recipes" / "recipe-pss.json").exists()


def test_cli_dry_run_by_default_and_apply_writes(tmp_path, capsys):
    from src.cli.commands.recipes import cmd_recipes_migrate_reversed

    _template(tmp_path, ADS_ITEMS)
    rec = _recipe(tmp_path)
    before = rec.read_bytes()
    args = SimpleNamespace(templates=str(tmp_path / "templates"), recipes=str(tmp_path / "recipes"), apply=False)
    cmd_recipes_migrate_reversed(args)
    out = capsys.readouterr().out
    assert "ADS02" in out and "dry run" in out.lower()
    assert rec.read_bytes() == before
    cmd_recipes_migrate_reversed(SimpleNamespace(**{**vars(args), "apply": True}))
    assert _load(rec)["Transforms"]["Invert"]["Items"] == ["ADS02", "ADS05"]


# Same cases as app/static/js/modules/recipe-builder/scale-fallback.test.js (buildInvertTransform).
def test_build_invert_shared_scale():
    ranges = {"A": {"min": 1, "max": 5}, "B": {"min": 1, "max": 5}}
    assert build_invert_transform(["A", "B"], ranges.get) == ({"Scale": {"min": 1, "max": 5}, "Items": ["A", "B"]}, [])


def test_build_invert_item_scales_when_ranges_differ():
    ranges = {"A": {"min": 1, "max": 5}, "B": {"min": 0, "max": 4}}
    transform, _ = build_invert_transform(["A", "B"], ranges.get)
    assert transform["ItemScales"] == ranges


def test_build_invert_never_fabricates_a_range():
    transform, missing = build_invert_transform(["A", "B"], {"A": {"min": 1, "max": 5}}.get)
    assert transform["Items"] == ["A"] and missing == ["B"]
    assert build_invert_transform(["A", "B"], lambda _id: None) == (None, ["A", "B"])
    assert build_invert_transform([], lambda _id: None) == (None, [])
