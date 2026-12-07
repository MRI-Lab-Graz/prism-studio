"""Faults found in the review of the conditional-questions branch."""

import defusedxml.ElementTree as DET

from tests.test_limesurvey_conditions_export import _export, _item, _relevance
from tests.test_limesurvey_export_q_regroup import _lss, _rows, _template_file

from src.converters.limesurvey import _build_questionnaires
from src.limesurvey_exporter import generate_lss
from src.survey_answer_codes import apply_answer_numbers


def _cell(parent, sub, **extra):
    return _item(sub, LimeSurvey={"columnName": f"{parent}[{sub}]"}, **extra)


def _titles(root):
    return [q.findtext("title") for q in root.findall("questions/rows/row")]


def test_no_two_questions_get_the_same_code(tmp_path):
    root = _export(tmp_path, {
        "a": _cell("THQ", "a"), "b": _cell("THQ", "b"), "X": _item("x"),
        "c": _cell("THQ", "c"), "d": _cell("THQ", "d"),
    })
    titles = _titles(root)
    assert len(titles) == len(set(titles)), titles


def test_condition_on_the_other_answer_is_exported(tmp_path):
    root = _export(tmp_path, {
        "q": _item("Which?", {"1": "a", "2": "b"}, OtherOption={"enabled": True}),
        "r": _item("Say more", Relevance='q == "-oth-"'),
    })
    assert _relevance(root, "r") == '((q.NAOK == "-oth-"))'


def test_the_help_of_short_texts_survives_a_round_trip(tmp_path):
    source = _lss().replace(
        b"<qid><![CDATA[20]]></qid><question><![CDATA[]]></question>",
        b"<qid><![CDATA[20]]></qid><question><![CDATA[Before age 18?]]></question><help><![CDATA[Count each.]]></help>",
    )
    assert b"Before age 18?" in source
    [(_info, template)] = _build_questionnaires(source, "survey")[1]
    path, _ = _template_file(tmp_path, template)
    xml = generate_lss([str(path)], language="en", matrix_mode=False)
    assert "Count each." in [r.findtext("help") for r in DET.fromstring(xml).findall("question_l10ns/rows/row")]


def test_rows_with_one_shared_condition_are_one_matrix(tmp_path):
    levels = {"1": "yes", "2": "no"}
    root = _export(tmp_path, {
        "gate": _item("Gate", {"1": "y", "2": "n", "3": "m"}),
        "m1": _item("one", levels, Relevance="gate == 1"),
        "m2": _item("two", levels, Relevance="gate == 1"),
        "m3": _item("other condition", levels, Relevance="gate == 2"),
    }, matrix=True)
    rows = {q.findtext("title"): (q.findtext("type"), q.findtext("relevance")) for q in root.findall("questions/rows/row")}
    assert rows["Mm1"] == ("F", '((gate.NAOK == "1"))'), rows
    assert rows["m3"] == ("L", '((gate.NAOK == "2"))'), rows


def test_renumbering_rewrites_showwhen_too():
    template = {
        "THQ01": {"Description": {"en": "q"}, "Levels": {"A1": {"en": "a"}, "A2": {"en": "b"}}},
        "f": {"Description": {"en": "f"}, "ConditionalDisplay": {"showWhen": 'THQ01 == "A1"'}},
    }
    apply_answer_numbers(template, {"A1": "1", "A2": "2"})
    assert template["f"]["ConditionalDisplay"]["showWhen"] == "THQ01 == 1"


def _with_stem(source=None):
    source = source or _lss()
    changed = source.replace(
        b"<qid><![CDATA[20]]></qid><question><![CDATA[]]></question>",
        b"<qid><![CDATA[20]]></qid><question><![CDATA[Before age 18?]]></question>",
    )
    assert changed != source
    [(_info, template)] = _build_questionnaires(changed, "survey")[1]
    return template


def test_the_question_above_the_inputs_is_kept_in_its_own_field_and_exported_again(tmp_path):
    template = _with_stem()
    assert template["THQJ01"]["QuestionText"] == {"en": "Before age 18?"}
    assert template["THQJ01"]["Description"] == {"en": "How often?"}
    path, _ = _template_file(tmp_path, template)
    row = _rows(generate_lss([str(path)], language="en", matrix_mode=False))["THQ01J"]
    assert row["text"] == "Before age 18?" and row["subs"][0] == ("THQJ01", "How often?")
    [(_info, back)] = _build_questionnaires(generate_lss([str(path)], language="en", matrix_mode=False).encode(), "survey")[1]
    assert back["THQJ01"]["QuestionText"] == {"en": "Before age 18?"}


def test_an_item_exported_alone_still_shows_its_question(tmp_path):
    root = _export(tmp_path, {"a": _item("Times", QuestionText={"en": "Before age 18?"})})
    assert any("Before age 18? Times" in (r.findtext("question") or "") for r in root.findall("question_l10ns/rows/row"))


def test_removing_a_language_removes_it_from_the_question_text_too():
    from src.template_languages import _text_slots

    template = {"a": {"Description": "x", "QuestionText": {"en": "q", "de": "f"}}}
    assert (template["a"], "QuestionText") in list(_text_slots(template))
