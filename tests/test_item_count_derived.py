"""Study.ItemCount / VariantDefinitions[].ItemCount are derived from the items, never stored."""

import json
from pathlib import Path

from src.converters.limesurvey import _build_prism_template_from_parsed
from src.converters.pavlovia_import import pavlovia_questionnaire
from src.instrument_registry import build_registry_index
from src.template_info import count_items, extract_template_info

ROOT = Path(__file__).resolve().parent.parent


def _three_items(item_count):
    t = {"Technical": {}, "Metadata": {}, "Study": {"TaskName": "x", "ItemCount": item_count}}
    for i in range(3):
        t[f"Q{i}"] = {"Description": "q"}
    return t


def _no_item_count(template):
    assert "ItemCount" not in json.dumps(template)


def test_count_items_ignores_sections_and_non_dicts():
    t = _three_items(99)
    t["I18n"] = {"Languages": ["en"]}
    t["Scoring"] = {}
    t["LimeSurvey"] = {}
    t["Normative"] = {}
    t["Stray"] = "text"
    assert count_items(t) == 3


def test_count_items_by_version():
    t = _three_items(None)
    t["Q0"]["ApplicableVersions"] = ["a"]
    t["Q1"]["ApplicableVersions"] = ["a", "b"]
    assert count_items(t, "a") == 3
    assert count_items(t, "b") == 2  # Q1 plus Q2 (no restriction)


def test_wellbeing_multi_variant_counts():
    t = json.loads((ROOT / "official/library/survey/survey-wellbeing-multi.json").read_text(encoding="utf-8"))
    assert [count_items(t, v) for v in ("10-likert", "7-likert", "10-vas")] == [10, 7, 10]


def test_listing_shows_real_count_not_stored_one(tmp_path):
    p = tmp_path / "survey-x.json"
    p.write_text(json.dumps(_three_items(99)), encoding="utf-8")
    info = extract_template_info(str(p), "survey-x.json")
    assert info["study"]["ItemCount"] == 3


def test_registry_variants_show_real_count(tmp_path):
    t = _three_items(99)
    t["Study"]["VariantDefinitions"] = [{"VariantID": "a", "ItemCount": 50, "ScaleType": "likert"}]
    t["Q0"]["ApplicableVersions"] = ["a"]
    t["Q1"]["ApplicableVersions"] = ["b"]
    (tmp_path / "survey-x.json").write_text(json.dumps(t), encoding="utf-8")
    inst = build_registry_index(tmp_path)["Instruments"]["x"]
    assert inst["Variants"][0]["ItemCount"] == 2


def test_limesurvey_import_writes_no_item_count():
    t = _build_prism_template_from_parsed({}, {}, ["en"], "en", "lsq")
    _no_item_count(t)


def test_pavlovia_import_writes_no_item_count():
    t, _ = pavlovia_questionnaire(
        {"pages": [{"name": "p", "elements": [{"type": "text", "name": "a", "title": "A"}]}]}, "p1"
    )
    _no_item_count(t)


# --- the methods text reads the derived count ---------------------------------------------------


def _methods_text(tmp_path, template):
    from app.src.reporting import generate_methods_text

    lib = tmp_path / "survey-x.json"
    lib.write_text(json.dumps(template), encoding="utf-8")
    out = tmp_path / "methods.md"
    generate_methods_text([lib], str(out))
    return out.read_text(encoding="utf-8")


def test_methods_text_derives_count_not_stored(tmp_path):
    text = _methods_text(tmp_path, _three_items(99))
    assert "99" not in text
    assert text.count("Item count: 3.") == 1


def test_methods_text_new_template_gets_count_once(tmp_path):
    t = _three_items(None)
    del t["Study"]["ItemCount"]
    assert _methods_text(tmp_path, t).count("Item count: 3.") == 1


def test_methods_opening_states_count_without_repeating_sentence():
    from app.src.reporting import _instrument_additional_metadata

    assert not [s for s in _instrument_additional_metadata({"ItemCount": 99}) if "Item count" in s]


def test_count_items_skips_alias_maps_and_meta():
    t = _three_items(None)
    t["_aliases"] = {"Q0": "Q1"}
    t["_reverse_aliases"] = {"Q1": ["Q0"]}
    t["_prismmeta"] = {}
    t["@context"] = {}
    assert count_items(t) == 3


def test_template_sections_defined_once():
    from src.converters import template_import
    from src import template_info

    assert template_import.TEMPLATE_SECTIONS is template_info.TEMPLATE_SECTIONS


def test_no_reader_of_number_of_items():
    import subprocess

    out = subprocess.run(["grep", "-rn", "--include=*.py", "NumberOfItems", "src", "app/src"], cwd=ROOT, capture_output=True, text=True).stdout
    assert all("template_validator.py" in line for line in out.splitlines()), out
