"""prism_tools.py mapping migrate: moves old mapping files into code/mapping/ and says what it moved."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from src.cli.commands.mapping import cmd_mapping_migrate


def test_migrate_prints_what_it_moved_then_nothing(tmp_path, capsys):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "session_map.json").write_text("{}", encoding="utf-8")
    cmd_mapping_migrate(SimpleNamespace(project=str(tmp_path)))
    assert "moved code/session_map.json -> code/mapping/sessions.json" in capsys.readouterr().out
    cmd_mapping_migrate(SimpleNamespace(project=str(tmp_path)))
    assert "Nothing to move" in capsys.readouterr().out


def test_migrate_conflict_is_exit_code_2(tmp_path, capsys):
    (tmp_path / "code" / "mapping").mkdir(parents=True)
    (tmp_path / "code" / "session_map.json").write_text("{}", encoding="utf-8")
    (tmp_path / "code" / "mapping" / "sessions.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as info:
        cmd_mapping_migrate(SimpleNamespace(project=str(tmp_path)))
    assert info.value.code == 2
    assert "already exist" in capsys.readouterr().out
