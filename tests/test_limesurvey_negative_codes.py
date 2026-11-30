"""A scale from -3 to 3: LimeSurvey codes have no minus sign, so the sign needs a letter.

The export used to strip it: -3 was exported as "3" and read back as 3.
"""

import pytest

from src.limesurvey_codes import ls_answer_codes, original_answer_code

SCALE = ["-3", "-2", "-1", "1", "2", "3"]


def test_the_sign_survives_the_export():
    assert list(ls_answer_codes(SCALE).values()) == ["N3", "N2", "N1", "1", "2", "3"]


@pytest.mark.parametrize("scale", [SCALE, ["-2", "-1", "0", "1", "2"]])
def test_every_exported_code_reads_back_as_itself(scale):
    levels = dict.fromkeys(scale, "")
    codes = ls_answer_codes(scale)
    assert [original_answer_code(codes[k], levels) for k in scale] == scale


@pytest.mark.parametrize(
    "raw, written, levels",
    [("N3", "-3", SCALE), ("nonry", "nonbinary", ["man", "nonbinary"]), ("2", "2", SCALE)],
)
def test_the_converter_writes_the_template_code(raw, written, levels):
    from src.converters.survey_processing import _validate_survey_item_value

    assert (
        _validate_survey_item_value(
            item_id="Q1",
            val=raw,
            item_schema={"Levels": dict.fromkeys(levels, "")},
            sub_id="sub-01",
            task="t",
            strict_levels=True,
            items_using_tolerance={},
            normalize_fn=str,
            is_missing_fn=lambda v: False,
            find_matching_level_key_fn=original_answer_code,
            missing_token="n/a",
        )
        == written
    )
