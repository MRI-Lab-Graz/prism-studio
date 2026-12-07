from __future__ import annotations

from types import SimpleNamespace

from src.repo_rewrite_datalad_runner import (
    apply_entity_rewrite,
    apply_run_renumbering,
    apply_session_rewrite,
    apply_subject_rewrite,
    undo_last_operation,
)
from src.undo_log import UndoLog


def _fake_subprocess_run_factory(seen_commands):
    def _fake_run(command, cwd=None, capture_output=True, text=True, timeout=None, check=False, env=None):
        command_as_text = [str(item) for item in command]
        seen_commands.append(command_as_text)
        if len(command) >= 2 and command[1] in {"save", "get", "unlock"}:
            return SimpleNamespace(returncode=0, stdout=f"{command[1]} ok", stderr="")
        raise AssertionError(f"Unexpected command: {command}")
    return _fake_run


def test_apply_subject_rewrite_uses_datalad_get_and_save_when_project_is_tracked(
    tmp_path,
    monkeypatch,
):
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-1293167" / "ses-01" / "func"
    func_dir.mkdir(parents=True)
    (project_root / ".datalad").mkdir(parents=True)
    (func_dir / "sub-1293167_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_subject_rewrite(
        project_root,
        mode="last3",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=False,
    )

    assert result.get("applied") is True
    assert result.get("datalad", {}).get("used_run") is False
    assert result.get("datalad", {}).get("tracked") is True
    assert any(command[0:2] == ["/usr/bin/datalad", "get"] for command in seen_commands)
    assert any(command[0:2] == ["/usr/bin/datalad", "save"] for command in seen_commands)
    assert not any(command[1] == "run" for command in seen_commands)

    # The mutation ran for real, in-process — no fake JSON payload involved.
    assert not (project_root / "sub-1293167").exists()
    assert (
        project_root / "sub-167" / "ses-01" / "func" / "sub-167_ses-01_task-rest_bold.nii.gz"
    ).exists()


def test_apply_subject_rewrite_unlocks_and_fetches_content_for_text_files(
    tmp_path,
    monkeypatch,
):
    """Files whose *content* gets rewritten (not renamed) must be fetched
    with full data and unlocked before the mutation — otherwise the
    in-place write fails with PermissionError on a locked, read-only
    annexed symlink."""
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-1293167" / "ses-01" / "func"
    func_dir.mkdir(parents=True)
    (project_root / ".datalad").mkdir(parents=True)
    (func_dir / "sub-1293167_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")
    scans_path = project_root / "sub-1293167" / "ses-01" / "sub-1293167_ses-01_scans.tsv"
    scans_path.write_text("filename\nfunc/sub-1293167_ses-01_task-rest_bold.nii.gz\n")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_subject_rewrite(
        project_root,
        mode="last3",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=False,
    )

    assert result.get("applied") is True
    scans_rel = scans_path.relative_to(project_root).as_posix()

    unlock_commands = [command for command in seen_commands if command[1] == "unlock"]
    assert unlock_commands, "Expected a `datalad unlock` call for the rewritten text file."
    assert any(scans_rel in command for command in unlock_commands)

    get_commands = [command for command in seen_commands if command[1] == "get"]
    full_content_get_commands = [command for command in get_commands if "-n" not in command]
    assert any(scans_rel in command for command in full_content_get_commands), (
        "Expected a full-content `datalad get` (no -n) for the rewritten text file."
    )

    rewritten_scans = (
        project_root / "sub-167" / "ses-01" / "sub-167_ses-01_scans.tsv"
    ).read_text()
    assert "sub-167" in rewritten_scans
    assert "sub-1293167" not in rewritten_scans


def test_apply_entity_rewrite_uses_datalad_get_and_save_when_project_is_tracked(
    tmp_path,
    monkeypatch,
):
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-006" / "ses-1" / "func"
    func_dir.mkdir(parents=True)
    (project_root / ".datalad").mkdir(parents=True)
    (func_dir / "sub-006_ses-1_task-A_run-01_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_entity_rewrite(
        project_root,
        modality="func",
        entity="_task",
        operation="rename",
        current_value=None,
        replacement="rest",
    )

    assert result.get("applied") is True
    assert result.get("datalad", {}).get("used_run") is False
    assert result.get("datalad", {}).get("tracked") is True
    assert any(command[0:2] == ["/usr/bin/datalad", "get"] for command in seen_commands)
    assert any(command[0:2] == ["/usr/bin/datalad", "save"] for command in seen_commands)
    assert not any(command[1] == "run" for command in seen_commands)

    assert (
        func_dir / "sub-006_ses-1_task-rest_run-01_bold.nii.gz"
    ).exists()


def test_apply_subject_rewrite_runs_once_per_subject_group(tmp_path, monkeypatch):
    project_root = tmp_path / "project"
    (project_root / ".datalad").mkdir(parents=True)
    func_a = project_root / "sub-1293001" / "ses-01" / "func"
    func_b = project_root / "sub-1293002" / "ses-01" / "func"
    func_a.mkdir(parents=True)
    func_b.mkdir(parents=True)
    (func_a / "sub-1293001_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")
    (func_b / "sub-1293002_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_subject_rewrite(
        project_root,
        mode="last3",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=False,
    )

    assert result.get("applied") is True
    assert result.get("datalad", {}).get("save_per_subject") is True
    assert result.get("datalad", {}).get("save_count") == 2
    save_commands = [command for command in seen_commands if command[1] == "save"]
    # One dataset-wide autosave for the whole batch (not repeated per
    # subject) + one scoped save per subject group.
    assert len(save_commands) == 3
    autosave_commands = [command for command in save_commands if "--" not in command]
    assert len(autosave_commands) == 1
    scoped_save_commands = [command for command in save_commands if "--" in command]
    assert len(scoped_save_commands) == 2
    for command in scoped_save_commands:
        scoped_paths = command[command.index("--") + 1 :]
        # Each subject's save must only touch that subject's own paths, not
        # the whole dataset (which would re-walk every other subject).
        assert all("1293001" in path or "sub-001" in path for path in scoped_paths) or all(
            "1293002" in path or "sub-002" in path for path in scoped_paths
        )

    assert (project_root / "sub-001" / "ses-01" / "func").exists()
    assert (project_root / "sub-002" / "ses-01" / "func").exists()


def test_apply_entity_rewrite_runs_once_per_subject_group(tmp_path, monkeypatch):
    project_root = tmp_path / "project"
    (project_root / ".datalad").mkdir(parents=True)
    func_a = project_root / "sub-006" / "ses-1" / "func"
    func_b = project_root / "sub-007" / "ses-1" / "func"
    func_a.mkdir(parents=True)
    func_b.mkdir(parents=True)
    (func_a / "sub-006_ses-1_task-A_run-01_bold.nii.gz").write_bytes(b"nii")
    (func_b / "sub-007_ses-1_task-A_run-01_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_entity_rewrite(
        project_root,
        modality="func",
        entity="_task",
        operation="rename",
        current_value=None,
        replacement="rest",
    )

    assert result.get("applied") is True
    assert result.get("datalad", {}).get("save_per_subject") is True
    assert result.get("datalad", {}).get("save_count") == 2
    save_commands = [command for command in seen_commands if command[1] == "save"]
    # One dataset-wide autosave for the whole batch (not repeated per
    # subject) + one scoped save per subject group.
    assert len(save_commands) == 3
    autosave_commands = [command for command in save_commands if "--" not in command]
    assert len(autosave_commands) == 1
    scoped_save_commands = [command for command in save_commands if "--" in command]
    assert len(scoped_save_commands) == 2
    for command in scoped_save_commands:
        scoped_paths = command[command.index("--") + 1 :]
        assert all("006" in path for path in scoped_paths) or all(
            "007" in path for path in scoped_paths
        )

    assert (func_a / "sub-006_ses-1_task-rest_run-01_bold.nii.gz").exists()
    assert (func_b / "sub-007_ses-1_task-rest_run-01_bold.nii.gz").exists()


def test_apply_subject_rewrite_handles_batch_including_the_example_subject_itself(
    tmp_path, monkeypatch
):
    """Regression guard: each subject group's mutation uses a pre-resolved
    mapping (explicit_mapping) computed once up front, not a rule re-derived
    per subject from a literal example_subject. The old per-subprocess
    design re-scanned the (mutating) filesystem for every subject, so once
    the example subject itself had already been renamed earlier in the same
    batch, every later subject failed because the literal example no longer
    existed on disk. With one up-front mapping, this can't recur — confirm
    a batch that includes the example subject's own rename still renames
    every subject correctly."""
    project_root = tmp_path / "project"
    (project_root / ".datalad").mkdir(parents=True)
    example_func_dir = project_root / "sub-134003" / "ses-01" / "func"
    example_func_dir.mkdir(parents=True)
    (example_func_dir / "sub-134003_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")
    other_func_dir = project_root / "sub-134004" / "ses-01" / "func"
    other_func_dir.mkdir(parents=True)
    (other_func_dir / "sub-134004_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory([]),
    )

    result = apply_subject_rewrite(
        project_root,
        mode="example_keep",
        example_subject="sub-134003",
        keep_fragment="003",
        allow_many_to_one=False,
    )

    assert result.get("applied") is True
    assert not (project_root / "sub-134003").exists()
    assert not (project_root / "sub-134004").exists()
    assert (project_root / "sub-003" / "ses-01" / "func").exists()
    assert (project_root / "sub-004" / "ses-01" / "func").exists()


def test_apply_subject_rewrite_continues_past_one_failing_group(tmp_path, monkeypatch):
    """Regression guard: a real-world DataLad dataset can have one subject
    whose `datalad get` presence-check fails for reasons unrelated to the
    rename itself (e.g. an inconsistently-nested subdataset, as seen on
    real OpenNeuro datasets where only some subjects are git submodules).
    Previously this raised on the very first failure and abandoned every
    remaining subject group untouched, even ones with no relation to the
    failure. The batch must instead keep going, leaving every renameable
    subject renamed, then report exactly which subject(s) failed."""
    project_root = tmp_path / "project"
    (project_root / ".datalad").mkdir(parents=True)
    func_a = project_root / "sub-1293001" / "ses-01" / "func"
    func_b = project_root / "sub-1293002" / "ses-01" / "func"
    func_c = project_root / "sub-1293003" / "ses-01" / "func"
    for func_dir, sub in ((func_a, "sub-1293001"), (func_b, "sub-1293002"), (func_c, "sub-1293003")):
        func_dir.mkdir(parents=True)
        (func_dir / f"{sub}_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    def _fake_run(command, cwd=None, capture_output=True, text=True, timeout=None, check=False, env=None):
        command_as_text = [str(item) for item in command]
        targets_failing_subject = any("sub-1293002" in item for item in command_as_text)
        if len(command) >= 2 and command[1] == "get" and targets_failing_subject:
            return SimpleNamespace(
                returncode=1,
                stdout="",
                stderr="[INFO] Ensuring presence of Dataset(sub-1293002)",
            )
        if len(command) >= 2 and command[1] in {"save", "get", "unlock"}:
            return SimpleNamespace(returncode=0, stdout=f"{command[1]} ok", stderr="")
        raise AssertionError(f"Unexpected command: {command}")

    monkeypatch.setattr("src.datalad_execution.subprocess.run", _fake_run)

    try:
        apply_subject_rewrite(
            project_root,
            mode="last3",
            example_subject=None,
            keep_fragment=None,
            allow_many_to_one=False,
        )
        raised = False
    except Exception as exc:
        raised = True
        assert "sub-1293002" in str(exc)

    assert raised, "expected an aggregated error reporting the failed group"

    # The two unrelated subjects must still have been renamed and saved —
    # the failure on sub-1293002 must not have aborted the whole batch.
    assert not (project_root / "sub-1293001").exists()
    assert (project_root / "sub-001" / "ses-01" / "func").exists()
    assert not (project_root / "sub-1293003").exists()
    assert (project_root / "sub-003" / "ses-01" / "func").exists()
    # sub-1293002 itself must be left exactly as it was (no partial rename).
    assert (project_root / "sub-1293002" / "ses-01" / "func").exists()
    assert not (project_root / "sub-002").exists()


def test_apply_subject_rewrite_stops_batch_when_save_fails_after_rename(tmp_path, monkeypatch):
    """Regression guard: if `datalad save` fails *after* a group's files were
    already renamed on disk (e.g. a git-annex lock), the batch must not
    report that group as "left unchanged" (it wasn't) nor keep renaming
    further subjects on top of an already-dirty, unsaved worktree."""
    project_root = tmp_path / "project"
    (project_root / ".datalad").mkdir(parents=True)
    func_a = project_root / "sub-1293001" / "ses-01" / "func"
    func_b = project_root / "sub-1293002" / "ses-01" / "func"
    for func_dir, sub in ((func_a, "sub-1293001"), (func_b, "sub-1293002")):
        func_dir.mkdir(parents=True)
        (func_dir / f"{sub}_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    def _fake_run(command, cwd=None, capture_output=True, text=True, timeout=None, check=False, env=None):
        command_as_text = [str(item) for item in command]
        targets_first_group = any("sub-1293001" in item for item in command_as_text)
        if len(command) >= 2 and command[1] == "save" and targets_first_group:
            return SimpleNamespace(returncode=1, stdout="", stderr="git-annex lock held")
        if len(command) >= 2 and command[1] in {"save", "get", "unlock"}:
            return SimpleNamespace(returncode=0, stdout=f"{command[1]} ok", stderr="")
        raise AssertionError(f"Unexpected command: {command}")

    monkeypatch.setattr("src.datalad_execution.subprocess.run", _fake_run)

    try:
        apply_subject_rewrite(
            project_root,
            mode="last3",
            example_subject=None,
            keep_fragment=None,
            allow_many_to_one=False,
        )
        raised = False
        exc = None
    except Exception as caught:
        raised = True
        exc = caught

    assert raised, "expected an error reporting the unsaved group"
    message = str(exc)
    assert "NOT committed" in message and "worktree is dirty" in message
    assert "left unchanged" not in message.lower()

    # The rename actually happened on disk for the first group even though
    # its save failed -- this must not be reported as "unchanged".
    assert not (project_root / "sub-1293001").exists()
    assert (project_root / "sub-001" / "ses-01" / "func").exists()

    # The batch must have stopped before touching the second group.
    assert (project_root / "sub-1293002" / "ses-01" / "func").exists()


def test_apply_subject_rewrite_records_undo_entry_after_success(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-1293167" / "ses-01").mkdir(parents=True)

    apply_subject_rewrite(
        project_root,
        mode="last3",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=False,
    )

    entry = UndoLog(project_root).peek_last()
    assert entry is not None
    assert entry["kind"] == "subject_rewrite"
    assert entry["payload"]["reverse_mapping"] == {"sub-167": "sub-1293167"}


def test_apply_subject_rewrite_many_to_one_merge_does_not_record_undo_entry(tmp_path):
    """A many-to-one merge loses which original files came from which old
    subject once merged; reversing a plain old->new mapping would keep only
    one of them. Recording a lossy undo would be worse than no undo."""
    project_root = tmp_path / "project"
    (project_root / "sub-1293167").mkdir(parents=True)
    (project_root / "sub-999167").mkdir(parents=True)

    apply_subject_rewrite(
        project_root,
        mode="last3",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=True,
    )

    assert (project_root / "sub-167").exists()
    assert UndoLog(project_root).peek_last() is None


def test_apply_subject_rewrite_with_explicit_mapping_does_not_record_undo_entry(tmp_path):
    """A call driven by explicit_mapping is itself a replay/undo, not a
    fresh user edit -- logging it would let "undo" chain into "undo the
    undo" and clutter history with entries the user never asked for."""
    project_root = tmp_path / "project"
    (project_root / "sub-167").mkdir(parents=True)

    apply_subject_rewrite(
        project_root,
        mode="example_keep",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=False,
        explicit_mapping={"sub-167": "sub-1293167"},
    )

    assert (project_root / "sub-1293167").exists()
    assert UndoLog(project_root).peek_last() is None


def test_undo_last_operation_reverses_subject_rewrite(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-1293167" / "ses-01").mkdir(parents=True)

    apply_subject_rewrite(
        project_root,
        mode="last3",
        example_subject=None,
        keep_fragment=None,
        allow_many_to_one=False,
    )
    assert (project_root / "sub-167").exists()

    result = undo_last_operation(project_root)

    assert result.get("applied") is True
    assert not (project_root / "sub-167").exists()
    assert (project_root / "sub-1293167" / "ses-01").exists()
    assert UndoLog(project_root).peek_last() is None


def test_undo_last_operation_raises_when_nothing_to_undo(tmp_path):
    project_root = tmp_path / "project"
    project_root.mkdir(parents=True)

    try:
        undo_last_operation(project_root)
        raised = False
    except ValueError:
        raised = True

    assert raised


def test_apply_session_rewrite_records_undo_entry_after_success(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-001" / "ses-baseline1").mkdir(parents=True)

    apply_session_rewrite(
        project_root,
        example_session="ses-baseline1",
        keep_fragment="baseline",
    )

    entry = UndoLog(project_root).peek_last()
    assert entry is not None
    assert entry["kind"] == "session_rewrite"
    assert entry["payload"]["reverse_mapping"] == {"ses-baseline": "ses-baseline1"}


def test_apply_session_rewrite_with_explicit_mapping_does_not_record_undo_entry(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-001" / "ses-baseline").mkdir(parents=True)

    apply_session_rewrite(
        project_root,
        explicit_mapping={"ses-baseline": "ses-baseline1"},
    )

    assert (project_root / "sub-001" / "ses-baseline1").exists()
    assert UndoLog(project_root).peek_last() is None


def test_undo_last_operation_reverses_session_rewrite(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-001" / "ses-baseline1").mkdir(parents=True)

    apply_session_rewrite(
        project_root,
        example_session="ses-baseline1",
        keep_fragment="baseline",
    )
    assert (project_root / "sub-001" / "ses-baseline").exists()

    result = undo_last_operation(project_root)

    assert result.get("applied") is True
    assert not (project_root / "sub-001" / "ses-baseline").exists()
    assert (project_root / "sub-001" / "ses-baseline1").exists()
    assert UndoLog(project_root).peek_last() is None


def test_apply_session_rewrite_uses_datalad_get_and_save_when_project_is_tracked(
    tmp_path, monkeypatch
):
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-001" / "ses-baseline1" / "func"
    func_dir.mkdir(parents=True)
    (project_root / ".datalad").mkdir(parents=True)
    (func_dir / "sub-001_ses-baseline1_task-rest_bold.nii.gz").write_bytes(b"nii")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )
    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_session_rewrite(
        project_root,
        example_session="ses-baseline1",
        keep_fragment="baseline",
    )

    assert result.get("applied") is True
    assert result.get("datalad", {}).get("tracked") is True
    assert any(command[0:2] == ["/usr/bin/datalad", "get"] for command in seen_commands)
    assert any(command[0:2] == ["/usr/bin/datalad", "save"] for command in seen_commands)
    assert (
        project_root / "sub-001" / "ses-baseline" / "func" / "sub-001_ses-baseline_task-rest_bold.nii.gz"
    ).exists()


def test_apply_run_renumbering_closes_gap_and_records_undo_entry(tmp_path):
    project_root = tmp_path / "project"
    func = project_root / "sub-001" / "ses-01" / "func"
    func.mkdir(parents=True)
    (func / "sub-001_ses-01_task-rest_run-01_bold.nii.gz").write_bytes(b"data")
    (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").write_bytes(b"data")

    result = apply_run_renumbering(project_root)

    assert result["applied"] is True
    assert result["rename_count"] == 1
    assert not (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").exists()
    assert (func / "sub-001_ses-01_task-rest_run-02_bold.nii.gz").exists()

    entry = UndoLog(project_root).peek_last()
    assert entry is not None
    assert entry["kind"] == "run_renumber"
    assert entry["payload"]["reverse_renames"] == [
        {
            "from": "sub-001/ses-01/func/sub-001_ses-01_task-rest_run-02_bold.nii.gz",
            "to": "sub-001/ses-01/func/sub-001_ses-01_task-rest_run-03_bold.nii.gz",
        }
    ]


def test_apply_run_renumbering_uses_datalad_get_and_save_when_project_is_tracked(
    tmp_path,
    monkeypatch,
):
    project_root = tmp_path / "project"
    func = project_root / "sub-001" / "ses-01" / "func"
    func.mkdir(parents=True)
    (project_root / ".datalad").mkdir(parents=True)
    (func / "sub-001_ses-01_task-rest_run-01_bold.nii.gz").write_bytes(b"data")
    (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").write_bytes(b"data")

    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )

    seen_commands: list[list[str]] = []
    monkeypatch.setattr(
        "src.datalad_execution.subprocess.run",
        _fake_subprocess_run_factory(seen_commands),
    )

    result = apply_run_renumbering(project_root)

    assert result["applied"] is True
    assert result["rename_count"] == 1
    assert result.get("datalad", {}).get("tracked") is True
    assert any(command[0:2] == ["/usr/bin/datalad", "get"] for command in seen_commands)
    assert any(command[0:2] == ["/usr/bin/datalad", "save"] for command in seen_commands)

    assert not (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").exists()
    assert (func / "sub-001_ses-01_task-rest_run-02_bold.nii.gz").exists()

    entry = UndoLog(project_root).peek_last()
    assert entry is not None
    assert entry["kind"] == "run_renumber"


def test_apply_run_renumbering_is_a_noop_when_no_gaps(tmp_path):
    project_root = tmp_path / "project"
    func = project_root / "sub-001" / "ses-01" / "func"
    func.mkdir(parents=True)
    (func / "sub-001_ses-01_task-rest_run-01_bold.nii.gz").write_bytes(b"data")

    result = apply_run_renumbering(project_root)

    assert result["applied"] is True
    assert result["rename_count"] == 0
    assert UndoLog(project_root).peek_last() is None


def test_undo_last_operation_reverses_run_renumbering(tmp_path):
    project_root = tmp_path / "project"
    func = project_root / "sub-001" / "ses-01" / "func"
    func.mkdir(parents=True)
    (func / "sub-001_ses-01_task-rest_run-01_bold.nii.gz").write_bytes(b"data")
    (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").write_bytes(b"data")

    apply_run_renumbering(project_root)
    assert (func / "sub-001_ses-01_task-rest_run-02_bold.nii.gz").exists()

    result = undo_last_operation(project_root)

    assert result.get("applied") is True
    assert not (func / "sub-001_ses-01_task-rest_run-02_bold.nii.gz").exists()
    assert (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").exists()
    assert UndoLog(project_root).peek_last() is None


def test_undo_last_operation_reverses_a_chained_run_renumbering_without_data_loss(tmp_path):
    """Regression guard: closing [01,03,04] -> [01,02,03] is a rename chain
    (04->03 while 03 is also moving to 02). The forward direction is safe
    processed in ascending run-value order, but naively reversing the same
    (from,to) pairs and replaying them through the same ascending-sort apply
    path processes them in the WRONG order for the reverse direction --
    02->03 landing on the still-occupied original run-03 before it moves to
    run-04, silently overwriting (losing) its content. Undo must restore
    the exact original files with their original content, not just the
    right filenames."""
    project_root = tmp_path / "project"
    func = project_root / "sub-001" / "ses-01" / "func"
    func.mkdir(parents=True)
    (func / "sub-001_ses-01_task-rest_run-01_bold.nii.gz").write_bytes(b"run-01-content")
    (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").write_bytes(b"run-03-content")
    (func / "sub-001_ses-01_task-rest_run-04_bold.nii.gz").write_bytes(b"run-04-content")

    apply_run_renumbering(project_root)
    assert (func / "sub-001_ses-01_task-rest_run-02_bold.nii.gz").read_bytes() == b"run-03-content"
    assert (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").read_bytes() == b"run-04-content"

    result = undo_last_operation(project_root)
    assert result.get("applied") is True

    assert (func / "sub-001_ses-01_task-rest_run-01_bold.nii.gz").read_bytes() == b"run-01-content"
    assert (func / "sub-001_ses-01_task-rest_run-03_bold.nii.gz").read_bytes() == b"run-03-content"
    assert (func / "sub-001_ses-01_task-rest_run-04_bold.nii.gz").read_bytes() == b"run-04-content"
    assert sorted(p.name for p in func.iterdir()) == [
        "sub-001_ses-01_task-rest_run-01_bold.nii.gz",
        "sub-001_ses-01_task-rest_run-03_bold.nii.gz",
        "sub-001_ses-01_task-rest_run-04_bold.nii.gz",
    ]


def test_apply_entity_rewrite_records_undo_entry_after_success(tmp_path):
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-001" / "ses-01" / "func"
    func_dir.mkdir(parents=True)
    (func_dir / "sub-001_ses-01_task-A_bold.nii.gz").write_bytes(b"nii")

    apply_entity_rewrite(
        project_root,
        modality="func",
        entity="_task",
        operation="rename",
        current_value="A",
        replacement="rest",
    )

    entry = UndoLog(project_root).peek_last()
    assert entry is not None
    assert entry["kind"] == "entity_rewrite"
    assert entry["payload"]["reverse_renames"] == [
        {
            "from": "sub-001/ses-01/func/sub-001_ses-01_task-rest_bold.nii.gz",
            "to": "sub-001/ses-01/func/sub-001_ses-01_task-A_bold.nii.gz",
        }
    ]


def test_undo_last_operation_reverses_entity_rewrite(tmp_path):
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-001" / "ses-01" / "func"
    func_dir.mkdir(parents=True)
    (func_dir / "sub-001_ses-01_task-A_bold.nii.gz").write_bytes(b"nii")

    apply_entity_rewrite(
        project_root,
        modality="func",
        entity="_task",
        operation="rename",
        current_value="A",
        replacement="rest",
    )
    assert (func_dir / "sub-001_ses-01_task-rest_bold.nii.gz").exists()

    result = undo_last_operation(project_root)

    assert result.get("applied") is True
    assert (func_dir / "sub-001_ses-01_task-A_bold.nii.gz").exists()
    assert not (func_dir / "sub-001_ses-01_task-rest_bold.nii.gz").exists()
    assert UndoLog(project_root).peek_last() is None
    assert not (project_root / "sub-002").exists()


def _nested_project(tmp_path, monkeypatch, *, fail_superproject_save=False):
    """Two subjects that are their own datasets (sub-X/.git), run with a fake datalad."""
    root = tmp_path / "project"
    (root / ".datalad").mkdir(parents=True)
    for sub in ("sub-1293001", "sub-1293002"):
        func = root / sub / "ses-01" / "func"
        func.mkdir(parents=True)
        (root / sub / ".git").write_text("gitdir: x")
        (func / f"{sub}_ses-01_task-rest_bold.nii.gz").write_bytes(b"nii")
    monkeypatch.setattr(
        "src.datalad_execution.shutil.which",
        lambda command: "/usr/bin/datalad" if command == "datalad" else "",
    )
    calls: list[tuple[list[str], str]] = []

    def _fake_run(command, cwd=None, capture_output=True, text=True, timeout=None, check=False, env=None):
        calls.append(([str(c) for c in command], str(cwd)))
        is_super_save = command[1] == "save" and str(cwd) == str(root) and "--" in command
        if fail_superproject_save and is_super_save:
            return SimpleNamespace(returncode=1, stdout="", stderr="boom")
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr("src.datalad_execution.subprocess.run", _fake_run)
    return root, calls


def _rewrite(root, **kwargs):
    return apply_subject_rewrite(
        root, mode="last3", example_subject=None, keep_fragment=None, allow_many_to_one=False, **kwargs
    )


def test_nested_subjects_commit_inside_themselves_and_the_project_is_saved_once(tmp_path, monkeypatch):
    root, calls = _nested_project(tmp_path, monkeypatch)
    _rewrite(root)
    inside = [c for c, cwd in calls if c[1] == "save" and cwd in {str(root / "sub-001"), str(root / "sub-002")}]
    assert len(inside) == 2
    project_saves = [c for c, cwd in calls if c[1] == "save" and cwd == str(root) and "--" in c]
    assert len(project_saves) == 1
    paths = project_saves[0][project_saves[0].index("--") + 1 :]
    assert {"sub-1293001", "sub-001", "sub-1293002", "sub-002"} <= set(paths)


def test_failed_project_save_after_nested_renames_is_reported(tmp_path, monkeypatch):
    root, _ = _nested_project(tmp_path, monkeypatch, fail_superproject_save=True)
    try:
        _rewrite(root)
        raised = False
    except Exception as exc:
        raised = True
        assert "NOT committed" in str(exc)
    assert raised


def test_an_interrupt_mid_batch_still_records_the_nested_subjects_already_renamed(tmp_path, monkeypatch):
    root, calls = _nested_project(tmp_path, monkeypatch)
    seen = {"n": 0}

    def _cancel():
        seen["n"] += 1
        if seen["n"] == 2:
            raise KeyboardInterrupt
        return False

    try:
        _rewrite(root, is_cancelled=_cancel)
    except KeyboardInterrupt:
        pass
    project_saves = [c for c, cwd in calls if c[1] == "save" and cwd == str(root) and "--" in c]
    assert len(project_saves) == 1
