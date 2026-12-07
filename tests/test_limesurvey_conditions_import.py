"""LimeSurvey conditions import as PRISM Relevance; multiple short texts are one item per sub-question."""

import pytest


def _row(**fields):
    return "<row>" + "".join(f"<{k}><![CDATA[{v}]]></{k}>" for k, v in fields.items()) + "</row>"


def _lss(follow_up_relevance="1"):
    questions = [
        _row(qid=10, parent_qid=0, gid=1, type="L", title="THQ01", question_order=1, relevance="1"),
        _row(qid=20, parent_qid=0, gid=1, type="Q", title="THQ01J", question_order=2, relevance=follow_up_relevance),
    ]
    subs = [
        _row(qid=21, parent_qid=20, gid=1, type="T", title="THQJ01", question_order=1, scale_id=0),
        _row(qid=22, parent_qid=20, gid=1, type="T", title="THQJ02", question_order=2, scale_id=0),
    ]
    l10n = [_row(qid=q, question=t, language="en") for q, t in
            ((10, "Stem"), (20, "Follow up"), (21, "First"), (22, "Second"))]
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
 <answer_l10ns><rows>{_row(aid=1, answer="one", language="en")}{_row(aid=2, answer="two", language="en")}</rows></answer_l10ns>
</document>""".encode()


COND = '((999X1X10.NAOK == "A1"))'


def _import(xml):
    from src.converters.limesurvey import _build_questionnaires

    _parsed, results = _build_questionnaires(xml, "survey")
    return results[0]


def test_multiple_short_texts_are_one_item_per_subquestion():
    _info, template = _import(_lss())
    assert "THQ01J" not in template
    for key in ("THQJ01", "THQJ02"):
        assert template[key]["DataType"] == "string"
    assert template["THQJ01"]["Description"] == {"en": "First"}


def test_follow_up_items_carry_the_condition():
    _info, template = _import(_lss(COND))
    for key in ("THQJ01", "THQJ02"):
        assert template[key]["Relevance"] == 'THQ01 == "A1"'


def test_condition_uses_numbers_once_answer_codes_exist():
    from src.converters.limesurvey import _translate_relevance

    items = {
        "THQ01": {"LimeSurvey": {"answerCodes": {"1": "A1"}}},
        "THQJ01": {"LimeSurvey": {"relevance": 'THQ01.NAOK == "A1"'}},
    }
    _translate_relevance(items, {"THQJ01": "THQJ01"}, {"THQ01": "THQ01"}, [])
    assert items["THQJ01"]["LimeSurvey"]["relevance"] == "THQ01 == 1"


def test_unknown_or_complex_condition_is_not_written_and_is_noted():
    expr = "count(999X1X10.NAOK) > 1"
    info, template = _import(_lss(expr))
    assert all("Relevance" not in template[k] for k in ("THQJ01", "THQJ02"))
    assert any("THQ01J" in n and expr in n and "was not imported" in n for n in info["notes"])


def _survey(questions, subs=(), groups=(1,)):
    """questions/subs: (qid, parent_qid, gid, type, title, relevance) tuples."""
    qrows = "".join(
        _row(qid=q, parent_qid=0, gid=g, type=t, title=ti, question_order=q, relevance=r)
        for q, _p, g, t, ti, r in questions
    )
    srows = "".join(
        _row(qid=q, parent_qid=p, gid=g, type=t, title=ti, question_order=q, scale_id=0, relevance=r)
        for q, p, g, t, ti, r in subs
    )
    l10n = "".join(_row(qid=q[0], question=f"text {q[4]}", language="en") for q in (*questions, *subs))
    grows = "".join(_row(gid=g, group_order=g) for g in groups)
    gl10n = "".join(_row(gid=g, group_name=f"G{g}", language="en") for g in groups)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<document><LimeSurveyDocType>Survey</LimeSurveyDocType><DBVersion>636</DBVersion>
 <languages><language>en</language></languages>
 <surveys><rows>{_row(sid=999, language="en")}</rows></surveys>
 <groups><rows>{grows}</rows></groups>
 <group_l10ns><rows>{gl10n}</rows></group_l10ns>
 <questions><rows>{qrows}</rows></questions>
 <subquestions><rows>{srows}</rows></subquestions>
 <question_l10ns><rows>{l10n}</rows></question_l10ns>
</document>""".encode()


@pytest.mark.parametrize("condition", [
    '((THQ05_SQ001.NAOK == "Y"))',
    '((999X1X5SQ001.NAOK == "Y"))',
])
def test_condition_on_a_checkbox_row_maps_to_that_rows_item(condition):
    xml = _survey(
        [(5, 0, 1, "M", "THQ05", "1"), (6, 0, 1, "T", "THQ06", condition)],
        [(51, 5, 1, "T", "SQ001", "1"), (52, 5, 1, "T", "SQ002", "1")],
    )
    _info, template = _import(xml)
    assert "SQ001" in template  # the row code is the item ID
    assert template["THQ06"]["Relevance"] == 'SQ001 == "Y"'


def test_condition_names_its_source_by_title():
    xml = _survey([(1, 0, 1, "T", "THQ01", "1"), (2, 0, 1, "T", "THQ02", 'THQ01.NAOK == "x"')])
    _info, template = _import(xml)
    assert template["THQ02"]["Relevance"] == 'THQ01 == "x"'


def test_condition_on_a_question_of_another_group_is_dropped_and_noted():
    from src.converters.limesurvey import _build_questionnaires

    xml = _survey(
        [(1, 0, 1, "T", "THQ01", "1"), (2, 0, 2, "T", "THQ02", 'THQ01.NAOK == "x"')], groups=(1, 2)
    )
    _parsed, results = _build_questionnaires(xml, "group")
    template = next(t for _info, t in results if "THQ02" in t)
    assert "Relevance" not in template["THQ02"]
    assert any("THQ02" in n and "was not imported" in n for info, _t in results for n in info["notes"])


def test_lsa_column_of_a_multiple_short_text_maps_to_its_item():
    from src.converters.limesurvey import lsa_column_names

    fields = ["999X1X10", "999X1X20THQJ01", "999X1X20THQJ02"]
    assert lsa_column_names(fields, _lss()) == ["THQ01", "THQJ01", "THQJ02"]


def test_no_condition_means_no_relevance_key():
    info, template = _import(_lss())
    assert all("Relevance" not in v for k, v in template.items() if isinstance(v, dict))
    assert not any("was not imported" in n for n in info["notes"])
