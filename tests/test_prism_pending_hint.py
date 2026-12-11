"""A prism.py run says when a newer modality schema than the pinned one exists."""

import json
import os
import subprocess
import sys
from pathlib import Path

import src.modality_versions as mv

PRISM = Path(__file__).resolve().parents[1] / "app" / "prism.py"


def _run(tmp_path, survey_version):
    project = tmp_path / "proj"
    (project / "sub-01" / "survey").mkdir(parents=True)
    (project / "sub-01" / "survey" / "sub-01_task-x_survey.tsv").write_text("a\n1\n")
    (project / "dataset_description.json").write_text(json.dumps({"Name": "x", "BIDSVersion": "1.8.0"}))
    (project / "project.json").write_text(json.dumps({"SchemaVersions": {"survey": survey_version}}))
    return subprocess.run(
        [sys.executable, str(PRISM), str(project), "--no-bids"],
        capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PRISM_SKIP_VENV_CHECK": "1"},
    )


def test_hint_shown_when_pinned_older(tmp_path):
    assert "Newer versions are available: survey" in _run(tmp_path, "1.1.1").stdout


def test_no_hint_when_pinned_at_current(tmp_path):
    assert "Newer versions are available" not in _run(tmp_path, mv.current_version("survey")).stdout
