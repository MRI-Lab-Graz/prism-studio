"""CLI: commands that write rawdata refuse on a closed project; every command is classified.

Spec: docs/superpowers/specs/2026-12-02-rawdata-close-design.md
"""

import argparse
import json
import sys
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "app"))

from src.cli.dispatch import RAWDATA_WRITERS, dispatch_prism_tools  # noqa: E402
from src.rawdata_state import RawDataClosedError, require_rawdata_open  # noqa: E402

PROJECT = {
    "Basics": {"Name": "Demo", "Authors": ["A"], "Keywords": ["k"]},
    "StudyDesign": {"Timepoints": "single"},
}


def _project(root, status):
    data = dict(PROJECT)
    if status:
        data["RawData"] = {"Status": status, "Version": 1}
    (root / "project.json").write_text(json.dumps(data), encoding="utf-8")
    return root


def _run(args, handler_name):
    handler = MagicMock()
    parsers = {"root": MagicMock(), args.command: MagicMock()}
    dispatch_prism_tools(args, parsers=parsers, handlers={handler_name: handler})
    return handler


def test_writer_refused_on_closed_project(tmp_path, capsys):
    _project(tmp_path, "closed")
    args = Namespace(command="survey", action="convert", project=str(tmp_path), output=None)
    handler = MagicMock()
    with pytest.raises(SystemExit) as exc:
        dispatch_prism_tools(
            args,
            parsers={"root": MagicMock(), "survey": MagicMock()},
            handlers={"survey_convert": handler},
        )
    assert exc.value.code == 2
    assert "rawdata reopen" in capsys.readouterr().out
    handler.assert_not_called()


def test_writer_runs_on_open_project(tmp_path):
    _project(tmp_path, None)
    args = Namespace(command="survey", action="convert", project=str(tmp_path), output=None)
    _run(args, "survey_convert").assert_called_once()


def test_reopened_project_is_writable_again(tmp_path):
    _project(tmp_path, "open")
    args = Namespace(command="dataset", action="rename-subjects", project=str(tmp_path))
    _run(args, "dataset_rename_subjects").assert_called_once()


def test_non_writers_run_on_closed_project(tmp_path):
    _project(tmp_path, "closed")
    for command, action, name in [
        ("methods", "generate", "methods_generate"),
        ("export", "project", "export_project"),
        ("rawdata", "reopen", "rawdata_reopen"),
        ("session-map", "show", "session_map_show"),
    ]:
        args = Namespace(command=command, action=action, project=str(tmp_path))
        _run(args, name).assert_called_once()


def test_output_inside_closed_project_is_refused(tmp_path):
    _project(tmp_path, "closed")
    inside = tmp_path / "sub-001" / "survey"
    args = Namespace(command="survey", action="convert", project=None, output=str(inside))
    with pytest.raises(SystemExit):
        dispatch_prism_tools(
            args,
            parsers={"root": MagicMock(), "survey": MagicMock()},
            handlers={"survey_convert": MagicMock()},
        )


def test_output_elsewhere_is_fine(tmp_path):
    closed = tmp_path / "closed"
    elsewhere = tmp_path / "elsewhere"
    closed.mkdir()
    elsewhere.mkdir()
    _project(closed, "closed")
    args = Namespace(command="survey", action="convert", project=None, output=str(elsewhere))
    _run(args, "survey_convert").assert_called_once()


def test_participants_fix_bids_checks_its_file(tmp_path):
    _project(tmp_path, "closed")
    tsv = tmp_path / "participants.tsv"
    tsv.write_text("participant_id\n", encoding="utf-8")
    args = Namespace(command="participants", action="fix-bids", file=str(tsv))
    with pytest.raises(SystemExit):
        dispatch_prism_tools(
            args,
            parsers={"root": MagicMock(), "participants": MagicMock()},
            handlers={"participants_fix_bids": MagicMock()},
        )


def test_json_editor_save_checks_its_project_not_its_source_file(tmp_path):
    closed = tmp_path / "closed"
    other = tmp_path / "open"
    closed.mkdir()
    other.mkdir()
    _project(closed, "closed")
    _project(other, None)
    source = closed / "sidecar.json"  # the file saved INTO the open project happens to lie in a closed one
    source.write_text("{}", encoding="utf-8")
    args = Namespace(command="json-editor", action="save", project=str(other), file=str(source))
    _run(args, "json_editor_save").assert_called_once()
    args = Namespace(command="json-editor", action="save", project=str(closed), file=str(tmp_path / "x.json"))
    with pytest.raises(SystemExit):
        dispatch_prism_tools(
            args,
            parsers={"root": MagicMock(), "json-editor": MagicMock()},
            handlers={"json_editor_save": MagicMock()},
        )


def test_guard_finds_the_project_from_a_path_inside_it(tmp_path):
    _project(tmp_path, "closed")
    with pytest.raises(RawDataClosedError):
        require_rawdata_open(tmp_path / "sub-001" / "survey" / "x.tsv")


# ---- every command is classified -------------------------------------------------

NOT_WRITERS = {
    # whole commands
    "settings": "app settings",
    "rawdata": "closes and reopens rawdata itself",
    "session-map": "code/mapping/sessions.json, import configuration",
    "run-map": "code/mapping/runs.json, import configuration",
    "mapping": "moves mapping files inside code/, import configuration",
    "session-order": "code/session_order.tsv, import configuration",
    "preregistration": "a draft document",
    "methods": "report output",
    "sessions": "import session assignments, not data",
    "merge-versions": "builds a new output folder from schemas, not a project",
    "save-gate": "git hook check",
    "datalad": "version control state, not data content",
    "demo": "creates a new demo project",
    "recipes": "scoring recipes (derivatives and code), no rawdata",
    "terms": "term registry and links",
    "spec": "specification proposals and the project's code/specification",
    "modality": "specification proposal",
    "modality-version": "schema pins in project.json",
    "library": "templates in the library",
    "doi": "lookup",
    "orcid": "lookup",
    "template-export": "writes templates to an output folder",
    "export": "writes a copy to an output folder, never the project",
    "rsync": "transport, not a data edit (sync is Worldline's job)",
    # single actions
    ("participants", "detect-id"): "read",
    ("participants", "preview"): "read",
    ("participants", "copies"): "read",
    ("participants", "neurobagel-schema"): "writes an output file",
    ("participants", "save-mapping"): "import configuration",
    ("project", "generate-readme"): "README, not rawdata",
    ("project", "regenerate-citation"): "CITATION.cff, not rawdata",
    ("project", "set-schema-version"): "project.json pin",
    ("project", "fixable"): "read",
    ("survey", "import-excel"): "template into the library",
    ("survey", "validate"): "read",
    ("survey", "export-lss"): "export",
    ("survey", "export-pavlovia"): "export",
    ("survey", "customizer-groups"): "read",
    ("survey", "export-lss-customized"): "export",
    ("survey", "export-questionnaire-docx"): "export",
    ("survey", "item-map"): "code/ mapping",
    ("survey", "answer-codes"): "read",
    ("survey", "detect-columns"): "read",
    ("survey", "detect-version-contexts"): "read",
    ("survey", "prepare-pavlovia"): "export",
    ("survey", "import-lsq"): "template into the library",
    ("survey", "import-limesurvey-batch"): "legacy batch, refused in any project",
    ("survey", "i18n-migrate"): "template language files",
    ("survey", "i18n-build"): "template language files",
    ("survey", "i18n-autotranslate"): "template language files",
    ("biometrics", "detect"): "read",
    ("biometrics", "import-excel"): "template into the library",
    ("biosample", "template"): "template into an output folder",
    ("dataset", "build-biometrics-smoketest"): "builds a new dataset in its output",
    ("dataset", "build-hostile-demo"): "builds a new dataset in its output",
    ("dataset", "validation-matrix"): "report",
    ("dataset", "cleanup-project-metadata"): "project.json, not rawdata",
    ("environment", "scan-mri"): "read, report",
    ("environment", "preview"): "read",
    ("file-management", "raw-peek"): "read",
    ("json-editor", "validate"): "read",
    ("project", "mark"): "the PRISM marker in project.json, not rawdata",
}


def _leaves():
    from src.cli.parser import build_prism_tools_parsers

    parser, _ = build_prism_tools_parsers(REPO)

    def subs(p):
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                return a.choices
        return {}

    for command, sub in subs(parser).items():
        actions = subs(sub)
        if not actions:
            yield command, None
        for action in actions:
            yield command, action


def test_every_command_is_a_writer_or_has_a_reason():
    unclassified = [
        (c, a)
        for c, a in _leaves()
        if (c, a) not in RAWDATA_WRITERS
        and (c, a) not in NOT_WRITERS
        and c not in NOT_WRITERS
    ]
    assert not unclassified, (
        "Classify these commands: add to RAWDATA_WRITERS (they change rawdata) or to "
        f"NOT_WRITERS with a reason: {unclassified}"
    )


def test_no_command_is_in_both_lists():
    both = [k for k in RAWDATA_WRITERS if k in NOT_WRITERS or k[0] in NOT_WRITERS]
    assert not both
