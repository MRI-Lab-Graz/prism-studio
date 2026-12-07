"""A modality in use that has no pinned version is flagged on the Validate page, with the Update button
(`modality-version update`: checks the templates, then pins an explicit number)."""
import json
import re
from pathlib import Path

from src.modality_versions import current_version, project_schema_summary

ROOT = Path(__file__).resolve().parent.parent
INDEX = (ROOT / "app/templates/index.html").read_text(encoding="utf-8")


def test_the_summary_marks_a_modality_in_use_without_a_pin_as_unpinned(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps({}), encoding="utf-8")
    data = tmp_path / "sub-01" / "survey"
    data.mkdir(parents=True)
    (data / "sub-01_task-x_survey.tsv").write_text("a\n1\n", encoding="utf-8")

    schemas = project_schema_summary(tmp_path)["schemas"]

    assert schemas == [{"name": "survey", "version": current_version("survey"), "pinned": False}]


def test_the_page_offers_update_for_a_modality_without_a_pin():
    block = INDEX[INDEX.index("{% for schema in project_schemas.schemas %}"):]
    block = block[: block.index("{% endfor %}")]

    unpinned = re.search(r"\{% if not schema\.pinned %\}(.*?)\{% endif %\}", block, re.S)
    assert unpinned and 'value="update {{ schema.name }}"' in unpinned.group(1)
    assert "no version pinned" in unpinned.group(1)
