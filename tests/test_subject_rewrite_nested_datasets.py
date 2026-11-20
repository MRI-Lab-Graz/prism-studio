"""Subject rewrite on a dataset whose sub-* folders are DataLad subdatasets: the superproject is
saved once for the whole batch (not once per subject), and the result is the same as before."""

import shutil
import subprocess
from pathlib import Path

import pytest

from src.repo_rewrite_datalad_runner import apply_subject_rewrite

pytestmark = pytest.mark.skipif(
    not shutil.which("datalad") or not shutil.which("git-annex"), reason="needs DataLad and git-annex"
)


def run(*cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def build(tmp_path, subjects):
    root = tmp_path / "ds"
    run("datalad", "create", "-c", "text2git", str(root), cwd=tmp_path)
    for sid in subjects:
        run("datalad", "create", "-c", "text2git", "-d", ".", sid, cwd=root)
        anat = root / sid / "ses-1" / "anat"
        anat.mkdir(parents=True)
        (anat / f"{sid}_ses-1_T1w.nii.gz").write_bytes(bytes(range(256)) * 8)  # binary, so annex keeps it
        (anat / f"{sid}_ses-1_T1w.json").write_text("{}")
        run("datalad", "save", "-d", sid, "-m", f"data {sid}", cwd=root)
    run("datalad", "save", "-m", "subjects", cwd=root)
    return root


def test_superproject_is_saved_once_for_the_whole_batch(tmp_path):
    root = build(tmp_path, ["sub-134001", "sub-134002", "sub-134003"])
    before = int(run("git", "rev-list", "--count", "HEAD", cwd=root))

    result = apply_subject_rewrite(
        root, mode="last3", example_subject=None, keep_fragment=None, allow_many_to_one=False
    )

    assert result["applied"] is True
    assert int(run("git", "rev-list", "--count", "HEAD", cwd=root)) == before + 1
    dirty = run("git", "status", "--porcelain", "--ignore-submodules=none", cwd=root).splitlines()
    assert [line for line in dirty if ".prism/" not in line] == []  # .prism/ is the undo log
    gitmodules = (root / ".gitmodules").read_text()
    assert 'path = sub-001' in gitmodules and "sub-134001" not in gitmodules
    # each subject committed its own rename, files keep their annex content
    assert "Rewrite subject IDs" in run("git", "log", "-1", "--format=%s", cwd=root / "sub-001")
    moved = root / "sub-001" / "ses-1" / "anat" / "sub-001_ses-1_T1w.nii.gz"
    assert moved.is_symlink() and moved.exists()


def test_a_cancelled_batch_still_records_the_subjects_already_renamed(tmp_path):
    from src.repo_rewrite_datalad_runner import RewriteCancelledError

    root = build(tmp_path, ["sub-134001", "sub-134002", "sub-134003"])
    calls = iter([False, True, True])  # cancelled before the second subject
    with pytest.raises(RewriteCancelledError):
        apply_subject_rewrite(
            root, mode="last3", example_subject=None, keep_fragment=None, allow_many_to_one=False,
            is_cancelled=lambda: next(calls),
        )
    dirty = run("git", "status", "--porcelain", "--ignore-submodules=none", cwd=root).splitlines()
    assert [line for line in dirty if ".prism/" not in line] == []
    gitmodules = (root / ".gitmodules").read_text()
    assert "path = sub-001" in gitmodules and "path = sub-134002" in gitmodules
