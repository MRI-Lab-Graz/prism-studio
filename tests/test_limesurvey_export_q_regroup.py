"""Items imported from one "multiple short texts" question (LimeSurvey type Q) are exported as
that one question again, its items the sub-questions, its condition on the question."""

import sys
from pathlib import Path

import defusedxml.ElementTree as DET
import pytest

from tests.template_fixtures import dump_complete
from tests.test_limesurvey_conditions_import import _row

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from src.converters.limesurvey import _build_questionnaires  # noqa: E402
from src.limesurvey_exporter import generate_lss, generate_lss_from_customization  # noqa: E402
from src.survey_customizer import build_customizer_groups  # noqa: E402

SUBS = ("THQJ01", "THQJ02", "THQJ03")


def _lss():
    questions = [
        _row(qid=10, parent_qid=0, gid=1, type="L", title="THQ01", question_order=1, relevance="1"),
        _row(qid=20, parent_qid=0, gid=1, type="Q", title="THQ01J", question_order=2,
             relevance='((999X1X10.NAOK == "A1"))'),
    ]
    subs = [_row(qid=21 + i, parent_qid=20, gid=1, type="T", title=c, question_order=i + 1, scale_id=0)
            for i, c in enumerate(SUBS)]
    texts = ((10, "Ever?"), (20, ""), (21, "How often?"), (22, "At what age?"), (23, "Describe:"))
    l10n = [_row(qid=q, question=t, language="en") for q, t in texts]
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<document><LimeSurveyDocType>Survey</LimeSurveyDocType><DBVersion>636</DBVersion>
 <languages><language>en</language></languages>
 <surveys><rows>{_row(sid=999, language="en")}</rows></surveys>
 <groups><rows>{_row(gid=1, group_order=1)}</rows></groups>
 <group_l10ns><rows>{_row(gid=1, group_name="Thq", language="en")}</rows></group_l10ns>
 <questions><rows>{"".join(questions)}</rows></questions>
 <subquestions><rows>{"".join(subs)}</rows></subquestions>
 <question_l10ns><rows>{"".join(l10n)}</rows></question_l10ns>
 <answers><rows>{_row(aid=1, qid=10, code="A1", sortorder=1, scale_id=0)}{_row(aid=2, qid=10, code="A2", sortorder=2, scale_id=0)}</rows></answers>
 <answer_l10ns><rows>{_row(aid=1, answer="yes", language="en")}{_row(aid=2, answer="no", language="en")}</rows></answer_l10ns>
</document>""".encode()


def _template_file(tmp_path, template=None):
    if template is None:
        [(_info, template)] = _build_questionnaires(_lss(), "survey")[1]
    path = tmp_path / "survey-thq.json"
    path.write_text(dump_complete({**template, "Study": {**template.get("Study", {}), "TaskName": "thq"}}),
                    encoding="utf-8")
    return path, template


def _export(path, exporter, matrix):
    if exporter == "quick":
        return generate_lss([str(path)], language="en", matrix_mode=matrix)
    return generate_lss_from_customization(build_customizer_groups([{"path": str(path)}], "en"), matrix_mode=matrix)


def _questions(xml):
    root = DET.fromstring(xml)
    questions = {q.findtext("qid"): q for q in root.findall("questions/rows/row")}
    subs = {}
    for s in root.findall("subquestions/rows/row"):
        subs.setdefault(s.findtext("parent_qid"), []).append(s.findtext("title"))
    return {q.findtext("title"): (q.findtext("type"), q.findtext("relevance"), subs.get(qid, []))
            for qid, q in questions.items()}


def _rows(xml):
    """title -> {type, relevance, mandatory, text, subs: [(code, text)]} for every question."""
    root = DET.fromstring(xml)
    text = {r.findtext("qid"): r.findtext("question") or "" for r in root.findall("question_l10ns/rows/row")}
    subs = {}
    for r in root.findall("subquestions/rows/row"):
        subs.setdefault(r.findtext("parent_qid"), []).append((r.findtext("title"), text.get(r.findtext("qid"))))
    return {r.findtext("title"): {"type": r.findtext("type"), "relevance": r.findtext("relevance"),
                                  "mandatory": r.findtext("mandatory"), "text": text.get(r.findtext("qid")),
                                  "subs": subs.get(r.findtext("qid"), [])}
            for r in root.findall("questions/rows/row")}


def _customizer_export(path, change):
    groups = build_customizer_groups([{"path": str(path)}], "en")
    for q in groups[0]["questions"]:
        change(q)
    return _rows(generate_lss_from_customization(groups, matrix_mode=True))


EXPORTS = pytest.mark.parametrize("exporter,matrix", [("quick", True), ("quick", False),
                                                      ("customizer", True), ("customizer", False)])


@EXPORTS
def test_sub_question_items_are_one_multiple_short_texts_question(tmp_path, exporter, matrix):
    path, _ = _template_file(tmp_path)
    questions = _questions(_export(path, exporter, matrix))
    q_type, relevance, subs = questions["THQ01J"]
    assert q_type == "Q" and relevance == '((THQ01.NAOK == "A1"))' and len(subs) == 3
    assert not set(SUBS) & set(questions)
    parent = _rows(_export(path, exporter, matrix))["THQ01J"]
    assert parent["subs"] == [("THQJ01", "How often?"), ("THQJ02", "At what age?"), ("THQJ03", "Describe:")]
    assert parent["text"] == "" and parent["mandatory"] == "N"  # the imported items are optional


def test_an_item_with_customizer_settings_is_not_regrouped(tmp_path):
    path, _ = _template_file(tmp_path)

    def override(q):
        if q["questionCode"] == "THQJ02":
            q["toolOverrides"] = {"relevance": "1"}
        elif q["questionCode"] == "THQJ01":
            q["toolOverrides"] = None  # an explicit null is no setting

    rows = _customizer_export(path, override)
    assert "THQ01J" not in rows
    assert rows["THQJ02"]["relevance"] == "1"
    assert rows["THQJ01"]["relevance"] == rows["THQJ03"]["relevance"] == '((THQ01.NAOK == "A1"))'


def test_items_that_differ_in_mandatory_are_not_regrouped(tmp_path):
    path, _ = _template_file(tmp_path)

    def optional_second(q):
        q["mandatory"] = q["questionCode"] != "THQJ02"

    rows = _customizer_export(path, optional_second)
    assert "THQ01J" not in rows
    assert [rows[k]["mandatory"] for k in SUBS] == ["Y", "N", "Y"]


def test_the_regrouped_question_takes_the_items_mandatory(tmp_path):
    path, _ = _template_file(tmp_path)

    for mandatory, shown in ((False, "N"), (True, "Y")):
        rows = _customizer_export(path, lambda q: q.update(mandatory=mandatory))
        assert rows["THQ01J"]["type"] == "Q" and rows["THQ01J"]["mandatory"] == shown


@EXPORTS
def test_round_trip_gives_the_same_items_and_conditions(tmp_path, exporter, matrix):
    path, first = _template_file(tmp_path)
    [(_info, second)] = _build_questionnaires(_export(path, exporter, matrix).encode(), "survey")[1]
    for key in SUBS:
        assert second[key]["Relevance"] == first[key]["Relevance"] == 'THQ01 == "A1"'
        assert second[key]["LimeSurvey"]["columnName"] == f"THQ01J[{key}]"


def test_a_sub_question_code_longer_than_15_characters_is_shortened(tmp_path):
    _, template = _template_file(tmp_path)
    template["THQJ02"]["LimeSurvey"]["columnName"] = "THQ01J[ABCDEFGHIJKLMNOP]"  # 16 characters
    path, _ = _template_file(tmp_path, template)
    subs = _questions(_export(path, "quick", True))["THQ01J"][2]
    assert subs[0] == "THQJ01" and subs[2] == "THQJ03" and len(subs[1]) <= 5


def test_a_sub_question_code_taken_in_the_question_is_made_unique(tmp_path):
    _, template = _template_file(tmp_path)
    template["THQJ02"]["LimeSurvey"]["columnName"] = "THQ01J[THQJ01]"
    path, _ = _template_file(tmp_path, template)
    subs = _questions(_export(path, "quick", True))["THQ01J"][2]
    assert subs[0] == "THQJ01" and len(set(subs)) == 3 and len(subs[1]) <= 5


def test_items_with_different_conditions_stay_separate(tmp_path):
    _, template = _template_file(tmp_path)
    template["THQJ03"]["Relevance"] = 'THQ01 == "A2"'
    path, _ = _template_file(tmp_path, template)
    questions = _questions(_export(path, "quick", True))
    assert "THQ01J" not in questions
    assert all(questions[key][0] == "T" for key in SUBS)


@EXPORTS
def test_text_array_cells_export_as_before(tmp_path, exporter, matrix):
    """``textarr[T1_K1]`` cells of a two-dimensional array are not sub-questions of one question."""
    from tests.test_limesurvey_row_types import LSS
    from src.converters.limesurvey import limesurvey_questionnaire

    template = limesurvey_questionnaire(LSS, "g1")[0]
    path = tmp_path / "survey-types.json"
    path.write_text(dump_complete({**template, "I18n": {"Languages": ["de"], "DefaultLanguage": "de"}}),
                    encoding="utf-8")
    xml = generate_lss([str(path)], language="de", matrix_mode=matrix) if exporter == "quick" else \
        generate_lss_from_customization(build_customizer_groups([{"path": str(path)}], "de"), language="de",
                                        matrix_mode=matrix)
    questions = _questions(xml)
    assert not [t for t, (ty, _r, _s) in questions.items() if ty == "Q"]
    assert questions["T1K1"][0] == "T" and questions["P1comment"][0] == "T"


def test_later_condition_on_a_regrouped_item_resolves(tmp_path):
    _, template = _template_file(tmp_path)
    template["AFTER"] = {"Description": {"en": "After"}, "DataType": "string", "Relevance": 'THQJ02 != ""'}
    path, _ = _template_file(tmp_path, template)
    warnings = []
    xml = generate_lss([str(path)], language="en", matrix_mode=True, warnings=warnings)
    questions = _questions(xml)
    sub = questions["THQ01J"][2][1]
    assert questions["AFTER"][1] == f'((THQ01J_{sub}.NAOK != ""))'
    assert warnings == []
