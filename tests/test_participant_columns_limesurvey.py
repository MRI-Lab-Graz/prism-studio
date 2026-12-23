"""LimeSurvey system columns are platform metadata, never participant data."""

import subprocess
import sys
from pathlib import Path

import pandas as pd

from src.participant_columns import _filter_participant_relevant_columns

ROOT = Path(__file__).resolve().parent.parent

LS_COLUMNS = [
    "id",
    "submitdate",
    "lastpage",
    "startlanguage",
    "startdate",
    "datestamp",
    "token",
    "Hand",
    "age",
]


def test_system_columns_are_not_offered_as_participant_columns(tmp_path):
    df = pd.DataFrame([["1"] * len(LS_COLUMNS)], columns=LS_COLUMNS)

    selected = _filter_participant_relevant_columns(df, "token", tmp_path)

    assert selected == ["token", "Hand", "age"]


def test_birth_dates_and_ip_addresses_are_not_imported_by_default(tmp_path):
    columns = ["id", "age", "birthdate", "birth_date", "Date of Birth", "Geburtsdatum", "ip", "ip_address", "country_of_birth"]
    df = pd.DataFrame([["1"] * len(columns)], columns=columns)

    selected = _filter_participant_relevant_columns(df, "id", tmp_path, include_template_columns=False, allow_nonrelevant_fallback=False)

    assert selected == ["id", "age", "country_of_birth"]


def _convert(tmp_path, text):
    table = tmp_path / "in.csv"
    table.write_text(text, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(ROOT / "prism_tools.py"), "participants", "convert", "--input", str(table), "--project", str(tmp_path / "p")],
        capture_output=True, text=True, check=False,
    )


def test_ids_that_differ_only_in_case_are_reported(tmp_path):
    run = _convert(tmp_path, "participant_id,age\np1,3\nP1,4\n")

    assert run.returncode == 0 and "sub-P1" in run.stdout.split("⚠", 1)[-1]


def test_a_line_break_in_a_cell_does_not_split_the_row(tmp_path):
    run = _convert(tmp_path, 'participant_id,group,sex\n3.10,"a\nb",1\n3.1,c,2\n')

    assert run.returncode == 0, run.stdout + run.stderr
    rows = (tmp_path / "p" / "participants.tsv").read_text(encoding="utf-8").splitlines()
    assert rows == ["participant_id\tgroup\tsex", "sub-310\ta b\t1", "sub-31\tc\t2"]
