"""The CSV/LimeSurvey writer (src.converters.csv): runs via the run map, never an invented run-1."""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from src.converters.csv import process_dataframe  # noqa: E402
from src.run_map import RunsNotMappedError, set_run_entries  # noqa: E402

SCHEMA = {"pss": {"Study": {"TaskName": "pss"}, "I1": {"Description": "item"}}}


def run(tmp_path, df, project=True):
    out = tmp_path / "proj"
    out.mkdir()
    if project:
        (out / "project.json").write_text(json.dumps({}), encoding="utf-8")
    return out, lambda: process_dataframe(df, SCHEMA, str(out), str(tmp_path))


def written(out):
    return sorted(p.name for p in out.glob("sub-*/ses-*/survey/*.tsv"))


def test_a_mapped_run_column_is_written(tmp_path):
    out, go = run(tmp_path, pd.DataFrame({"participant_id": ["001", "001"], "run": ["vorher", "nachher"], "I1": [1, 2]}))
    set_run_entries(out, {"vorher": "pre", "nachher": "post"})
    go()
    assert written(out) == ["sub-001_ses-1_survey-pss_run-post.tsv", "sub-001_ses-1_survey-pss_run-pre.tsv"]


def test_no_run_column_writes_no_run_and_invents_none(tmp_path):
    out, go = run(tmp_path, pd.DataFrame({"participant_id": ["001"], "I1": [1]}))
    go()
    assert written(out) == ["sub-001_ses-1_survey-pss.tsv"]


def test_an_unmapped_run_stops(tmp_path):
    out, go = run(tmp_path, pd.DataFrame({"participant_id": ["001"], "run": ["zwischen"], "I1": [1]}))
    set_run_entries(out, {"vorher": "pre"})
    with pytest.raises(RunsNotMappedError):
        go()
    assert written(out) == []


def test_a_run_given_by_the_caller_is_a_source_label_too(tmp_path):
    out, _ = run(tmp_path, pd.DataFrame({"participant_id": ["001"], "I1": [1]}))
    set_run_entries(out, {"vorher": "pre"})
    process_dataframe(pd.DataFrame({"participant_id": ["001"], "I1": [1]}), SCHEMA, str(out), str(tmp_path), run_override="vorher")
    assert written(out) == ["sub-001_ses-1_survey-pss_run-pre.tsv"]
