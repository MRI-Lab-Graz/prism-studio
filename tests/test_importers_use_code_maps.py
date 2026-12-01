"""Every importer that takes participant IDs from data uses the project's code maps, or is a listed gap."""

import re
from pathlib import Path

from test_importers_use_session_policy import FOLLOWS_POLICY

ROOT = Path(__file__).resolve().parents[1]
CODE_MAPS = re.compile(r"ProjectCodeMaps|_apply_participant_ids")

USES_CODE_MAPS = [
    "app/src/converters/survey.py",
    "src/batch_convert.py",
    "src/converters/biometrics.py",
    "src/environment_conversion.py",
    "src/biosample_import.py",
]

EXEMPT = {"src/project_registration.py": "reads no participant IDs"}

KNOWN_GAPS = {"src/participants_backend.py": "participants import takes the ID column as it is"}


def test_every_session_importer_is_classified():
    assert not set(FOLLOWS_POLICY) - set(USES_CODE_MAPS) - set(EXEMPT) - set(KNOWN_GAPS)


def test_importers_marked_as_using_code_maps_do():
    for rel in USES_CODE_MAPS:
        assert CODE_MAPS.search((ROOT / rel).read_text(encoding="utf-8")), rel


def test_gaps_are_real_files_that_do_not_use_them_yet():
    for rel in KNOWN_GAPS:
        assert not CODE_MAPS.search((ROOT / rel).read_text(encoding="utf-8")), f"{rel}: move it to USES_CODE_MAPS"
