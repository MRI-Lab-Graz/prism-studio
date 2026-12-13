"""No sub-* folders is one clear error, not a participants.tsv "mismatch"."""

from pathlib import Path

from src.issues import infer_code_from_message
from src.runner import (
    _check_participants_subject_alignment,
    _has_subject_dirs,
    _no_subjects_message,
)


def _project(tmp_path: Path, participants: list[str]) -> Path:
    if participants:
        rows = ["participant_id"] + participants
        (tmp_path / "participants.tsv").write_text("\n".join(rows) + "\n")
    return tmp_path


def test_registered_participants_but_no_folders_is_not_a_mismatch(tmp_path):
    root = _project(tmp_path, ["sub-01", "sub-02"])

    assert not _has_subject_dirs(str(root))
    assert _check_participants_subject_alignment(str(root)) == []
    message = _no_subjects_message(str(root))
    assert message.startswith("No subjects found in dataset")
    assert "lists 2 participant(s)" in message


def test_empty_dataset_keeps_dataset_root_hint(tmp_path):
    message = _no_subjects_message(str(tmp_path))

    assert message.startswith("No subjects found in dataset")
    assert "dataset root" in message


def test_real_mismatch_is_still_reported(tmp_path):
    root = _project(tmp_path, ["sub-01"])
    (root / "sub-02").mkdir()

    issues = _check_participants_subject_alignment(str(root))

    assert [level for level, _, _ in issues] == ["ERROR"]
    assert "mismatch" in issues[0][1]


def test_participants_without_folder_are_prescreening_not_an_issue(tmp_path):
    root = _project(tmp_path, ["sub-01", "sub-02", "sub-03"])
    (root / "sub-01").mkdir()

    assert _check_participants_subject_alignment(str(root)) == []


# --- metadata-only projects are green; participants without subjects are red ---

import json  # noqa: E402

import pytest  # noqa: E402

from src.runner import validate_dataset  # noqa: E402


def _dataset(root: Path, *, description=True, participants=()):
    if description:
        (root / "dataset_description.json").write_text(
            json.dumps({"Name": "Metadata only", "BIDSVersion": "1.10.0", "DatasetType": "raw"})
        )
    for name in participants:
        (root / name).write_text("participant_id\nsub-01\n" if name.endswith(".tsv") else "{}")
    return root


def _no_subject_errors(root: Path) -> list[str]:
    issues, _stats = validate_dataset(str(root), verbose=False, run_bids=False, run_prism=True)
    return [i[1] for i in issues if i[0] == "ERROR" and "No subjects found" in i[1]]


def test_metadata_only_project_has_no_missing_subjects_error(tmp_path):
    assert _no_subject_errors(_dataset(tmp_path)) == []


@pytest.mark.parametrize("name", ["participants.tsv", "participants.json"])
def test_participants_file_without_subject_folders_is_an_error(tmp_path, name):
    errors = _no_subject_errors(_dataset(tmp_path, participants=[name]))
    assert len(errors) == 1


def test_folder_without_dataset_description_still_says_point_at_the_root(tmp_path):
    errors = _no_subject_errors(_dataset(tmp_path, description=False))
    assert len(errors) == 1 and "dataset root" in errors[0]


def test_prism_only_run_reports_the_participants_mismatch_too(tmp_path):
    root = _project(tmp_path, ["sub-01"])
    (root / "sub-02").mkdir()
    (root / "dataset_description.json").write_text(
        json.dumps({"Name": "x", "BIDSVersion": "1.10.0", "DatasetType": "raw"})
    )

    issues, _ = validate_dataset(str(root), run_bids=False, run_prism=True)

    assert any("participants.tsv mismatch" in message for _, message, _ in issues)


def test_rows_without_folder_are_prescreening_and_raise_no_warning(tmp_path):
    (tmp_path / "participants.tsv").write_text(
        "participant_id\tgroup\nsub-01\tcontrol\nsub-02\tscreening-only\nsub-03\tcontrol\n"
    )
    (tmp_path / "sub-01").mkdir()

    assert _check_participants_subject_alignment(str(tmp_path)) == []


@pytest.mark.parametrize("folder", ["beh", "anat"])
def test_flat_study_with_only_bids_owned_data_has_its_subject(tmp_path, monkeypatch, folder):
    monkeypatch.setattr("src.runner._run_bids_validator", lambda *a, **k: [])
    root = _dataset(tmp_path, participants=["participants.tsv"])
    data = root / "sub-01" / folder
    data.mkdir(parents=True)
    (data / "sub-01_task-stroop_beh.tsv").write_text("response_time\n0.54\n")

    issues, stats = validate_dataset(str(root), run_bids=True, run_prism=True)

    assert not [i for i in issues if "No subjects found" in i[1]]
    assert stats.subjects == {"sub-01"}


@pytest.mark.parametrize(
    "folder, annexed",
    [("pet", False), ("perf", False), ("mrs", False), ("emg", False), ("anat", True)],
)
def test_any_file_or_annex_link_in_a_subject_folder_is_subject_data(tmp_path, folder, annexed):
    """pet/, meg/ ... are not counted in the statistics, nor are links without content."""
    root = _dataset(tmp_path, participants=["participants.tsv"])
    data = root / "sub-01" / folder
    data.mkdir(parents=True)
    (data / ".DS_Store").write_text("")
    assert len(_no_subject_errors(root)) == 1

    file = data / f"sub-01_{folder}.nii.gz"
    if annexed:
        try:
            file.symlink_to(tmp_path / "not-fetched")
        except OSError:
            pytest.skip("symlinks not available")
    else:
        file.write_bytes(b"")

    assert _no_subject_errors(root) == []


@pytest.mark.parametrize(
    "file",
    ["surveys/sub-01_task-x_survey.tsv", ".git/HEAD", ".datalad/config", ".gitattributes"],
)
def test_files_outside_data_folders_are_not_subject_data(tmp_path, file):
    """A misspelled folder or DataLad bookkeeping must not hide that nothing is validated."""
    root = _dataset(tmp_path, participants=["participants.tsv"])
    target = root / "sub-01" / file
    target.parent.mkdir(parents=True)
    target.write_text("a\n1\n")

    errors = _no_subject_errors(root)

    assert len(errors) == 1
    assert "no sub-* folders" not in errors[0]  # the folder is there, it just holds no data


@pytest.mark.parametrize("link", ["sub-01/pet", "sub-01/ses-01/pet"])
def test_data_in_a_linked_data_folder_is_subject_data(tmp_path, link):
    store = tmp_path / "store"
    (store / "run.ds").mkdir(parents=True)  # directory-format data counts too
    (store / "run.ds" / "data").write_text("x")
    root = _dataset(tmp_path, participants=["participants.tsv"])
    (root / link).parent.mkdir(parents=True)
    try:
        (root / link).symlink_to(store, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not available")

    assert _no_subject_errors(root) == []
