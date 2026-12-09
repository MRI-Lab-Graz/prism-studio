"""prism_tools.py run-map show / set / unset."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from src.cli.commands.run_map import (
    cmd_run_map_set,
    cmd_run_map_show,
    cmd_run_map_unset,
)

from src.run_map import load_run_map


def args(proj, **kw):
    return SimpleNamespace(**{"project": str(proj), "session": None, **kw})


def test_set_show_unset_round_trip_with_a_session_scope(tmp_path, capsys):
    cmd_run_map_set(args(tmp_path, label="vorher", target="pre"))
    cmd_run_map_set(args(tmp_path, label="vorher", target="baseline", session="3"))
    assert load_run_map(tmp_path) == {"*": {"vorher": "pre"}, "ses-3": {"vorher": "baseline"}}

    capsys.readouterr()
    cmd_run_map_show(args(tmp_path, json=True))
    assert json.loads(capsys.readouterr().out) == {"map": {"*": {"vorher": "pre"}, "ses-3": {"vorher": "baseline"}}}

    cmd_run_map_unset(args(tmp_path, label="vorher", session="3"))
    assert load_run_map(tmp_path) == {"*": {"vorher": "pre"}}


def test_show_in_words(tmp_path, capsys):
    cmd_run_map_show(args(tmp_path, json=False))
    assert "no entries" in capsys.readouterr().out
    cmd_run_map_set(args(tmp_path, label="vorher", target="pre", session="3"))
    capsys.readouterr()
    cmd_run_map_show(args(tmp_path, json=False))
    out = capsys.readouterr().out
    assert "ses-3" in out and "'vorher' -> pre" in out


def test_invalid_target_is_exit_code_2(tmp_path, capsys):
    with pytest.raises(SystemExit) as info:
        cmd_run_map_set(args(tmp_path, label="x", target="run-1"))
    assert info.value.code == 2
    assert "letters and digits" in capsys.readouterr().out
