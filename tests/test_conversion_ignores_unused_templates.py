"""A conversion depends on the templates it uses; other templates in the project must never block it."""
import json
import shutil
from pathlib import Path

from src.survey_template_check import validate_project_templates_for_tasks
from tests.test_cli_studio_parity import _cli_args, world  # noqa: F401 - world is a fixture

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def _project(tmp_path):
    folder = tmp_path / "code" / "library" / "survey"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLES / "workshop/chapter_3_survey_import/survey-demo.json", folder)  # valid: the one converted
    (folder / "survey-broken.json").write_text(json.dumps({"Metadata": {"SchemaVersion": "1.1.1"}}), encoding="utf-8")
    return tmp_path


def test_the_preview_ignores_a_broken_template_it_does_not_convert(tmp_path):
    from src.web.blueprints.conversion_survey_preview_handlers import _collect_project_template_issues

    project = _project(tmp_path)
    assert validate_project_templates_for_tasks(tasks=["broken"], project_path=str(project))  # it really is broken

    issues = _collect_project_template_issues(
        validate_project_templates_for_tasks=validate_project_templates_for_tasks,
        tasks=["demo"],
        project_path=project,
    )

    assert issues == []


def test_the_cli_converts_next_to_a_broken_template_it_does_not_use(world, capsys):  # noqa: F811
    from src.cli.commands.survey import cmd_survey_convert

    project, table = world
    (project / "code/library/survey/survey-junk.json").write_text(
        json.dumps({"Metadata": {"SchemaVersion": "1.1.1"}}), encoding="utf-8"
    )
    assert validate_project_templates_for_tasks(tasks=["junk"], project_path=str(project))  # it really is broken

    cmd_survey_convert(_cli_args(project, table))

    assert "Survey conversion complete" in capsys.readouterr().out
    assert (project / "task-pss_survey.json").is_file()
