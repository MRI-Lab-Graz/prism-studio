from src.survey_relevance import from_limesurvey, to_limesurvey

V = {"693582X59737X795583": "THQ01", "THQ05_SQ001": "THQ05_SQ001", "THQ01": "THQ01"}
A = {"THQ01": {"A1": "1"}}


def test_import_names_item_and_level():
    expr = '((693582X59737X795583.NAOK == "A1"))'
    assert from_limesurvey(expr, V, A) == "THQ01 == 1"


def test_import_both_quotes_and_unquoted_number():
    assert from_limesurvey('THQ01 == "A1"', V, A) == "THQ01 == 1"
    assert from_limesurvey("THQ01 == 1", V, {"THQ01": {"1": "1"}}) == "THQ01 == 1"
    assert from_limesurvey("THQ01 == 'A1'", V, A) == "THQ01 == 1"


def test_import_and_or_symbols_become_words():
    expr = '(THQ01.NAOK == "A1") && (THQ05_SQ001.NAOK == "Y") || (THQ01 != "A1")'
    out = from_limesurvey(expr, V, A)
    assert out == '(THQ01 == 1) and (THQ05_SQ001 == "Y") or (THQ01 != 1)'


def test_import_row_variable():
    assert from_limesurvey('THQ05_SQ001.NAOK == "Y"', V, {}) == 'THQ05_SQ001 == "Y"'


def test_import_answered_idiom_passes_literal():
    assert from_limesurvey('THQ01.NAOK != ""', V, A) == 'THQ01 != ""'


def test_import_unknown_variable_is_none():
    assert from_limesurvey('XYZ.NAOK == "A1"', V, A) is None


def test_import_function_call_is_none():
    assert from_limesurvey("count(THQ01.NAOK) > 1", V, A) is None


def test_export_uses_code_and_written_answer():
    out = to_limesurvey("THQ01 == 1", {"THQ01": "THQ01"}, {"THQ01": {"1": "A1"}})
    assert out == '((THQ01.NAOK == "A1"))'


def test_export_symbols():
    out = to_limesurvey(
        "THQ01 == 1 and THQ02 != 2 or THQ01 == 3", {"THQ01": "Q1", "THQ02": "Q2"}, {}
    )
    assert out == '((Q1.NAOK == "1")) && ((Q2.NAOK != "2")) || ((Q1.NAOK == "3"))'


def test_export_unknown_item_is_none():
    assert to_limesurvey("NOPE == 1", {"THQ01": "THQ01"}, {}) is None


def test_round_trip():
    expr = "THQ01 == 1 and THQ05_SQ001 == 2"
    ls = to_limesurvey(
        expr, {"THQ01": "Q1", "THQ05_SQ001": "Q5_SQ001"}, {"THQ01": {"1": "A1"}}
    )
    back = from_limesurvey(
        ls, {"Q1": "THQ01", "Q5_SQ001": "THQ05_SQ001"}, {"THQ01": {"A1": "1"}}
    )
    assert back.replace("(", "").replace(")", "") == expr  # same meaning
