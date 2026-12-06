"""A survey template comes from the project, else the personal library, else the global one."""

import json
from pathlib import Path

import pytest

from src.config import AppSettings
from src.survey_template_sources import build_effective_library, copy_used_templates_to_project, template_tiers
from tests.template_fixtures import complete


def _put(folder: Path, task: str, origin: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    template = {"Study": {"TaskName": task}, "Metadata": {"Creator": origin}, f"Q_{task}": {"Levels": {"0": "a", "1": "b"}}}
    (folder / f"survey-{task}.json").write_text(json.dumps(template), encoding="utf-8")


def _world(tmp_path):
    """project has a+b, personal has b+c, global has c+d."""
    project, mine, shared = tmp_path / "proj", tmp_path / "mine", tmp_path / "shared"
    for task in ("a", "b"):
        _put(project / "code" / "library" / "survey", task, "project")
    for task in ("b", "c"):
        _put(mine / "library" / "survey", task, "personal")
    for task in ("c", "d"):
        _put(shared / "library" / "survey", task, "global")
    settings = AppSettings(personal_library_path=str(mine), global_library_root=str(shared))
    return project, settings


def _creator(library, task):
    return json.loads((library.directory / f"survey-{task}.json").read_text(encoding="utf-8"))["Metadata"]["Creator"]


def test_tiers_are_project_then_personal_then_global(tmp_path):
    project, settings = _world(tmp_path)
    labels = [t.label for t in template_tiers(project, tmp_path / "app", settings)]
    assert labels == ["project", "personal", "global"]


def test_each_task_comes_from_the_nearest_library_that_has_it(tmp_path):
    project, settings = _world(tmp_path)
    library = build_effective_library(project, tmp_path / "app", settings)
    assert {t: _creator(library, t) for t in "abcd"} == {
        "a": "project", "b": "project", "c": "personal", "d": "global",
    }
    assert {t: tier.label for t, tier in library.origins.items()} == {
        "a": "project", "b": "project", "c": "personal", "d": "global",
    }


def test_without_a_personal_library_it_is_project_then_global(tmp_path):
    project, settings = _world(tmp_path)
    settings.personal_library_path = None
    library = build_effective_library(project, tmp_path / "app", settings)
    assert _creator(library, "c") == "global"


def test_no_library_anywhere_gives_an_empty_library(tmp_path):
    library = build_effective_library(None, tmp_path / "app", AppSettings())
    assert library.origins == {}


def test_used_templates_from_other_libraries_are_copied_into_the_project(tmp_path):
    project, settings = _world(tmp_path)
    library = build_effective_library(project, tmp_path / "app", settings)
    summary = copy_used_templates_to_project(library, ["b", "c", "d"], project, technical_defaults={"SoftwarePlatform": "LimeSurvey"})

    mine = project / "code" / "library" / "survey"
    assert summary["existing_tasks"] == ["b"]  # the project's own template is never overwritten
    assert summary["copied_tasks"] == ["c", "d"]
    copied = json.loads((mine / "survey-c.json").read_text(encoding="utf-8"))
    assert copied["Metadata"]["Creator"] == "personal"
    assert copied["Technical"]["SoftwarePlatform"] == "LimeSurvey"  # prepared like an official copy
    assert json.loads((mine / "survey-b.json").read_text(encoding="utf-8"))["Metadata"]["Creator"] == "project"


def test_only_the_standard_libraries_are_merged_an_explicit_folder_is_used_as_given(tmp_path):
    from src.survey_template_sources import is_standard_library

    project, settings = _world(tmp_path)
    app = tmp_path / "app"
    assert is_standard_library(project / "code" / "library" / "survey", project, app, settings)
    assert is_standard_library(project / "code" / "library", project, app, settings)
    assert is_standard_library(tmp_path / "mine" / "library" / "survey", project, app, settings)
    assert is_standard_library(tmp_path / "shared" / "library" / "survey", project, app, settings)
    assert not is_standard_library(tmp_path / "somewhere" / "else", project, app, settings)
    # a project that has no templates yet still counts: its code/library is where they are put
    empty = tmp_path / "new"
    assert is_standard_library(empty / "code" / "library" / "survey", empty, app, settings)


def _template(path: Path, task: str, *items: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    template = {"Study": {"TaskName": task}, **{i: {"Levels": {"0": "a", "1": "b"}} for i in items}}
    path.write_text(json.dumps(complete(template, task)), encoding="utf-8")  # conversion refuses incomplete ones
    return path


def _two_libraries(tmp_path):
    settings = AppSettings(personal_library_path=str(tmp_path / "mine"))
    return tmp_path / "proj", settings, tmp_path / "proj" / "code" / "library" / "survey", tmp_path / "mine" / "library" / "survey"


@pytest.mark.parametrize("name, task, items", [
    ("stress", "stress", ("PSS01", "OTHER")),  # shares an item ID
    ("pss_old", "pss", ("X1",)),  # same TaskName under another file name
])
def test_a_farther_template_colliding_with_a_nearer_one_is_left_out_and_named(tmp_path, name, task, items):
    project, settings, own, mine = _two_libraries(tmp_path)
    near = _template(own / "survey-pss.json", "pss", "PSS01", "PSS02")
    far = _template(mine / f"survey-{name}.json", task, *items)

    library = build_effective_library(project, tmp_path / "app", settings)

    assert sorted(p.name for p in library.directory.glob("*.json")) == ["survey-pss.json"]
    assert list(library.origins) == ["pss"]
    [notice] = library.notices
    assert str(near) in notice and str(far) in notice
    assert "project" in notice and "personal" in notice


def test_a_collision_inside_one_library_keeps_both_for_the_converter_to_refuse(tmp_path):
    project, settings, own, _ = _two_libraries(tmp_path)
    _template(own / "survey-pss.json", "pss", "PSS01")
    _template(own / "survey-stress.json", "stress", "PSS01")
    library = build_effective_library(project, tmp_path / "app", settings)
    assert sorted(library.origins) == ["pss", "stress"]
    assert library.notices == []


def _convert(tmp_path, monkeypatch, settings):
    from src import survey_template_sources as sources
    from src.converters.survey import convert_survey_file_to_prism_dataset

    monkeypatch.setattr(
        sources, "get_effective_library_paths",
        lambda **_: {"personal_library_path": str(Path(settings.personal_library_path) / "library"), "global_library_path": None},
    )
    data = tmp_path / "data.csv"
    data.write_text("participant_id,PSS01\nsub-01,1\n", encoding="utf-8")
    return sources.run_survey_with_template_sources(
        convert_survey_file_to_prism_dataset, library_dir=tmp_path / "proj" / "code" / "library" / "survey",
        fallback_project_path=str(tmp_path / "proj"), app_root=tmp_path / "app", input_path=data,
        output_root=tmp_path / "out", id_column="participant_id", dry_run=True,
    )


def test_the_conversion_warns_about_the_template_it_left_out(tmp_path, monkeypatch):
    _, settings, own, mine = _two_libraries(tmp_path)
    _template(own / "survey-pss.json", "pss", "PSS01")
    far = _template(mine / "survey-stress.json", "stress", "PSS01")
    result = _convert(tmp_path, monkeypatch, settings)
    assert result.tasks_included == ["pss"]
    assert any(str(far) in w for w in result.conversion_warnings)


def test_the_duplicate_item_error_names_the_real_files(tmp_path, monkeypatch):
    _, settings, own, _ = _two_libraries(tmp_path)
    first = _template(own / "survey-pss.json", "pss", "PSS01")
    second = _template(own / "survey-stress.json", "stress", "PSS01")
    with pytest.raises(ValueError, match="Duplicate item IDs") as refused:
        _convert(tmp_path, monkeypatch, settings)
    assert f"({first})" in str(refused.value) and f"({second})" in str(refused.value)  # whole paths, no prefix
