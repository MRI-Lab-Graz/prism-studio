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


def test_old_raw_reference_is_reported_and_passed_through(tmp_path, caplog):
    expr = '693582X59737X795583.NAOK == "A1"'
    with caplog.at_level(logging.WARNING):
        root = _export(tmp_path, {
            "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
            "THQ02": _item("Which?", Relevance=expr),
        })
    assert _relevance(root, "THQ02") == expr  # passed through, as before the translator
    assert any(f"THQ02: {expr}" in r.getMessage() for r in caplog.records)


def test_condition_referencing_a_later_item_is_reported(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        root = _export(tmp_path, {
            "THQ02": _item("Which?", Relevance="THQ01 == 1"),
            "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
        })
    assert _relevance(root, "THQ02") == "THQ01 == 1"
    assert any("THQ02: THQ01 == 1" in r.getMessage() for r in caplog.records)


def test_conditional_item_is_never_grouped_into_a_matrix(tmp_path, caplog):
    """A follow-up sharing its trigger's scale stays its own question with its condition."""
    for first_conditional in (False, True):
        with caplog.at_level(logging.WARNING):
            root = _export(tmp_path, {
                "THQ00": _item("Gate", {"1": "yes", "2": "no", "3": "maybe"}),  # own scale: a single question
                "THQ01": _item("First", {"1": "yes", "2": "no"}, **({"Relevance": "THQ00 == 1"} if first_conditional else {})),
                "THQ02": _item("Second", {"1": "yes", "2": "no"}, Relevance="THQ00 == 2"),
            }, matrix=True)
        titles = [q.findtext("title") for q in root.findall("questions/rows/row")]
        assert "THQ02" in titles and _relevance(root, "THQ02") == '((THQ00.NAOK == "2"))'
        if first_conditional:
            assert _relevance(root, "THQ01") == '((THQ00.NAOK == "1"))'
        assert not [r for r in caplog.records if "Condition not translated" in r.getMessage()]


def test_matrix_round_trip_keeps_relevance(tmp_path):
    from src.converters.limesurvey import _build_questionnaires

    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"},
        "THQ01": _item("First", {"1": "yes", "2": "no"}),
        "THQ02": _item("Second", {"1": "yes", "2": "no"}, Relevance="THQ01 == 1"),
    }), encoding="utf-8")
    xml = generate_lss([str(path)], language="en", matrix_mode=True)
    [(_info, back)] = _build_questionnaires(xml.encode(), "survey")[1]
    assert back["THQ02"]["Relevance"] == "THQ01 == 1"


def test_unexported_condition_is_returned_in_warnings(tmp_path):
    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"},
        "THQ02": _item("Which?", Relevance="THQ01 == 1"),
        "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
    }), encoding="utf-8")
    warnings = []
    generate_lss([str(path)], language="en", matrix_mode=False, warnings=warnings)
    assert warnings == ["Condition not translated, written as it is (check it in LimeSurvey): THQ02: THQ01 == 1"]


def test_a_caller_collecting_warnings_does_not_get_them_logged_too(tmp_path, caplog):
    """The CLI prints the collected lines; the log would print each of them a second time."""
    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"},
        "THQ02": _item("Which?", Relevance="THQ01 == 1"),
        "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
    }), encoding="utf-8")
    warnings = []
    with caplog.at_level(logging.WARNING):
        generate_lss([str(path)], language="en", matrix_mode=False, warnings=warnings)
    assert len(warnings) == 1
    assert not [r for r in caplog.records if "Condition not translated" in r.getMessage()]


def test_export_warning_header_is_capped():
    from src.web.utils import warnings_header

    assert warnings_header(["a", "b"]) == "a\nb"
    lines = [f"w{i}" for i in range(25)]
    shown = warnings_header(lines).splitlines()
    assert shown[:20] == lines[:20]
    assert shown[20:] == ["... and 5 more"]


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
    assert '((THQ01.NAOK == "A1"))' in xml
    [(_info, second)] = _build_questionnaires(xml.encode(), "survey")[1]

    assert set(items(second)) == set(items(first))
    for key in ("THQJ01", "THQJ02"):
        assert second[key]["Relevance"] == first[key]["Relevance"] == 'THQ01 == "A1"'


def test_customizer_relevance_override_gives_no_warning(tmp_path):
    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"},
        "THQ02": _item("Which?", Relevance="THQ01 == 1"),  # forward reference: not exportable itself
        "THQ01": _item("Glasses?", {"1": "yes", "2": "no"}),
    }), encoding="utf-8")
    groups = build_customizer_groups([{"path": str(path)}], "en")
    next(q for q in groups[0]["questions"] if q["questionCode"] == "THQ02")["toolOverrides"] = {"relevance": "0"}
    warnings = []
    root = DET.fromstring(generate_lss_from_customization(groups, matrix_mode=False, warnings=warnings))
    assert _relevance(root, "THQ02") == "0"
    assert warnings == []


def test_long_warning_lines_are_shortened_in_the_header():
    from src.web.utils import warnings_header

    [line] = warnings_header(["x" * 5000]).splitlines()
    assert len(line) <= 250 and line.endswith("...")


def test_condition_on_the_other_option_is_reported(tmp_path):
    """LimeSurvey stores the "Other" answer as -oth-, never as a code: such a condition cannot be written."""
    warnings = []
    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"},
        "THQ01": _item("Pick", {"1": "one", "other": "other"}, OtherOption={"enabled": True}),
        "THQ02": _item("Which other?", Relevance='THQ01 == "other"'),
    }), encoding="utf-8")
    root = DET.fromstring(generate_lss([str(path)], language="en", matrix_mode=False, warnings=warnings))
    assert _relevance(root, "THQ02") == 'THQ01 == "other"'
    assert any('THQ02: THQ01 == "other"' in w for w in warnings)


def test_grouping_reads_the_condition_from_the_same_source_as_the_relevance(tmp_path):
    """The customizer keeps a copy of each item; the source file wins for both decisions."""
    path = tmp_path / "survey-cond.json"
    template = {"Study": {"TaskName": "cond"},
        "THQ01": _item("First", {"1": "yes", "2": "no"}),
        "THQ02": _item("Second", {"1": "yes", "2": "no"}),
    }
    path.write_text(dump_complete(template), encoding="utf-8")
    groups = build_customizer_groups([{"path": str(path)}], "en")
    template["THQ02"]["Relevance"] = "THQ01 == 1"  # edited after the customizer loaded it
    path.write_text(dump_complete(template), encoding="utf-8")
    root = DET.fromstring(generate_lss_from_customization(groups, matrix_mode=True))
    assert _relevance(root, "THQ02") == '((THQ01.NAOK == "1"))'


def test_condition_on_a_negative_answer_uses_the_written_code(tmp_path):
    root = _export(tmp_path, {
        "THQ01": _item("Mood", {"-1": "bad", "1": "good"}),
        "THQ02": _item("Why?", Relevance="THQ01 == -1"),
    })
    assert "N1" in _answer_codes(root, "THQ01")
    assert _relevance(root, "THQ02") == '((THQ01.NAOK == "N1"))'


def test_condition_on_a_negative_answer_survives_a_round_trip(tmp_path):
    from src.converters.limesurvey import _build_questionnaires

    path = tmp_path / "survey-cond.json"
    path.write_text(dump_complete({"Study": {"TaskName": "cond"},
        "THQ01": _item("Mood", {"-1": "bad", "1": "good"}),
        "THQ02": _item("Why?", Relevance="THQ01 == -1"),
    }), encoding="utf-8")
    xml = generate_lss([str(path)], language="en", matrix_mode=False)
    [(_info, back)] = _build_questionnaires(xml.encode(), "survey")[1]
    # whatever the answers are called after the import, the condition must name one of them
    value = back["THQ02"]["Relevance"].split("==")[1].strip().strip('"')
    assert value in back["THQ01"]["Levels"], (back["THQ02"]["Relevance"], list(back["THQ01"]["Levels"]))
