"""Every module that writes run-<label> output names for imported data takes the label through the run map
(ImportRuns / run_target), or says why it does not."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = re.compile(r"ImportRuns|run_target|run_for_session")

FOLLOWS_POLICY = [
    "src/batch_convert.py",
    "src/biosample_import.py",
    "src/converters/biometrics.py",
    "src/environment_result_helpers.py",  # gets the written run from environment_conversion (ImportRuns)
    "app/src/converters/csv.py",
    "app/src/converters/survey.py",
]

EXEMPT = {  # writes run- text, but not from the data being imported
    "src/run_map.py": "the run map itself",
    "app/src/converters/survey_core.py": "normalizer; survey.py applies the run map before the file name is built",
    "app/src/converters/survey_processing.py": "normalizer; survey.py applies the run map before the file name is built",
    "app/src/cli/commands/survey.py": "label normalizer for survey inspection output",
    "app/src/converters/excel_to_survey.py": "template builder: RunHint metadata, no data files",
    "src/converters/excel_to_biometrics.py": "template builder: RunHint metadata, no data files",
    "app/src/web/backend_monitoring.py": "monitoring labels",
    "src/project_registration.py": "registers the runs a converter already wrote",
}

KNOWN_GAPS: dict[str, str] = {}  # importers that still use their own run handling

WRITES_RUNS = re.compile(r"f\"[^\"]*_?run-\{|f'[^']*run-\{|\"run-\" ?\+|run-%")


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_policy_followers_consult_the_run_map():
    for rel in FOLLOWS_POLICY:
        assert POLICY.search(_read(rel)), rel


def test_every_run_writing_module_is_classified():
    found = {
        p.relative_to(ROOT).as_posix()
        for base in ("src", "app/src")
        for p in (ROOT / base).rglob("*.py")
        if WRITES_RUNS.search(p.read_text(encoding="utf-8"))
    }
    unclassified = found - set(FOLLOWS_POLICY) - set(EXEMPT) - set(KNOWN_GAPS)
    assert not unclassified, f"classify these importers (follow the run map or exempt with a reason): {sorted(unclassified)}"


def test_the_lists_do_not_name_files_that_no_longer_write_runs():
    for rel in [*FOLLOWS_POLICY, *EXEMPT, *KNOWN_GAPS]:
        assert WRITES_RUNS.search(_read(rel)), f"{rel} writes no run- names any more; remove it from the lists"
