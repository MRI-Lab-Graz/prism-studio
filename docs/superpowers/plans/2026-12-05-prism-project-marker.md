# PRISM Project Marker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `project.json` states `"PRISM": {"Version": "..."}` for new and old PRISM projects, so Worldline can recognise them for certain.

**Architecture:** One backend module, `src/prism_marker.py`, owns the marker. Project creation, `prism_tools.py project mark`, Studio start-up and Studio's `set_current_project` call it. Studio holds no logic.

**Tech Stack:** Python stdlib, Flask (adapter only), pytest, jsonschema.

**Spec:** `docs/superpowers/specs/2026-12-05-prism-project-marker-design.md`

## Global Constraints

- Marker: `"PRISM": { "Version": "<src.__version__ of the PRISM that added it>" }`. Written once, never updated or rewritten.
- Old project eligible only if `project.json` is a readable JSON object with `TaskDefinitions` AND `dataset_description.json` has a non-empty `BIDSVersion`. Anything else is left untouched.
- Only the `PRISM` key is added. No commit. Closed rawdata projects are marked too.
- A skipped project never stops start-up or opening: one log line. `project mark --project` exits non-zero.
- Start-up does not wait for the marking.
- Run `find src app/src -name '<file>.py'` before editing a module (CLAUDE.md dual-tree rule).
- TDD: each test must be seen failing first. Subagents, if used: `claude-sonnet-5-5`.
- Work on branch `feat/prism-project-marker` in a worktree. Before merging: `ponytail:ponytail-audit`, `/code-review`.

## Review Focus

1. Read-only `project.json` (as Worldline may leave a closed project): skipped, bytes unchanged, even though an atomic replace could overwrite it. (Task 1)
2. CRLF line endings and a trailing newline: preserved, so the diff is only the new block. (Task 1)
3. `project.json` that is invalid, not UTF-8, a JSON list, or a symlink: skipped, no exception. (Task 1)
4. A recent project on an unmounted drive: others are still marked. (Task 2)
5. The write fails half-way: the original file is intact and no temp file remains. (Task 1)

---

### Task 1: The marker (`src/prism_marker.py`), schema and creation

**Files:**
- Create: `src/prism_marker.py`, `tests/test_prism_marker.py`
- Modify: `app/src/project_manager.py` (`_create_project_metadata`, ~line 6574; `init_on_existing_bids`, after the `project.json` / `dataset_description.json` block, ~line 650)
- Modify: `app/schemas/stable/project.schema.json`, `docs/specs/project.md`

**Interfaces — produces:**
- `new_marker() -> dict[str, str]` returns `{"Version": __version__}`.
- `mark_project(path: str | Path) -> tuple[str, str]` returns `(status, reason)`; `status` is `"marked"`, `"present"` (a `PRISM` key exists, whatever it holds), `"not_prism"` (not eligible) or `"failed"` (missing path, unreadable, read-only, symlink, write error). Accepts the folder or `project.json`. Never raises. Logs one warning for `"failed"` only.

- [ ] **Step 1: Write the failing tests**

```python
import json, os, sys
from pathlib import Path
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "app")]

import src.prism_marker as pm
from src import __version__


def _project(root, project=None, description=None):
    (root / "project.json").write_text(json.dumps({"TaskDefinitions": {}} if project is None else project), encoding="utf-8")
    (root / "dataset_description.json").write_text(
        json.dumps({"BIDSVersion": "1.10.1"} if description is None else description), encoding="utf-8")
    return root


def test_an_old_project_gets_the_marker_and_nothing_else_changes(tmp_path):
    _project(tmp_path, {"name": "Ä", "TaskDefinitions": {}})
    assert pm.mark_project(tmp_path)[0] == "marked"
    assert json.loads((tmp_path / "project.json").read_text(encoding="utf-8")) == {
        "name": "Ä", "TaskDefinitions": {}, "PRISM": {"Version": __version__}}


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
    assert data.endswith(b"}\r\n") and data.count(b"\n") == data.count(b"\r\n")


def test_a_failed_write_keeps_the_original(tmp_path, monkeypatch):
    _project(tmp_path)
    before = (tmp_path / "project.json").read_bytes()
    def boom(*a):
        raise OSError("disk full")
    monkeypatch.setattr(pm.os, "replace", boom)
    assert pm.mark_project(tmp_path)[0] == "failed"
    assert (tmp_path / "project.json").read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dataset_description.json", "project.json"]


def test_new_and_adopted_projects_carry_a_schema_valid_marker(tmp_path):
    import jsonschema
    from src.project_manager import ProjectManager
    schema = json.loads((REPO / "app/schemas/stable/project.schema.json").read_text(encoding="utf-8"))
    assert ProjectManager().create_project(str(tmp_path / "new"), {"name": "new", "sessions": 1, "modalities": ["survey"]})["success"]
    adopted = tmp_path / "bids"
    adopted.mkdir()
    (adopted / "dataset_description.json").write_text('{"Name": "b", "BIDSVersion": "1.10.1"}', encoding="utf-8")
    assert ProjectManager().init_on_existing_bids(str(adopted), {})["success"]
    for root in (tmp_path / "new", adopted):
        marker = json.loads((root / "project.json").read_text(encoding="utf-8"))["PRISM"]
        assert marker == {"Version": __version__}
        jsonschema.validate(marker, schema["properties"]["PRISM"])
```

Add one case to `init_on_existing_bids`: an adopted folder that already has a `project.json` with `TaskDefinitions` and no marker gets it (same test style, assert `PRISM` present).

- [ ] **Step 2:** Run `python -m pytest tests/test_prism_marker.py -q`. Expected: FAIL, `No module named 'src.prism_marker'`.

- [ ] **Step 3: Implement**
  - `src/prism_marker.py`: resolve with `src.project_root.resolve_project_root_path`; read bytes, decode `utf-8-sig`; refuse a symlink or a file without `os.access(pj, os.W_OK)`; dump with `indent=2, ensure_ascii=False`, keeping CRLF and the final newline as found; write to a `tempfile.mkstemp` file in the same folder, copy the mode (`shutil.copymode`), `os.replace`, remove the temp file on failure.
  - `_create_project_metadata`: add `"PRISM": new_marker()`.
  - `init_on_existing_bids`: call `mark_project(project_path)` after `dataset_description.json` is written (covers a pre-existing `project.json`).
  - Schema property `PRISM`: object, `required: ["Version"]`, `additionalProperties: false`, `Version` string with pattern `^\d+\.\d+\.\d+`; description: "Says this folder is a PRISM project; Version is the PRISM that added the marker. Written by PRISM, never edited. Worldline reads it."
  - `docs/specs/project.md`: add a `PRISM` row to "What it controls"; run `python scripts/generate_schema_reference.py`.

- [ ] **Step 4:** Run `python -m pytest tests/test_prism_marker.py -q` and `python -m pytest tests -q -k "project and (schema or create or init or specification)"`. Expected: PASS. A test that compares a created `project.json` exactly is updated to include `PRISM`.

- [ ] **Step 5: Commit** `feat: mark PRISM projects in project.json` (include the spec and this plan).

---

### Task 2: `project mark` on the command line

**Files:**
- Modify: `src/prism_marker.py`, `src/recent_projects.py`, `app/src/web/blueprints/projects_helpers.py`
- Modify: `app/src/cli/parser.py` (project subparsers, ~line 777), `app/src/cli/dispatch.py`, `app/src/cli/commands/project.py`, and wherever the `project_fix` handler is registered (`grep -rn project_fixable app`)
- Modify: `tests/test_rawdata_guard_cli.py` (`NOT_WRITERS`), `tests/test_rawdata_schema_and_save.py`, `docs/CLI_REFERENCE.md`
- Test: `tests/test_prism_marker.py`

**Interfaces — produces:**
- `src.recent_projects.recent_projects_file() -> Path` (the body now in `projects_helpers._recent_projects_file`; that name stays there as an import alias, tests patch it).
- `src.recent_projects.recent_project_paths() -> list[str]`: stored paths, `[]` if the file is missing or invalid.
- `src.prism_marker.mark_projects(paths: list[str]) -> list[tuple[str, str, str]]` (`path, status, reason`). A path that does not exist is left out silently (unmounted drive).
- CLI: `project mark (--project PATH | --recent)`, mutually exclusive, one required. Prints `<status>: <path>[ (<reason>)]` per project. `--project` exits 1 on `not_prism` or `failed`; `--recent` exits 0.

- [ ] **Step 1: Write the failing tests**

```python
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
    assert "PRISM" in json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))


def test_project_mark_exits_1_for_a_folder_that_is_not_prism(tmp_path):
    with pytest.raises(SystemExit) as stop:
        _cli("project", "mark", "--project", tmp_path)
    assert stop.value.code == 1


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
```

In `tests/test_rawdata_schema_and_save.py`: add `"PRISM": {"Version": "1.0.0"}` to `PROJECT`, and assert `saved["PRISM"] == document["PRISM"]` next to the two `RawData` assertions (parametrized commands and study-metadata save), so other writers are proven to keep it.

- [ ] **Step 2:** Run `python -m pytest tests/test_prism_marker.py -q`. Expected: the three new tests FAIL (`invalid choice: 'mark'`).

- [ ] **Step 3: Implement.** Dispatch: add `"mark"` to the `project` actions; the project-ready gate must skip `("project", "mark")` (extend the `read_only`/`diagnostic` condition under its own name, `marking`). `NOT_WRITERS`: `("project", "mark"): "the PRISM marker in project.json, not rawdata"`. Handler `cmd_project_mark(args)`. `docs/CLI_REFERENCE.md`: short section "Mark a PRISM project".

- [ ] **Step 4:** Run `python -m pytest tests/test_prism_marker.py tests/test_rawdata_guard_cli.py tests/test_rawdata_guard_studio.py tests/test_rawdata_schema_and_save.py tests/test_recent_projects_*.py tests/test_recent_project_flag.py -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat: project mark command`.

---

### Task 3: Studio triggers it, and the Worldline handoff

**Files:**
- Modify: `src/prism_marker.py`, `app/src/web/blueprints/projects.py` (`set_current_project`, ~line 184), `app/prism-studio.py` (main block, after the `--recent-project`/`--browser-app` listing exit, before the server starts)
- Modify: `tests/test_cli_studio_parity.py`, `tests/test_prism_marker.py`, `CHANGELOG.md` (`[Unreleased]`, `### Added`)
- Create: `docs/handouts/2026-12-05-prism-marker-for-worldline.md`

**Interfaces — produces:** `src.prism_marker.start_marking_recent_projects() -> threading.Thread`: a started daemon thread running `mark_projects(recent_project_paths())`; swallows and logs any exception.

- [ ] **Step 1: Write the failing tests**

```python
def test_start_up_marks_the_recent_projects_in_the_background(monkeypatch, tmp_path):
    _project(tmp_path)
    monkeypatch.setattr(pm, "recent_project_paths", lambda: [str(tmp_path)])
    thread = pm.start_marking_recent_projects()
    thread.join(10)
    assert thread.daemon and "PRISM" in json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))


def test_studio_starts_the_marking():
    assert "start_marking_recent_projects()" in (REPO / "app/prism-studio.py").read_text(encoding="utf-8")
```

Parity test in `tests/test_cli_studio_parity.py`: two identical copies of an old project (`project.json` with `TaskDefinitions`, `dataset_description.json` with `BIDSVersion`). One gets `cmd_project_mark(SimpleNamespace(project=str(cli), recent=False))`; the other `set_current_project(str(studio), "x")` inside a Flask `test_request_context` (build the app as the template-save test there does). Assert the two `project.json` files are byte-identical.

- [ ] **Step 2:** Run both test files. Expected: the three new tests FAIL.

- [ ] **Step 3: Implement.** `set_current_project`: one call, `mark_project(path)`, no condition and no handling. `prism-studio.py`: one call, `start_marking_recent_projects()`. Changelog line: what the marker is, that Studio adds it to recent and opened projects (the file then shows as changed in DataLad), and `project mark`. Handoff: the marker, the four-row detection table from the spec copied verbatim, `project mark`, and that unreadable files mean ordinary folder.

- [ ] **Step 4:** Run `python -m pytest tests -q -x --ignore=tests/e2e > <scratchpad>/pytest.log 2>&1; tail -20 <scratchpad>/pytest.log` and `python tests/verify_repo.py --check dual-tree-drift --no-fix`. Expected: no failures beyond those already on `main`.

- [ ] **Step 5: Manual check.** Create a project with `ProjectManager` in the scratchpad, delete its `PRISM` key, open it in a running Studio (`superpowers` `run` skill or browser), confirm the key returns.

- [ ] **Step 6: Commit** `feat: Studio marks recent and opened PRISM projects`.
