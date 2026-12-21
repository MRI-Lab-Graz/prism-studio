"""Unit tests for Levels labels: is_blank_label and the dataset warnings.

Covers the dict-label branch directly, since the only prior coverage was
indirect (via _check_empty_levels_labels through a full validation run in
tests/test_multiversion_survey.py). These pin down every input the dead
ternary in that branch used to obscure: an all-None dict and an empty dict
both still route to "empty" once the ternary is collapsed to `return True`.
"""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "app", "src")
)

from src.converters.survey_core import is_blank_label
from validator import DatasetValidator


def _validator() -> DatasetValidator:
    return DatasetValidator()


def test_none_label_is_empty():
    assert is_blank_label(None) is True


def test_blank_string_label_is_empty():
    assert is_blank_label("   ") is True


def test_nonempty_string_label_is_not_empty():
    assert is_blank_label("Male") is False


def test_empty_dict_label_is_empty():
    assert is_blank_label({}) is True


def test_dict_with_only_none_values_is_empty():
    assert is_blank_label({"en": None, "de": None}) is True


def test_dict_with_only_blank_string_values_is_empty():
    assert is_blank_label({"en": "", "de": "   "}) is True


def test_dict_with_nonempty_string_value_is_not_empty():
    assert is_blank_label({"en": "Male", "de": ""}) is False


def test_dict_with_non_string_non_none_value_is_not_empty():
    assert is_blank_label({"en": 5}) is False


def test_scale_labelled_only_at_its_ends_is_not_warned():
    check = _validator()._check_empty_levels_labels
    blanks = {k: {"de": ""} for k in "2345"}
    anchored = {"1": {"de": "nie"}, **blanks, "6": {"de": "immer"}}
    assert check("Q1", {"Levels": anchored}, "f.tsv") == []
    # a blank end, or only some middle labels missing, is still a gap
    assert check("Q1", {"Levels": {**anchored, "6": ""}}, "f.tsv")
    assert check("Q1", {"Levels": {**anchored, "3": "manchmal"}}, "f.tsv")
