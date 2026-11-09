"""A PRISM Relevance is exported with the codes the survey itself uses (question codes, written
answer codes), never with LimeSurvey question IDs that do not survive a re-import."""

import logging
import sys
from pathlib import Path

import defusedxml.ElementTree as DET
import pytest

from tests.template_fixtures import dump_complete

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from src.limesurvey_exporter import generate_lss, generate_lss_from_customization  # noqa: E402
from src.survey_customizer import build_customizer_groups  # noqa: E402


def _item(text, levels=None, **extra):
    item = {"Description": {"en": text}, **extra}
    if levels:
        item["Levels"] = {k: {"en": v} for k, v in levels.items()}
    else:
        item["DataType"] = "string"
    return item


def _export(tmp_path, template, matrix=False):
    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"}, **template}), encoding="utf-8")
    return DET.fromstring(generate_lss([str(path)], language="en", matrix_mode=matrix))


def _relevance(root, title):
    return next(q.findtext("relevance") for q in root.findall("questions/rows/row") if q.findtext("title") == title)


def _answer_codes(root, title):
    qid = next(q.findtext("qid") for q in root.findall("questions/rows/row") if q.findtext("title") == title)
    return [a.findtext("code") for a in root.findall("answers/rows/row") if a.findtext("qid") == qid]


def test_condition_is_written_with_codes_not_question_ids(tmp_path):
    root = _export(tmp_path, {
        "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
        "THQ02": _item("Which?", Relevance="THQ01 == 1"),
    })
    assert _relevance(root, "THQ02") == '((THQ01.NAOK == "1"))'
    assert "1" in _answer_codes(root, "THQ01")


def test_shortened_answer_code_is_used_in_condition(tmp_path):
    root = _export(tmp_path, {
        "THQ01": _item("Vision", {"normal": "normal", "corrected_glasses": "glasses"}),
        "THQ02": _item("Strength?", Relevance='THQ01 == "corrected_glasses"'),
    })
    assert "cores" in _answer_codes(root, "THQ01")  # _sanitize_answer_code: first 3 + last 2 characters
    assert _relevance(root, "THQ02") == '((THQ01.NAOK == "cores"))'


def test_old_raw_reference_is_reported_and_always_shown(tmp_path, caplog):
    expr = '693582X59737X795583.NAOK == "A1"'
    with caplog.at_level(logging.WARNING):
        root = _export(tmp_path, {
            "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
            "THQ02": _item("Which?", Relevance=expr),
        })
    assert _relevance(root, "THQ02") == "1"
    assert any(f"THQ02: {expr}" in r.getMessage() for r in caplog.records)


def test_condition_referencing_a_later_item_is_reported(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        root = _export(tmp_path, {
            "THQ02": _item("Which?", Relevance="THQ01 == 1"),
            "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
        })
    assert _relevance(root, "THQ02") == "1"
    assert any("THQ02: THQ01 == 1" in r.getMessage() for r in caplog.records)


def test_condition_on_matrix_row(tmp_path):
    root = _export(tmp_path, {
        "THQ01": _item("First", {"1": "yes", "2": "no"}),
        "THQ02": _item("Second", {"1": "yes", "2": "no"}),
        "THQ03": _item("Why?", Relevance="THQ02 == 2"),
    }, matrix=True)
    assert _relevance(root, "THQ03") == '((MTHQ01_THQ02.NAOK == "2"))'


@pytest.mark.parametrize("exporter", ["quick", "customizer"])
def test_round_trip_import_export_import_keeps_relevance_and_item_count(tmp_path, exporter):
    from src.converters.limesurvey import _build_questionnaires
    from tests.test_limesurvey_conditions_import import COND, _lss

    def items(template):
        return {k: v for k, v in template.items() if isinstance(v, dict) and "Description" in v}

    [(_info, first)] = _build_questionnaires(_lss(COND), "survey")[1]
    path = tmp_path / "survey-thq.json"
    path.write_text(dump_complete({**first, "Study": {**first.get("Study", {}), "TaskName": "thq"}}), encoding="utf-8")
    if exporter == "quick":
        xml = generate_lss([str(path)], language="en", matrix_mode=False)
    else:
        xml = generate_lss_from_customization(build_customizer_groups([{"path": str(path)}], "en"), matrix_mode=False)
    [(_info, second)] = _build_questionnaires(xml.encode(), "survey")[1]

    assert set(items(second)) == set(items(first))
    for key in ("THQJ01", "THQJ02"):
        assert second[key]["Relevance"] == first[key]["Relevance"] == 'THQ01 == "A1"'
