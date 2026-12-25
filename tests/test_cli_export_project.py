"""`prism_tools.py export project` is Studio's export: the same options, the same gate, the same zip (THE RULE, CLAUDE.md)."""

import argparse
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from src import export_options as eo  # noqa: E402
from src.cli.commands.export import cmd_export_project, export_data_from_args  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app"


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "study"
    (project / "sub-001").mkdir(parents=True)
    (project / "dataset_description.json").write_text('{"Name": "N"}', encoding="utf-8")
    (project / "participants.tsv").write_text("participant_id\nsub-001\n", encoding="utf-8")
    (project / "sub-001" / "sub-001_task-x_survey.tsv").write_text("v\n1\n", encoding="utf-8")
    return project


def _args(project, **overrides):
    args = dict(
        project=str(project), output_folder=None, no_anonymize=False, no_mask_questions=False, preset="standard",
        include_sourcedata=False, include_derivatives=True, include_code=True, include_analysis=False, exclude_subject=None,
        exclude_session=None, exclude_modality=None, exclude_acq=None, exclude_task=None, scrub_mri_json=False,
        scrub_group=None, phenotype_bridge=False, repository_mode=None, validation_mode="ignore", where=None,
    )
    args.update(overrides)
    return SimpleNamespace(**args)


def test_the_command_writes_the_zip_next_to_the_project_like_studios_default(tmp_path, capsys):
    project = _project(tmp_path)
    cmd_export_project(_args(project, no_anonymize=True))
    zip_path = tmp_path / eo.export_zip_name("study", False, "standard")
    assert zip_path.exists() and "dataset_description.json" in zipfile.ZipFile(zip_path).namelist()
    assert str(zip_path) in capsys.readouterr().out


def test_the_options_the_flags_build_are_the_options_studios_page_sends(tmp_path):
    data = export_data_from_args(_args(
        _project(tmp_path), no_anonymize=True, preset="upload_ready", exclude_subject=["sub-01"], exclude_acq=["anat=a", "anat=b"],
        exclude_task=["func=rest"], repository_mode="datalad_preserving", scrub_group=["A"], scrub_mri_json=True,
    ))
    assert data == {
        "anonymize": False, "mask_questions": True, "export_preset": "upload_ready", "include_derivatives": True,
        "include_sourcedata": False, "include_code": True, "include_analysis": False, "exclude_subjects": ["sub-01"],
        "exclude_sessions": [], "exclude_modalities": [], "exclude_acq": {"anat": ["a", "b"]}, "exclude_tasks": {"func": ["rest"]},
        "scrub_mri_json": True, "scrub_mri_json_groups": ["A"], "export_phenotype_bridge": False,
        "repository_mode": "datalad_preserving", "validation_mode": "ignore",
        "output_folder": None, "materialize_annex_content": False, "init_git_lfs_repo": True, "where": [],
    }


def test_every_option_studio_understands_has_a_flag():
    from src.cli.parser import build_prism_tools_parsers

    _root, parsers = build_prism_tools_parsers(APP)
    sub = [a for a in parsers["export"]._actions if isinstance(a, argparse._SubParsersAction)][0]
    flags = {a.dest for a in sub.choices["project"]._actions}
    needed = {"project", "output_folder", "preset", "include_sourcedata", "include_analysis", "scrub_mri_json", "phenotype_bridge",
              "repository_mode", "validation_mode", "exclude_subject", "exclude_session", "exclude_modality", "exclude_acq", "exclude_task"}
    assert needed <= flags, sorted(needed - flags)


def test_a_failing_validation_blocks_the_export_and_exits_nonzero(tmp_path, monkeypatch, capsys):
    project = _project(tmp_path)
    monkeypatch.setattr(eo, "run_pre_export_validation", lambda *a: "Export blocked: 1 error")
    with pytest.raises(SystemExit) as exit_info:
        cmd_export_project(_args(project, validation_mode="both"))
    assert exit_info.value.code == 1 and "Export blocked" in capsys.readouterr().out
    assert not list(tmp_path.glob("*.zip"))


def test_the_command_warns_about_scans_that_are_not_defaced_like_studios_export_status(tmp_path, capsys, monkeypatch):
    from unittest.mock import patch

    project = _project(tmp_path)
    report = [{"status": "not_defaced"}, {"status": "defaced"}, {"status": "unknown"}]
    with patch("src.mri_json_scrubber.build_defacing_report", lambda *a, **k: report):
        cmd_export_project(_args(project, no_anonymize=True))
    out = capsys.readouterr().out
    assert "includes 2 anatomical scans that are not defaced" in out and "Exported to" in out  # a warning, not a block


def _cohort_project(tmp_path: Path) -> Path:
    project = _project(tmp_path)
    (project / "sub-002").mkdir()
    (project / "sub-002" / "sub-002_task-x_survey.tsv").write_text("v\n2\n", encoding="utf-8")
    (project / "participants.tsv").write_text("participant_id\tcohort\nsub-001\t2026\nsub-002\t2027\n", encoding="utf-8")
    return project


def _subjects(zip_path: Path) -> set[str]:
    return {name.split("/")[0] for name in zipfile.ZipFile(zip_path).namelist() if name.split("/")[0].startswith("sub-")}


def test_where_exports_only_the_selected_subjects_in_the_cli_and_in_studio(tmp_path, capsys):
    """THE RULE: `export project --where` and Studio's `where` option (one run_project_export) give the same zip."""
    project = _cohort_project(tmp_path)
    cmd_export_project(_args(project, no_anonymize=True, where=["cohort=2026"]))
    cli_zip = tmp_path / eo.export_zip_name("study", False, "standard")
    assert _subjects(cli_zip) == {"sub-001"}

    studio_zip = tmp_path / "studio.zip"
    eo.run_project_export(project, studio_zip, {"anonymize": False, "validation_mode": "ignore", "where": ["cohort=2026"]})
    assert _subjects(studio_zip) == {"sub-001"}
    assert sorted(zipfile.ZipFile(cli_zip).namelist()) == sorted(zipfile.ZipFile(studio_zip).namelist())


def test_where_adds_to_exclude_subject(tmp_path):
    project = _cohort_project(tmp_path)
    out = tmp_path / "both.zip"
    eo.run_project_export(project, out, {"anonymize": False, "validation_mode": "ignore",
                                         "where": ["cohort=2026,2027"], "exclude_subjects": ["sub-002"]})
    assert _subjects(out) == {"sub-001"}


def test_where_that_matches_nobody_stops_the_export(tmp_path):
    project = _cohort_project(tmp_path)
    with pytest.raises(ValueError, match="matches no subject"):
        eo.run_project_export(project, tmp_path / "none.zip", {"validation_mode": "ignore", "where": ["cohort=1999"]})


def test_folder_export_where_that_matches_nobody_says_so_without_a_traceback(tmp_path, capsys):
    from src.cli.commands.export import cmd_export_folder

    project = _cohort_project(tmp_path)
    with pytest.raises(SystemExit):
        cmd_export_folder(_args(project, where=["cohort=1999"]))
    assert "matches no subject" in capsys.readouterr().out


def test_where_that_selects_only_subjects_missing_from_the_project_stops_the_export(tmp_path):
    """participants.tsv lists sub-101 (cohort 2030) but only sub-001 and sub-002 exist: not an empty export."""
    project = _cohort_project(tmp_path)
    with (project / "participants.tsv").open("a", encoding="utf-8") as f:
        f.write("sub-101\t2030\n")
    with pytest.raises(ValueError, match="matches no subject"):
        eo.run_project_export(project, tmp_path / "ghost.zip", {"validation_mode": "ignore", "where": ["cohort=2030"]})


@pytest.mark.parametrize("route", ["folder", "git-lfs", "annex-availability"])
def test_studio_export_routes_answer_a_where_that_matches_nobody_with_400(tmp_path, route):
    import importlib

    from flask import Flask

    project = _cohort_project(tmp_path)
    handlers = importlib.import_module("src.web.blueprints.projects_export_blueprint")
    app = Flask(__name__, root_path=str(APP))
    app.register_blueprint(handlers.projects_export_bp)
    reply = app.test_client().post(f"/api/projects/export/{route}", json={"project_path": str(project), "where": ["cohort=1999"]})
    assert reply.status_code == 400
    assert "matches no subject" in reply.get_json()["error"]


def test_studio_zip_export_answers_a_where_that_matches_nobody_with_400(tmp_path):
    import importlib

    from flask import Flask

    project = _cohort_project(tmp_path)
    handlers = importlib.import_module("src.web.blueprints.projects_export_blueprint")
    app = Flask(__name__, root_path=str(APP))
    app.register_blueprint(handlers.projects_export_bp)
    reply = app.test_client().post("/api/projects/export", json={"project_path": str(project), "where": ["cohort=1999"], "validation_mode": "ignore"})
    assert reply.status_code == 400 and "matches no subject" in reply.get_json()["error"]


@pytest.mark.parametrize("kind", ["zip", "folder", "template", "defacing"])
def test_no_export_writes_into_the_project_it_exports(tmp_path, kind):
    """An export inside the project packs itself and grows until the disk is full."""
    from src.project_manager import ProjectManager
    from src.project_template_export import export_project_template_zip

    from src.mri_json_scrubber import prepare_defacing_export_copy
    from src.project_export import export_project

    project = _project(tmp_path)
    target = project / "sub-001"
    before = sorted(project.rglob("*"))
    run = {
        # a small file only: the export itself must refuse, or this zip would contain itself
        "zip": lambda: export_project(project, target / "out.zip", anonymize=False),
        "folder": lambda: ProjectManager().export_project_to_plain_folder(project, output_root=target),
        "template": lambda: export_project_template_zip(project, project / "code" / "out.zip"),
        "defacing": lambda: prepare_defacing_export_copy(project, target),
    }[kind]
    try:
        result = run()
    except ValueError as exc:
        result = {"success": False, "error": str(exc)}
    assert result["success"] is False and "inside the project" in result["error"]
    assert sorted(project.rglob("*")) == before


@pytest.mark.parametrize("kind", ["zip", "folder", "template", "defacing"])
def test_no_export_follows_a_link_that_leaves_the_project(tmp_path, kind):
    from src.mri_json_scrubber import prepare_defacing_export_copy
    from src.project_export import export_project
    from src.project_manager import ProjectManager
    from src.project_template_export import export_project_template_zip

    project = _project(tmp_path)
    outside = tmp_path / "private"
    outside.mkdir()
    (outside / "secret.txt").write_text("SECRET", encoding="utf-8")
    annexed = tmp_path / ".git" / "annex" / "objects" / "kept.txt"  # a nested project's annex lives in the parent
    annexed.parent.mkdir(parents=True)
    annexed.write_text("ANNEXED", encoding="utf-8")
    foreign = tmp_path / "other-study" / ".git" / "annex" / "objects" / "theirs.txt"
    foreign.parent.mkdir(parents=True)
    foreign.write_text("SECRET", encoding="utf-8")
    (project / "theirs.txt").symlink_to(foreign)
    anat = project / "sub-001" / "anat"  # the folder the defacing copy walks
    (project / "code").mkdir()
    anat.mkdir()
    for folder in (project / "code" if kind == "template" else anat, project):
        (folder / "file_link.txt").symlink_to(outside / "secret.txt")
        (folder / "dir_link").symlink_to(outside, target_is_directory=True)
        (folder / "annexed.txt").symlink_to(annexed)
    (anat / "sub-001_T1w.nii.gz").write_bytes(b"real scan")  # the defacing copy only takes scans
    (anat / "sub-001_T2w.nii.gz").symlink_to(outside / "secret.txt")
    out = tmp_path / "out"
    out.mkdir()

    if kind == "zip":
        export_project(project, out / "out.zip", anonymize=False)
    elif kind == "template":
        export_project_template_zip(project, out / "out.zip")
    elif kind == "folder":
        assert ProjectManager().export_project_to_plain_folder(project, output_root=out)["success"]
    else:
        assert prepare_defacing_export_copy(project, out)["success"]

    contents = []
    for path in out.rglob("*"):
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                contents += [archive.read(name) for name in archive.namelist()]
        elif path.is_file():
            contents.append(path.read_bytes())
    assert not any(b"SECRET" in data for data in contents)
    if kind != "defacing":
        assert any(b"ANNEXED" in data for data in contents)


def test_a_linked_code_folder_that_leaves_the_project_is_not_exported(tmp_path):
    from src.project_export import export_project

    project = _project(tmp_path)
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "secret.txt").write_text("SECRET", encoding="utf-8")
    (project / "code").symlink_to(tmp_path / "private", target_is_directory=True)

    export_project(project, tmp_path / "out.zip", anonymize=False, include_code=True)

    with zipfile.ZipFile(tmp_path / "out.zip") as archive:
        assert not any(b"SECRET" in archive.read(name) for name in archive.namelist())


def test_a_damaged_json_file_is_named_by_the_export(tmp_path):
    from src.project_export import export_project

    project = _project(tmp_path)
    (project / "sub-001" / "bad.json").write_text("{ not json", encoding="utf-8")

    with pytest.raises(ValueError, match="bad.json"):
        export_project(project, tmp_path / "out.zip", anonymize=False)


def test_the_phenotype_bridge_does_not_read_linked_files_outside_the_project(tmp_path):
    from src.project_export import export_project

    project = _project(tmp_path)
    (tmp_path / "theirs.tsv").write_text("q1\nSECRETVALUE\n", encoding="utf-8")
    survey = project / "sub-001" / "ses-1" / "survey"
    survey.mkdir(parents=True)
    (survey / "sub-001_ses-1_task-x_survey.tsv").symlink_to(tmp_path / "theirs.tsv")

    export_project(project, tmp_path / "out.zip", anonymize=False, export_phenotype_bridge=True)

    with zipfile.ZipFile(tmp_path / "out.zip") as archive:
        assert not any(b"SECRETVALUE" in archive.read(name) for name in archive.namelist())


def test_the_command_leaves_out_code_and_derivatives_unless_asked_like_studio():
    from src.cli.parser import build_prism_tools_parsers
    from src.cli.services.export_args import export_data_from_args

    parser, _ = build_prism_tools_parsers(Path(__file__).resolve().parents[1] / "app")
    base = ["export", "project", "--project", "x"]
    data = export_data_from_args(parser.parse_args(base))
    assert (data["include_code"], data["include_derivatives"]) == (False, False)
    data = export_data_from_args(parser.parse_args([*base, "--include-code", "--include-derivatives"]))
    assert (data["include_code"], data["include_derivatives"]) == (True, True)
