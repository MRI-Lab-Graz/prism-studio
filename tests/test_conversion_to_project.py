"""What happens after a conversion, for `survey convert` and Studio's Save to project: one function."""

import json
from types import SimpleNamespace

import pytest

from src import conversion_to_project as ctp
from src.conversion_to_project import (
    cleanup_stale_tool_limesurvey_sidecars,
    extract_tasks_from_output,
    iter_session_registration_values,
    save_conversion_to_project,
)


@pytest.fixture
def world(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "project.json").write_text(json.dumps({"Sessions": []}), encoding="utf-8")
    staged = tmp_path / "staged"
    (staged / "sub-001" / "ses-1" / "survey").mkdir(parents=True)
    (staged / "sub-001" / "ses-1" / "survey" / "sub-001_ses-1_task-pss_survey.tsv").write_text("PSS1\n1\n", encoding="utf-8")
    (staged / "task-pss_survey.json").write_text("{}", encoding="utf-8")
    (staged / ".DS_Store").write_text("junk", encoding="utf-8")
    source = tmp_path / "answers.csv"
    source.write_text("ID,PSS1\n1,1\n", encoding="utf-8")
    return project, staged, source


def _save(world, **overrides):
    project, staged, source = world
    kwargs = dict(
        project_root=project, staged_root=staged, convert_result=SimpleNamespace(tasks_included=["pss"], detected_sessions=[]),
        source_path=source, source_name="answers.csv", session_override=None, template_version_overrides=None,
        archive_sourcedata=False, modality="survey", run_message="PRISM: Copy converted survey files into project",
    )
    kwargs.update(overrides)
    return save_conversion_to_project(**kwargs)


def test_every_converted_file_is_copied_into_the_project_but_no_system_files(world):
    project, _staged, _source = world
    result = _save(world)

    assert (project / "sub-001" / "ses-1" / "survey" / "sub-001_ses-1_task-pss_survey.tsv").read_text(encoding="utf-8") == "PSS1\n1\n"
    assert (project / "task-pss_survey.json").exists()
    assert not (project / ".DS_Store").exists()
    assert "task-pss_survey.json" in result.copied_paths


def _stage_id_only_participants(staged, *subjects):
    """What a conversion into an empty staging folder leaves: a bare ID list and a minimal json."""
    for sub in subjects:
        (staged / sub).mkdir(exist_ok=True)
    (staged / "participants.tsv").write_text("participant_id\n" + "".join(f"{s}\n" for s in subjects), encoding="utf-8")
    (staged / "participants.json").write_text('{"participant_id": {"Description": "Unique participant identifier"}}', encoding="utf-8")


def _project_participants(project, rows="participant_id\tage\nsub-001\t23\n"):
    (project / "participants.tsv").write_text(rows, encoding="utf-8")
    (project / "participants.json").write_text('{"participant_id": {"Description": "ID"}, "age": {"Description": "Age", "Unit": "years"}}', encoding="utf-8")


def test_saving_never_overwrites_the_projects_participant_columns_with_the_staged_id_list(world):
    project, staged, _source = world
    _project_participants(project)
    _stage_id_only_participants(staged, "sub-001")
    before_json = (project / "participants.json").read_text(encoding="utf-8")

    _save(world)

    assert (project / "participants.tsv").read_text(encoding="utf-8") == "participant_id\tage\nsub-001\t23\n"
    assert (project / "participants.json").read_text(encoding="utf-8") == before_json


def test_saving_adds_only_the_subjects_the_project_lacks(world):
    project, staged, _source = world
    _project_participants(project)
    _stage_id_only_participants(staged, "sub-001", "sub-002")

    _save(world)

    assert (project / "participants.tsv").read_text(encoding="utf-8") == "participant_id\tage\nsub-001\t23\nsub-002\tn/a\n"


def test_the_log_names_only_the_subjects_really_new_to_the_project_participants_file(world):
    project, staged, _source = world
    _project_participants(project)
    _stage_id_only_participants(staged, "sub-001", "sub-002")
    messages = []

    _save(world, log_fn=lambda message, level="info": messages.append(message))

    added = [m for m in messages if "participants.tsv" in m]
    assert len(added) == 1 and "added 1 new participant(s)" in added[0]


def test_the_log_says_nothing_about_participants_when_all_subjects_are_already_there(world):
    project, staged, _source = world
    _project_participants(project)
    _stage_id_only_participants(staged, "sub-001")
    messages = []

    _save(world, log_fn=lambda message, level="info": messages.append(message))

    assert not [m for m in messages if "participants.tsv" in m]


def test_the_source_file_is_archived_in_sourcedata_when_asked(world):
    project, _staged, _source = world
    _save(world)
    assert not (project / "sourcedata").exists()
    _save(world, archive_sourcedata=True)
    assert (project / "sourcedata" / "answers.csv").read_text(encoding="utf-8") == "ID,PSS1\n1,1\n"


def test_the_copy_goes_through_the_datalad_aware_function_with_studios_message(world, monkeypatch):
    seen = {}

    def fake_copy(*, dataset_root, copy_pairs, run_message):
        seen.update(root=dataset_root, pairs=list(copy_pairs), message=run_message)
        return {"copied_paths": [], "datalad": {"tracked": True}}

    monkeypatch.setattr(ctp, "copy_files_into_project", fake_copy)
    result = _save(world)

    assert seen["message"] == "PRISM: Copy converted survey files into project"
    names = sorted(src.name for src, _dst in seen["pairs"])
    assert ".DS_Store" not in names and "task-pss_survey.json" in names  # the real files, not system junk
    assert "participants.tsv" not in names  # a conversion without a participants table stays without one
    assert result.datalad == {"tracked": True}


def test_template_versions_are_registered_in_project_json_only_for_a_given_session(world):
    project, _staged, _source = world
    _save(world, template_version_overrides={"pss": "10-likert"})  # no session: nothing registered, as in Studio
    assert "TemplateVersionSelections" not in json.loads((project / "project.json").read_text(encoding="utf-8"))

    result = _save(world, session_override="ses-1", template_version_overrides={"pss": "10-likert"})

    assert result.registered_sessions == ["ses-1"]
    selections = json.loads((project / "project.json").read_text(encoding="utf-8"))["TemplateVersionSelections"]
    assert selections == [{"task": "pss", "version": "10-likert", "session": "ses-1"}]


def test_session_all_registers_every_detected_session():
    assert iter_session_registration_values(session_override="all", detected_sessions=["1", "2", "all", "2", ""]) == ["1", "2"]
    assert iter_session_registration_values(session_override="ses-3", detected_sessions=["1"]) == ["ses-3"]
    assert iter_session_registration_values(session_override=None, detected_sessions=["1"]) == []


def test_stale_limesurvey_sidecars_go_for_other_sources_but_not_for_limesurvey(tmp_path):
    survey = tmp_path / "sub-1" / "survey"
    survey.mkdir(parents=True)
    stale = survey / "sub-1_task-x_tool-limesurvey_survey.tsv"
    stale.write_text("old", encoding="utf-8")
    fresh = survey / "sub-1_task-x_survey.tsv"
    fresh.write_text("new", encoding="utf-8")

    assert cleanup_stale_tool_limesurvey_sidecars(copied_output_paths=[fresh], source_suffix=".lsa") == []
    assert stale.exists()
    assert cleanup_stale_tool_limesurvey_sidecars(copied_output_paths=[fresh], source_suffix=".csv") == [stale]
    assert not stale.exists() and fresh.exists()


def test_applied_value_offsets_are_synced_into_the_recipes(world, monkeypatch):
    project, _staged, _source = world
    seen = {}
    monkeypatch.setattr(
        "src.converters.survey.sync_project_survey_recipe_offsets",
        lambda **kw: seen.update(kw) or {"updated_tasks": ["pss"], "missing_tasks": [], "errors": []},
    )
    result = _save(world, convert_result=SimpleNamespace(
        tasks_included=["pss"], detected_sessions=[], applied_value_offsets={"pss": -1.0}, value_offset_application_counts={"pss": 3},
    ))

    assert seen["project_root"] == project and seen["task_value_offsets"] == {"pss": -1.0}
    assert result.recipe_offset_summary["updated_tasks"] == ["pss"]


def test_tasks_are_read_from_the_file_names_of_the_output(tmp_path):
    (tmp_path / "sub-1").mkdir()
    (tmp_path / "sub-1" / "sub-1_task-pss_survey.tsv").write_text("", encoding="utf-8")
    (tmp_path / "sub-1" / "sub-1_task-gad7_survey.tsv").write_text("", encoding="utf-8")
    assert extract_tasks_from_output(tmp_path) == ["gad7", "pss"]


def test_extra_pairs_are_copied_with_the_converted_files(world):
    project, _staged, source = world
    template = source.parent / "biometrics-grip.json"
    template.write_text("{}", encoding="utf-8")
    result = _save(world, extra_pairs=[(template, project / "code" / "library" / "biometrics" / "biometrics-grip.json")])
    assert (project / "code" / "library" / "biometrics" / "biometrics-grip.json").exists()
    assert "code/library/biometrics/biometrics-grip.json" in result.copied_paths
    assert all(p.name != "biometrics-grip.json" for p in result.output_paths)  # not a converted file


def test_template_copies_are_planned_for_the_used_tasks_the_project_lacks(tmp_path):
    from src.conversion_to_project import plan_template_copies

    library = tmp_path / "lib"
    (library / "biometrics").mkdir(parents=True)
    for task in ("grip", "fitness"):
        (library / "biometrics" / f"biometrics-{task}.json").write_text("{}", encoding="utf-8")
    project = tmp_path / "proj"
    have = project / "code" / "library" / "biometrics"
    have.mkdir(parents=True)
    (have / "biometrics-grip.json").write_text("{}", encoding="utf-8")

    pairs = plan_template_copies("biometrics", library, ["grip", "fitness", "ghost"], project)

    assert [(s.name, d.name) for s, d in pairs] == [("biometrics-fitness.json", "biometrics-fitness.json")]
    assert plan_template_copies("biometrics", library, [], project) == []


def _physio_world(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "project.json").write_text(json.dumps({"Sessions": []}), encoding="utf-8")
    staged = tmp_path / "staged"
    folder = staged / "sub-001" / "ses-1" / "physio"
    folder.mkdir(parents=True)
    (folder / "sub-001_ses-1_task-rest_physio.tsv.gz").write_text("x", encoding="utf-8")
    converted = [SimpleNamespace(success=True, session="1", target_folder="physio", task="rest")]
    return project, staged, converted


def _save_physio(tmp_path, **overrides):
    from src.conversion_to_project import save_physio_batch_to_project

    project, staged, converted = _physio_world(tmp_path)
    kwargs = dict(
        project_root=project, staged_root=staged, converted=converted, dataset_name="demo", dest_root="root",
        flat_structure=False, modality_filter="all", subject_rewrite_mode="keep",
    )
    kwargs.update(overrides)
    return project, save_physio_batch_to_project(**kwargs)


def test_physio_files_keep_their_structure_under_the_project_root(tmp_path):
    project, saved = _save_physio(tmp_path)
    assert (project / "sub-001" / "ses-1" / "physio" / "sub-001_ses-1_task-rest_physio.tsv.gz").exists()
    assert saved.output_paths and saved.registered_sessions == ["1"]


def test_physio_files_can_go_flat_into_rawdata(tmp_path):
    project, _saved = _save_physio(tmp_path, dest_root="rawdata", flat_structure=True)
    assert (project / "rawdata" / "physio" / "sub-001_ses-1_task-rest_physio.tsv.gz").exists()


def test_a_cancelled_physio_save_raises_before_anything_is_copied(tmp_path):
    from src.conversion_to_project import ConversionCancelled

    with pytest.raises(ConversionCancelled):
        _save_physio(tmp_path, cancel_check=lambda: True)
    assert not list((tmp_path / "proj").glob("sub-*"))


def _renamed(tmp_path, name="sub-1234_ses-1_physio.edf"):
    source = tmp_path / "upload_00000.edf"
    source.write_text("EDF", encoding="utf-8")
    project = tmp_path / "proj"
    project.mkdir()
    return project, source, name


def _save_renamed(tmp_path, **overrides):
    from src.batch_convert import parse_bids_filename
    from src.conversion_to_project import save_renamed_to_project

    project, source, name = _renamed(tmp_path)
    kwargs = dict(
        project_root=project, items=[(source, name)], dest_root="root", flat_structure=False, modality="physio",
        organize=True, subject_rewrite_mode="keep", parse_bids_filename=parse_bids_filename,
    )
    kwargs.update(overrides)
    return project, save_renamed_to_project(**kwargs)


def test_a_renamed_file_is_organized_by_subject_session_and_modality(tmp_path):
    project, saved = _save_renamed(tmp_path)
    assert (project / "sub-1234" / "ses-1" / "physio" / "sub-1234_ses-1_physio.edf").read_text(encoding="utf-8") == "EDF"
    assert saved.warnings == ["Subject folder sub-1234 did not exist and will be created in project."]


def test_without_organize_the_file_lands_at_the_destination_root_under_its_new_name(tmp_path):
    project, _saved = _save_renamed(tmp_path, organize=False)
    assert (project / "sub-1234_ses-1_physio.edf").exists()


def test_a_flat_copy_goes_into_the_modality_folder_of_rawdata(tmp_path):
    project, _saved = _save_renamed(tmp_path, dest_root="rawdata", flat_structure=True)
    assert (project / "rawdata" / "physio" / "sub-1234_ses-1_physio.edf").exists()


def test_the_subject_label_can_be_shortened_to_its_last_three_digits(tmp_path):
    project, _saved = _save_renamed(tmp_path, subject_rewrite_mode="last3")
    assert (project / "sub-234" / "ses-1" / "physio" / "sub-234_ses-1_physio.edf").exists()


def test_an_existing_subject_folder_gives_no_warning(tmp_path):
    project, source, name = _renamed(tmp_path)
    (project / "sub-1234").mkdir()
    from src.batch_convert import parse_bids_filename
    from src.conversion_to_project import save_renamed_to_project

    saved = save_renamed_to_project(
        project_root=project, items=[(source, name)], dest_root="root", flat_structure=False, modality="physio",
        organize=True, subject_rewrite_mode="keep", parse_bids_filename=parse_bids_filename,
    )
    assert saved.warnings == []


def test_a_conversion_leaves_a_bidsignore_that_hides_the_prism_folders(world):
    project, _staged, _source = world
    _save(world)
    assert "survey/" in (project / ".bidsignore").read_text(encoding="utf-8").splitlines()


GOOD_DD = '{"Name": "Dance_and_Brain", "BIDSVersion": "1.10.1"}'
PLACEHOLDER_DD = '{"Name": "PRISM Biometrics Dataset", "BIDSVersion": "1.8.0"}'


def test_a_conversion_never_replaces_the_projects_dataset_description(world):
    project, staged, _source = world
    (project / "dataset_description.json").write_text(GOOD_DD, encoding="utf-8")
    (staged / "dataset_description.json").write_text(PLACEHOLDER_DD, encoding="utf-8")
    result = _save(world)
    assert (project / "dataset_description.json").read_text(encoding="utf-8") == GOOD_DD
    assert "PRISM Biometrics" not in (project / "project.json").read_text(encoding="utf-8")
    assert "dataset_description.json" not in result.copied_paths
    assert (staged / "dataset_description.json").read_text(encoding="utf-8") == PLACEHOLDER_DD  # validation still reads it


def test_a_dangling_dataset_description_link_in_the_project_is_kept_too(world):
    project, staged, _source = world
    (project / "dataset_description.json").symlink_to(project / "gone.json")
    (staged / "dataset_description.json").write_text(PLACEHOLDER_DD, encoding="utf-8")
    _save(world)
    assert (project / "dataset_description.json").is_symlink() and not (project / "gone.json").exists()


def test_a_project_without_dataset_description_gets_the_staged_one(world):
    project, staged, _source = world
    (staged / "dataset_description.json").write_text(PLACEHOLDER_DD, encoding="utf-8")
    _save(world)
    assert (project / "dataset_description.json").read_text(encoding="utf-8") == PLACEHOLDER_DD



def _twelve_item_world(world, existing_answers, new_answers):
    from tests.test_subject_copies import ITEMS, _project

    project, staged, _source = world
    _project(project, {"sub-x": ({}, existing_answers, "1")}, demo_columns=())
    folder = staged / "sub-001" / "ses-1" / "survey"
    (folder / "sub-001_ses-1_task-pss_survey.tsv").write_text("\t".join(ITEMS) + "\n" + "\t".join(map(str, new_answers)) + "\n")


def test_saving_warns_when_a_new_subject_copies_one_already_in_the_project(world):
    from tests.test_subject_copies import ANSWERS

    _twelve_item_world(world, ANSWERS, ANSWERS)
    logged = []

    result = _save(world, log_fn=lambda message, level="info": logged.append((level, message)))

    [warning] = [m for level, m in logged if level == "warning" and "sub-001" in m]
    assert "sub-x" in warning and "100%" in warning and result.warnings == [warning]


def test_saving_says_nothing_about_copies_for_different_answers(world):
    from tests.test_subject_copies import ANSWERS

    _twelve_item_world(world, ANSWERS, [3, 1, 2] * 4)
    assert _save(world).warnings == []


def test_saving_does_not_look_for_copies_outside_surveys(world):
    from tests.test_subject_copies import ANSWERS

    _twelve_item_world(world, ANSWERS, ANSWERS)
    assert _save(world, modality="biometrics").warnings == []


def test_a_failing_copy_check_never_fails_a_saved_import(world, monkeypatch):
    import src.subject_copies as subject_copies

    def broken(_root):
        raise OSError("unreadable")

    monkeypatch.setattr(subject_copies, "find_subject_copies", broken)
    logged = []

    result = _save(world, log_fn=lambda message, level="info": logged.append((level, message)))

    assert (world[0] / "task-pss_survey.json").exists()
    assert result.warnings == [] and any(level == "warning" and "copied subjects" in m for level, m in logged)
