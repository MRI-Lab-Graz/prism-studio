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
    codes = {"THQ01": "Q1", "THQ05_SQ001": "Q5_SQ001"}
    back_vars = {"Q1": "THQ01", "Q5_SQ001": "THQ05_SQ001"}
    for word, sym in (("and", "&&"), ("or", "||")):
        expr = f"THQ01 == 1 {word} THQ05_SQ001 == 2"
        ls = to_limesurvey(expr, codes, {"THQ01": {"1": "A1"}})
        assert ls == f'((Q1.NAOK == "A1")) {sym} ((Q5_SQ001.NAOK == "2"))'
        back = from_limesurvey(ls, back_vars, {"THQ01": {"A1": "1"}})
        assert back == f"(THQ01 == 1) {word} (THQ05_SQ001 == 2)"


def test_operator_words_inside_value_untouched():
    for w in ("A and B", "A or B", "A && B", "A || B", "((x))"):
        ls = to_limesurvey(f'Q == "{w}"', {"Q": "Q"}, {})
        assert ls == f'((Q.NAOK == "{w}"))'
        assert from_limesurvey(f"Q == '{w}'", {"Q": "Q"}, {}) == f'Q == "{w}"'


def test_value_with_double_quote_is_none():
    assert from_limesurvey("Q == 'say \"hi\"'", {"Q": "Q"}, {}) is None
    assert to_limesurvey("Q == 'say \"hi\"'", {"Q": "Q"}, {}) is None
    assert to_limesurvey("Q == 1", {"Q": "Q"}, {"Q": {"1": 'a"b'}}) is None


def test_paren_inside_value_does_not_break_unwrap():
    assert from_limesurvey('(Q == ")")', {"Q": "Q"}, {}) == 'Q == ")"'


def test_numeric_looking_key_stays_exact():
    assert from_limesurvey('Q == "A1"', {"Q": "Q"}, {"Q": {"A1": "01"}}) == "Q == 01"
    assert (
        to_limesurvey("Q == 01", {"Q": "Q"}, {"Q": {"01": "A1"}})
        == '((Q.NAOK == "A1"))'
    )


def test_only_equality_operators():
    for op in ("<", ">", "<=", ">="):
        assert from_limesurvey(f"Q.NAOK {op} 1", {"Q": "Q"}, {}) is None
        assert to_limesurvey(f"Q {op} 1", {"Q": "Q"}, {}) is None


def test_malformed_glue_is_none():
    v = {"Q": "Q"}
    for bad in (
        "Q == 1 Q == 2",
        "Q == 1 &&",
        "&& Q == 1",
        "Q == 1 && && Q == 2",
        "&&&",
        "(Q == 1",
        "Q == 1)",
        "()",
        "",
    ):
        assert from_limesurvey(bad, v, {}) is None, bad
        assert to_limesurvey(bad, v, {}) is None, bad


def test_value_that_is_no_levels_key_is_not_translatable():
    """A compared value the referenced item cannot hold would never match: report it, do not write it."""
    assert to_limesurvey('THQ01 == "A1"', {"THQ01": "THQ01"}, {"THQ01": {"1": "1", "2": "2"}}) is None


def test_answered_idiom_still_passes_through():
    assert to_limesurvey('THQ01 != ""', {"THQ01": "THQ01"}, {"THQ01": {"1": "1"}}) == '((THQ01.NAOK != ""))'


def test_value_with_a_backslash_is_not_translatable():
    assert to_limesurvey("Q == 'a\\'", {"Q": "Q"}, {}) is None


def test_rename_values_rewrites_only_the_named_items_values():
    from src.survey_relevance import rename_values

    out = rename_values('THQ01 == "A1" or THQ09 == "A1"', {"THQ01": {"A1": "1", "A2": "2"}})
    assert out == 'THQ01 == 1 or THQ09 == "A1"'
