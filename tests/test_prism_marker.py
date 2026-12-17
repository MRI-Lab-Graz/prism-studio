"""The marker that says "this is a PRISM project": `PRISM.Version` in project.json (Worldline reads it)."""

import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "app")]

import src.prism_marker as pm  # noqa: E402
from src import __version__  # noqa: E402

os.environ.setdefault("PRISM_SKIP_VENV_CHECK", "1")


def _project(root, project=None, description=None):
    (root / "project.json").write_text(json.dumps({"TaskDefinitions": {}} if project is None else project), encoding="utf-8")
    (root / "dataset_description.json").write_text(
        json.dumps({"BIDSVersion": "1.10.1"} if description is None else description), encoding="utf-8")
    return root


def _read(root):
    return json.loads((root / "project.json").read_text(encoding="utf-8"))


def test_an_old_project_gets_the_marker_and_nothing_else_changes(tmp_path):
    _project(tmp_path, {"name": "Ä", "TaskDefinitions": {}})
    assert pm.mark_project(tmp_path)[0] == "marked"
    assert _read(tmp_path) == {"name": "Ä", "TaskDefinitions": {}, "PRISM": {"Version": __version__}}


@pytest.mark.parametrize("marker", [{"Version": "0.0.1"}, {}, "x"])
def test_an_existing_key_is_never_rewritten(tmp_path, marker):
    _project(tmp_path, {"TaskDefinitions": {}, "PRISM": marker})
    before = (tmp_path / "project.json").read_bytes()
    assert pm.mark_project(tmp_path / "project.json")[0] == "present"
    assert (tmp_path / "project.json").read_bytes() == before


@pytest.mark.parametrize("project, description", [
    ({"name": "foreign"}, None),
    (None, {"Name": "x"}),
    (None, {"BIDSVersion": ""}),
])
def test_what_is_not_a_prism_project_is_left_alone(tmp_path, project, description):
    _project(tmp_path, project, description)
    before = (tmp_path / "project.json").read_bytes()
    assert pm.mark_project(tmp_path)[0] == "not_prism"
    assert (tmp_path / "project.json").read_bytes() == before


def test_a_bids_dataset_gets_no_project_json(tmp_path):
    (tmp_path / "dataset_description.json").write_text('{"BIDSVersion": "1.10.1"}', encoding="utf-8")
    assert pm.mark_project(tmp_path)[0] == "not_prism"
    assert not (tmp_path / "project.json").exists()


@pytest.mark.parametrize("content", [b"{broken", b"\xff\xfe\x00", b"[1]"])
def test_an_unusable_project_json_is_skipped(tmp_path, content):
    _project(tmp_path)
    (tmp_path / "project.json").write_bytes(content)
    status, reason = pm.mark_project(tmp_path)
    assert status in ("failed", "not_prism") and reason
    assert (tmp_path / "project.json").read_bytes() == content


def test_a_missing_folder_fails_quietly(tmp_path):
    assert pm.mark_project(tmp_path / "gone")[0] == "failed"


@pytest.mark.skipif(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, reason="needs POSIX permissions")
def test_a_read_only_file_is_not_replaced(tmp_path):
    _project(tmp_path)
    pj = tmp_path / "project.json"
    pj.chmod(0o444)
    before = pj.read_bytes()
    assert pm.mark_project(tmp_path)[0] == "failed"
    assert pj.read_bytes() == before


@pytest.mark.skipif(os.name == "nt", reason="symlinks need rights on Windows")
def test_a_symlink_is_not_replaced(tmp_path):
    _project(tmp_path)
    pj = tmp_path / "project.json"
    pj.rename(tmp_path / "real.json")
    pj.symlink_to(tmp_path / "real.json")
    assert pm.mark_project(tmp_path)[0] == "failed"
    assert pj.is_symlink()


def test_line_endings_and_final_newline_are_kept(tmp_path):
    _project(tmp_path)
    pj = tmp_path / "project.json"
    pj.write_bytes(b'{\r\n  "TaskDefinitions": {}\r\n}\r\n')
    pm.mark_project(tmp_path)
    data = pj.read_bytes()
    assert b"PRISM" in data and data.endswith(b"}\r\n") and data.count(b"\n") == data.count(b"\r\n")


def test_a_failed_write_keeps_the_original(tmp_path, monkeypatch):
    _project(tmp_path)
    before = (tmp_path / "project.json").read_bytes()

    def boom(*args):
        raise OSError("disk full")

    monkeypatch.setattr(pm.os, "replace", boom)
    assert pm.mark_project(tmp_path)[0] == "failed"
    assert (tmp_path / "project.json").read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dataset_description.json", "project.json"]


def test_new_and_adopted_projects_carry_a_schema_valid_marker(tmp_path):
    import jsonschema

    from src.project_manager import ProjectManager

    schema = json.loads((REPO / "app/schemas/stable/project.schema.json").read_text(encoding="utf-8"))
    new = tmp_path / "new"
    assert ProjectManager().create_project(str(new), {"name": "new", "sessions": 1, "modalities": ["survey"]})["success"]
    adopted, had_json = tmp_path / "bids", tmp_path / "half"
    for root in (adopted, had_json):
        root.mkdir()
        (root / "dataset_description.json").write_text('{"Name": "b", "BIDSVersion": "1.10.1"}', encoding="utf-8")
    (had_json / "project.json").write_text('{"TaskDefinitions": {}}', encoding="utf-8")
    for root in (adopted, had_json):
        assert ProjectManager().init_on_existing_bids(str(root), {})["success"]
    for root in (new, adopted, had_json):
        marker = _read(root)["PRISM"]
        assert marker == {"Version": __version__}
        jsonschema.validate(marker, schema["properties"]["PRISM"])


def _cli(*argv):
    from src.cli.entrypoint import main

    old, sys.argv = sys.argv, ["prism_tools.py", *map(str, argv)]
    try:
        main()
    finally:
        sys.argv = old


def test_project_mark_works_on_an_unfinished_and_a_closed_project(tmp_path):
    _project(tmp_path, {"TaskDefinitions": {}, "RawData": {"Status": "closed"}})
    _cli("project", "mark", "--project", tmp_path)
    assert "PRISM" in _read(tmp_path)


def test_project_mark_exits_1_for_a_folder_that_is_not_prism(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        _cli("project", "mark", "--project", tmp_path)
    assert stop.value.code == 1
    assert "not_prism" in capsys.readouterr().out


def test_project_mark_recent_skips_a_missing_drive(tmp_path, capsys):
    import src.recent_projects as recent

    here = tmp_path / "here"
    here.mkdir()
    _project(here)
    recent.recent_projects_file().write_text(
        json.dumps([{"path": str(tmp_path / "unmounted")}, {"path": str(here)}]), encoding="utf-8")
    try:
        _cli("project", "mark", "--recent")
    finally:
        recent.recent_projects_file().unlink()
    out = capsys.readouterr().out
    assert f"marked: {here}" in out and "unmounted" not in out


def test_the_recent_projects_are_marked(monkeypatch, tmp_path):
    _project(tmp_path)
    monkeypatch.setattr(pm, "recent_project_paths", lambda: [str(tmp_path)])
    assert pm.mark_recent_projects() == [(str(tmp_path), "marked", "")]
    assert "PRISM" in _read(tmp_path)


def test_a_project_that_cannot_be_reached_does_not_stop_the_others(monkeypatch, tmp_path, caplog):
    locked, gone, here = tmp_path / "locked", tmp_path / "gone", tmp_path / "here"
    here.mkdir()
    _project(here)
    exists = Path.exists

    def deny(self, *args, **kwargs):
        if self == locked:
            raise PermissionError("no access")
        return exists(self, *args, **kwargs)

    monkeypatch.setattr(Path, "exists", deny)
    monkeypatch.setattr(pm, "recent_project_paths", lambda: [str(locked), str(gone), str(here)])
    assert pm.mark_recent_projects() == [(str(here), "marked", "")]
    assert str(locked) in caplog.text and str(gone) in caplog.text  # one log line for each skipped project


def test_absurdly_nested_json_is_skipped(tmp_path):
    _project(tmp_path)
    (tmp_path / "project.json").write_text("[" * 200000, encoding="utf-8")
    assert pm.mark_project(tmp_path)[0] == "failed"


def test_a_leftover_temp_file_would_stay_in_plain_git(tmp_path, monkeypatch):
    """Studio may be quit mid-write; the DataLad policy keeps *.json out of the annex."""
    _project(tmp_path)
    names = []
    monkeypatch.setattr(pm.os, "replace", lambda temp, target: names.append(Path(temp).name))
    pm.mark_project(tmp_path)
    assert names[0].endswith(".json")


def test_a_save_made_while_marking_is_not_overwritten(tmp_path, monkeypatch):
    _project(tmp_path)
    pj = tmp_path / "project.json"
    saved = b'{"TaskDefinitions": {}, "name": "saved meanwhile"}'
    marker = pm.new_marker

    def save_meanwhile():
        pj.write_bytes(saved)
        return marker()

    monkeypatch.setattr(pm, "new_marker", save_meanwhile)
    assert pm.mark_project(tmp_path)[0] == "failed"
    assert pj.read_bytes() == saved
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dataset_description.json", "project.json"]


def test_studio_marks_them_at_start_up_without_waiting():
    source = (REPO / "app/prism-studio.py").read_text(encoding="utf-8")
    assert "threading.Thread(target=mark_recent_projects, daemon=True).start()" in source


def test_start_up_forgets_recent_projects_whose_folder_is_gone(monkeypatch, tmp_path):
    import src.recent_projects as recent

    here, gone = tmp_path / "here", tmp_path / "gone"
    here.mkdir()
    _project(here)
    stored = tmp_path / "recent.json"
    stored.write_text(json.dumps([{"path": str(gone), "name": "g"}, {"path": str(here), "name": "h"}]), encoding="utf-8")
    monkeypatch.setattr(recent, "recent_projects_file", lambda: stored)
    assert pm.mark_recent_projects() == [(str(here), "marked", "")]
    assert [p["path"] for p in json.loads(stored.read_text(encoding="utf-8"))] == [str(here)]


def test_start_up_keeps_projects_on_a_drive_that_is_not_there(monkeypatch, tmp_path):
    import src.recent_projects as recent

    monkeypatch.setattr(recent, "_MOUNT_CONTAINERS", (str(tmp_path),))
    usb = tmp_path / "usb"  # not mounted: its mount point is missing from the mount container
    empty_mount = tmp_path / "mnt"  # a mount point without its drive: an empty folder
    empty_mount.mkdir()
    entries = [{"path": str(usb / "study")}, {"path": str(empty_mount / "study")}]
    stored = tmp_path / "recent.json"
    stored.write_text(json.dumps(entries), encoding="utf-8")
    monkeypatch.setattr(recent, "recent_projects_file", lambda: stored)
    assert recent.forget_missing_recent() == []
    assert json.loads(stored.read_text(encoding="utf-8")) == entries


def test_start_up_forgets_a_project_whose_parent_folders_are_gone_too(monkeypatch, tmp_path):
    import src.recent_projects as recent

    stored = tmp_path / "recent.json"  # tmp_path holds this file; the pytest dirs below it are gone
    stored.write_text(json.dumps([{"path": str(tmp_path / "test_x0" / "study")}]), encoding="utf-8")
    monkeypatch.setattr(recent, "recent_projects_file", lambda: stored)
    assert recent.forget_missing_recent() == [str(tmp_path / "test_x0" / "study")]
