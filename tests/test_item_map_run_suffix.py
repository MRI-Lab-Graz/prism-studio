"""An item map names the plain column (PA_01); the same column per run (PA_01_run-02) is renamed too."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from src.converters.survey import _rename_item_columns  # noqa: E402


def test_item_map_applies_to_run_suffixed_columns():
    df = pd.DataFrame(columns=["ID", "PA_01", "PA_01_run-02", "PA_01run03", "PA_01_run-02x"])
    renamed = _rename_item_columns(df, {"PA_01": "PANAS01"})
    assert list(renamed.columns) == ["ID", "PANAS01", "PANAS01_run-02", "PANAS01run03", "PA_01_run-02x"]


def test_run_suffix_is_kept_as_written():
    df = pd.DataFrame(columns=["PA_01_run-02", "PA_01_run-2"])
    renamed = _rename_item_columns(df, {"PA_01": "PANAS01"})
    assert list(renamed.columns) == ["PANAS01_run-02", "PANAS01_run-2"]
