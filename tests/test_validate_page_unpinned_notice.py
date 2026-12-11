"""The schema summary of the Validate page says which modality in use has no pinned version."""
import json

from src.modality_versions import current_version, project_schema_summary


def test_the_summary_marks_a_modality_in_use_without_a_pin_as_unpinned(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps({}), encoding="utf-8")
    data = tmp_path / "sub-01" / "survey"
    data.mkdir(parents=True)
    (data / "sub-01_task-x_survey.tsv").write_text("a\n1\n", encoding="utf-8")

    schemas = project_schema_summary(tmp_path)["schemas"]

    assert schemas == [{"name": "survey", "version": current_version("survey"), "pinned": False}]
