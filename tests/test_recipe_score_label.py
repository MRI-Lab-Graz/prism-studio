"""Recipe Scores[].Label: per-language names; the methods text reads subscales from the recipe."""

import importlib
import json
import sys
from pathlib import Path

import jsonschema

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

from src.recipe_validation import validate_recipe  # noqa: E402
from src.recipes_surveys import score_label  # noqa: E402

generate_full_methods = importlib.import_module("src.reporting").generate_full_methods
SCHEMA = json.loads((REPO / "app/schemas/stable/recipe.survey.schema.json").read_text(encoding="utf-8"))


def _score(name, label=None):
    s = {"Name": name, "Method": "sum", "Items": ["a", "b"], "Range": {"min": 0, "max": 4}}
    if label is not None:
        s["Label"] = label
    return s


def _recipe(*scores):
    return {"Kind": "survey", "RecipeVersion": "1.0", "Survey": {"Name": "Tipi", "TaskName": "tipi"}, "Scores": list(scores)}


def test_label_falls_back_to_name_without_label():
    assert score_label({"Name": "tipi_extraversion"}, "de") == "tipi_extraversion"


def test_label_language_then_en():
    s = {"Name": "x", "Label": {"en": "Extraversion", "de": "Extraversion (D)"}}
    assert score_label(s, "de") == "Extraversion (D)"
    assert score_label(s, "fr") == "Extraversion"


def test_label_without_en_or_blank_falls_back_to_name():
    assert score_label({"Name": "x", "Label": {"de": "Nur"}}, "fr") == "x"
    assert score_label({"Name": "x", "Label": {"en": ""}}, "en") == "x"


def test_schema_requires_en_in_label():
    ok = _recipe(_score("x", {"en": "X"}))
    jsonschema.validate(ok, SCHEMA)
    bad = _recipe(_score("x", {"de": "Nur"}))
    try:
        jsonschema.validate(bad, SCHEMA)
    except jsonschema.ValidationError:
        pass
    else:
        raise AssertionError("Label without en must fail the schema")


def test_validate_recipe_rejects_label_without_en_and_accepts_good():
    assert validate_recipe(_recipe(_score("x", {"en": "X", "de": "Y"}))) == []
    assert any("Label" in e for e in validate_recipe(_recipe(_score("x", {"de": "Nur"}))))
    assert validate_recipe(_recipe(_score("x"))) == []


def _methods(recipe_scores, lang="en", subscales=None):
    study = {"TaskName": {"en": "Tipi"}}
    if subscales is not None:
        study["Subscales"] = subscales
    processing = {"recipes": [{"task": "tipi", "scores": [s["Name"] for s in recipe_scores], "score_defs": recipe_scores}]}
    return generate_full_methods(
        {"TaskDefinitions": {"tipi": {"modality": "survey"}}},
        None,
        {"tipi": {"Study": study}},
        continuous=True,
        lang=lang,
        processing=processing,
    )[0]


def test_methods_lists_recipe_labels_not_template_subscales():
    scores = [_score("ext", {"en": "Extraversion", "de": "Extraversion"}), _score("agr", {"en": "Agreeableness"})]
    md = _methods(scores, subscales=["Old"])
    assert "The instrument has the subscales: Extraversion, Agreeableness." in md
    assert "Old" not in md


def test_methods_label_falls_back_to_name_and_never_none():
    md = _methods([_score("ext"), _score("agr", {"en": "Agreeableness"})])
    assert "The instrument has the subscales: ext, Agreeableness." in md
    assert "None" not in md


def test_methods_no_sentence_for_single_score_or_without_recipe():
    assert "subscales" not in _methods([_score("total", {"en": "Total"})], subscales=["Old"])
    md = generate_full_methods(
        {"TaskDefinitions": {"tipi": {"modality": "survey"}}}, None,
        {"tipi": {"Study": {"TaskName": {"en": "Tipi"}, "Subscales": ["Old"]}}}, continuous=True)[0]
    assert "subscales" not in md
