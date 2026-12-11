"""A specification release is fetched into a user cache; a project's results do not change by itself."""

import json
from pathlib import Path

import pytest

import src.spec_fetch as spec_fetch
from src.spec_fetch import (
    NeedsNewerStudio, SpecFetchError, available_tags, cache_root, fetch_release, release_dirs,
)

SHIPPED_SCHEMAS = Path(__file__).resolve().parents[1] / "app" / "schemas"


@pytest.fixture
def fake_release(monkeypatch):
    """Replace the download: the "release" is a folder with the given content."""

    def make(tag="v9.0.0", survey_version="9.9.9", broken_term=None, minimum_studio=None):
        def download(wanted, dest, timeout=60):
            top = Path(dest) / f"prism-specification-{wanted}"
            stable = top / "schemas" / "stable"
            stable.mkdir(parents=True)
            (stable / "survey.schema.json").write_text(json.dumps({"version": survey_version}))
            (stable / "entities.schema.json").write_text(json.dumps({"modalities": {}}))
            (top / "terms" / "biometrics").mkdir(parents=True)
            (top / "terms" / "biometrics" / "new-term.json").write_text(broken_term or "{}")
            (top / "scripts").mkdir()
            (top / "scripts" / "evil.py").write_text("raise SystemExit")
            if minimum_studio:
                (top / "compatibility.json").write_text(json.dumps({"MinimumStudioVersion": minimum_studio}))
            return top

        monkeypatch.setattr(spec_fetch, "download", download)
        return tag

    return make


def test_fetch_release_overlays_modality_schemas_and_keeps_shipped_rules(fake_release):
    fake_release()
    folder = fetch_release("v9.0.0")
    schemas, terms, _ = release_dirs("v9.0.0")
    assert json.loads((schemas / "stable/survey.schema.json").read_text())["version"] == "9.9.9"
    for name in ("entities", "project"):
        shipped = (SHIPPED_SCHEMAS / "stable" / f"{name}.schema.json").read_bytes()
        assert (schemas / "stable" / f"{name}.schema.json").read_bytes() == shipped
    assert (terms / "biometrics" / "new-term.json").is_file()
    assert not list(folder.rglob("*.py"))  # no code from the network
    assert available_tags()[-1] == "v9.0.0"


def test_a_broken_release_leaves_no_folder(fake_release):
    fake_release(broken_term="{not json")
    with pytest.raises(SpecFetchError):
        fetch_release("v9.0.0")
    assert list(cache_root().iterdir()) == []


def test_release_that_needs_a_newer_studio_is_refused(fake_release):
    fake_release(minimum_studio="99.0.0")
    with pytest.raises(NeedsNewerStudio):
        fetch_release("v9.0.0")
    assert "v9.0.0" not in available_tags()


@pytest.mark.parametrize("tag", ["../..", "v1", "main"])
def test_only_release_tags_become_paths(tag):
    with pytest.raises(SpecFetchError):
        fetch_release(tag)
