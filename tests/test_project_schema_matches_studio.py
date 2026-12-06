"""project.schema.json describes the project.json that Studio writes (a schema nobody can satisfy misleads readers)."""

import json
from pathlib import Path

import jsonschema
import pytest

from src.project_manager import ProjectManager

SCHEMA = Path(__file__).resolve().parents[1] / "app" / "schemas" / "stable" / "project.schema.json"


def _problems(project_json: Path) -> list[str]:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    data = json.loads(project_json.read_text(encoding="utf-8"))
    return [e.message for e in jsonschema.Draft7Validator(schema).iter_errors(data)]


def test_new_project_satisfies_the_schema(tmp_path):
    root = tmp_path / "p"
    result = ProjectManager().create_project(str(root), {"name": "Demo", "authors": ["A B"]})
    assert result["success"], result
    assert _problems(root / "project.json") == []


def test_project_adopted_from_bids_satisfies_the_schema(tmp_path):
    root = tmp_path / "bids"
    root.mkdir()
    (root / "dataset_description.json").write_text(
        json.dumps({"Name": "X", "BIDSVersion": "1.10.1"}), encoding="utf-8"
    )
    result = ProjectManager().init_on_existing_bids(str(root), {"name": "X"})
    assert result["success"], result
    assert _problems(root / "project.json") == []


@pytest.mark.parametrize("missing", ["Metadata", "Sessions"])
def test_sessions_and_metadata_stay_optional(missing):
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert missing not in schema["required"]
