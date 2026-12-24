"""A prism_tools command that reads a project pins every modality in use that has no pin (what Studio does when a
project is opened), so a CLI-only run never works silently against the latest schema."""
import json
from argparse import Namespace

from test_modality_version_update_check import _project

from src.modality_versions import current_version, read_pins


def _run(args):
    from src.cli.dispatch import dispatch_prism_tools

    called = []
    dispatch_prism_tools(args, {"root": None}, {"anonymize": lambda a: called.append(a)})
    return called


def _ready_project(tmp_path, **kw):
    project = _project(tmp_path, **kw)
    (project / "project.json").write_text(
        json.dumps(
            {
                "Basics": {"Name": "x", "Authors": ["a"], "Keywords": ["k"]},
                "StudyDesign": {"Timepoints": "single"},
                **json.loads((project / "project.json").read_text(encoding="utf-8")),
            }
        ),
        encoding="utf-8",
    )
    return project


def test_a_command_on_an_unpinned_project_pins_it_and_says_so(tmp_path, capsys):
    project = _ready_project(tmp_path)

    assert _run(Namespace(command="anonymize", project=str(project)))

    assert read_pins(project)[0] == {"survey": current_version("survey")}
    assert "SchemaVersion is required" in capsys.readouterr().err


def test_a_blocked_modality_stays_unpinned_and_is_named(tmp_path, capsys):
    project = _ready_project(tmp_path, broken=("old",))

    _run(Namespace(command="anonymize", project=str(project)))

    assert read_pins(project)[0] == {}
    assert "survey-old.json" in capsys.readouterr().err


def test_modality_version_commands_do_their_own_pinning(tmp_path):
    from src.cli.dispatch import ensure_pins_for_command

    project = _ready_project(tmp_path)
    ensure_pins_for_command(Namespace(command="modality-version", project=str(project)))

    assert read_pins(project)[0] == {}


def test_a_project_with_closed_rawdata_is_not_written_to(tmp_path, monkeypatch):
    import src.rawdata_state as state
    from src.cli.dispatch import ensure_pins_for_command

    project = _ready_project(tmp_path)
    monkeypatch.setattr(state, "rawdata_status", lambda root: "closed")

    ensure_pins_for_command(Namespace(command="validate", project=str(project)))

    assert read_pins(project)[0] == {}


def test_a_read_only_dataset_argument_is_not_written_to(tmp_path):
    from src.cli.dispatch import ensure_pins_for_command

    project = _ready_project(tmp_path)
    ensure_pins_for_command(Namespace(command="validate", project=None, dataset=str(project)))

    assert read_pins(project)[0] == {}


def test_a_failure_while_pinning_does_not_stop_the_command(tmp_path, monkeypatch, capsys):
    import src.modality_versions as mv
    from src.cli.dispatch import ensure_pins_for_command

    project = _ready_project(tmp_path)
    monkeypatch.setattr(mv, "pin_unpinned_in_use", lambda root: 1 / 0)

    ensure_pins_for_command(Namespace(command="validate", project=str(project)))

    assert "could not pin" in capsys.readouterr().err


def test_a_dry_run_writes_no_pins(tmp_path):
    from src.cli.dispatch import ensure_pins_for_command

    project = _ready_project(tmp_path)
    before = (project / "project.json").read_bytes()
    ensure_pins_for_command(Namespace(command="biometrics", project=str(project), dry_run=True))

    assert (project / "project.json").read_bytes() == before
