"""An .xlsx the anonymiser reads must be closed before the export is moved (Windows refuses to move an open file)."""

import pandas as pd
import pytest
from pandas.io.excel import _base

from src.recipes_surveys import compute_survey_recipes
from tests.test_recipes_anonymize_every_output import _setup_project


@pytest.mark.parametrize("merge_all", [False, True])
def test_every_workbook_read_while_anonymizing_is_closed(tmp_path, monkeypatch, merge_all):
    opened = []

    class Tracked(pd.ExcelFile):
        closed = False

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            opened.append(self)

        def close(self):
            self.closed = True
            super().close()

    monkeypatch.setattr(pd, "ExcelFile", Tracked)
    monkeypatch.setattr(_base, "ExcelFile", Tracked)
    project, recipes = _setup_project(tmp_path)

    compute_survey_recipes(
        prism_root=project, repo_root=tmp_path, recipe_dir=recipes, out_format="xlsx",
        include_raw=True, merge_all=merge_all, anonymized=True,
    )

    assert opened and all(book.closed for book in opened)
