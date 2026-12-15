"""bval/bvec are small text files: they stay in Git, so they are readable in every clone."""

import os
import shutil
import subprocess

import pytest

from src.project_manager import ProjectManager

pytestmark = pytest.mark.skipif(
    not (shutil.which("git-annex") and shutil.which("datalad")),
    reason="needs git-annex and datalad",
)


def _git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


def _dataset(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "x@x.io")
    _git(tmp_path, "config", "user.name", "x")
    _git(tmp_path, "annex", "init", "-q")
    (tmp_path / "dwi.bval").write_text("0 1000 1000\n")
    (tmp_path / "dwi.bvec").write_text("1 0 0\n0 1 0\n0 0 1\n")
    (tmp_path / "dwi.nii.gz").write_bytes(b"\x1f\x8b\x00\x01")
    return tmp_path


def _save(root):
    """What Save DataLad Snapshot does after the repair."""
    subprocess.run(["datalad", "save", "-m", "save"], cwd=root, check=True, capture_output=True)


def _annexed(root):
    return sorted(_git(root, "annex", "find", "--anything").split())


def test_new_files_stay_in_git(tmp_path):
    root = _dataset(tmp_path)
    ProjectManager()._ensure_datalad_editable_metadata_policy_for_root(root)
    _git(root, "annex", "add", ".")
    assert _annexed(root) == ["dwi.nii.gz"]


def test_already_annexed_files_are_moved_back_to_git(tmp_path):
    root = _dataset(tmp_path)
    (root / ".datalad").mkdir()
    _git(root, "annex", "add", "dwi.bval", "dwi.bvec", "dwi.nii.gz")
    _git(root, "commit", "-q", "-m", "annexed")
    os.utime(root / "dwi.bval", (1_000_000, 1_000_000))  # follows the link: an old download
    manager = ProjectManager()

    manager._ensure_datalad_editable_metadata_policy(root)
    result = manager._fix_annexed_text_files(root)

    assert result["errors"] == []
    # A new file, not the annexed one moved back: git-annex recognises a file it knows by
    # inode, size and time, and puts it straight back into the annex (seen on a real dataset).
    assert (root / "dwi.bval").stat().st_mtime > 1_000_000
    _save(root)
    assert _annexed(root) == ["dwi.nii.gz"]
    assert not (root / "dwi.bval").is_symlink()
    assert _git(root, "show", "HEAD:dwi.bval") == "0 1000 1000\n"

    # and a later edit stays in Git too
    (root / "dwi.bval").write_text("0 2000 2000\n")
    _save(root)
    assert _git(root, "show", "HEAD:dwi.bval") == "0 2000 2000\n"


def test_files_that_are_not_downloaded_are_left_alone(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    _dataset(source)
    (source / ".datalad").mkdir()
    _git(source, "annex", "add", ".")
    _git(source, "commit", "-q", "-m", "annexed")
    root = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", str(source), str(root))
    _git(root, "annex", "init", "-q")
    head = _git(root, "rev-parse", "HEAD")

    result = ProjectManager()._fix_annexed_text_files(root)

    assert (result["fixed_count"], result["errors"]) == (0, [])
    assert _git(root, "rev-parse", "HEAD") == head


def test_repair_never_writes_through_a_link_in_the_dataset(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    _dataset(root)
    (root / ".datalad").mkdir()
    _git(root, "annex", "add", "dwi.bval")
    _git(root, "commit", "-q", "-m", "annexed")
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me\n")
    (root / "dwi.bval.prism-tmp").symlink_to(outside)
    manager = ProjectManager()

    manager._ensure_datalad_editable_metadata_policy(root)
    result = manager._fix_annexed_text_files(root)

    assert result["errors"] == []
    assert outside.read_text() == "keep me\n"
    assert not (root / "dwi.bval").is_symlink()
    assert (root / "dwi.bval").stat().st_mode & 0o044  # still readable for the group
