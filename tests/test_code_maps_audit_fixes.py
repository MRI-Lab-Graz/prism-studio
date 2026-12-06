"""Found in the review of feat/code-maps: git missing, a broken .git file."""

import subprocess

from src.git_exclude import ensure_git_excluded, tracked_sensitive_files


def test_a_project_without_git_installed_has_no_tracked_files(tmp_path, monkeypatch):
    def no_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", no_git)
    assert tracked_sensitive_files(tmp_path) == []


def test_a_git_file_without_a_gitdir_line_writes_nothing(tmp_path):
    (tmp_path / ".git").write_text("", encoding="utf-8")
    ensure_git_excluded(tmp_path, "code/logs")
    assert sorted(p.name for p in tmp_path.iterdir()) == [".git"]


def test_a_gitdir_that_does_not_exist_is_not_created(tmp_path):
    project, elsewhere = tmp_path / "project", tmp_path / "elsewhere"
    project.mkdir()
    (project / ".git").write_text(f"gitdir: {elsewhere}\n", encoding="utf-8")
    ensure_git_excluded(project, "code/logs")
    assert not elsewhere.exists()
