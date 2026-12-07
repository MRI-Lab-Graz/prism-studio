"""pyreadstat is a compiled extension: the SPSS export tests must run on Windows and macOS on every push."""

from pathlib import Path

import yaml

CI = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


def test_the_sav_export_tests_run_on_windows_and_macos():
    job = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["sav-export"]

    assert set(job["strategy"]["matrix"]["os"]) == {"windows-latest", "macos-latest"}
    assert "tests/test_sav_user_missing.py" in "\n".join(step.get("run", "") for step in job["steps"])
