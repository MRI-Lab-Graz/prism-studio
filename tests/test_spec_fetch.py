"""A specification release is fetched into a user cache; a project's results do not change by itself."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.spec_fetch as spec_fetch
from src.spec_fetch import (
    NeedsNewerStudio, SpecFetchError, auto_fetch, available_tags, cache_root, fetch_release, release_dirs,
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


def test_auto_fetch_offline_is_silent_but_a_forced_update_says_why(monkeypatch):
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")

    def offline(**_):
        raise OSError("offline")

    monkeypatch.setattr(spec_fetch, "list_tags", offline)
    assert auto_fetch() == ""
    with pytest.raises(SpecFetchError, match="offline"):
        auto_fetch(force=True)


def test_auto_fetch_runs_once_a_day_and_respects_the_off_switch(monkeypatch, fake_release):
    fake_release()
    calls = []
    monkeypatch.setattr(spec_fetch, "list_tags", lambda **_: calls.append(1) or ["v9.0.0"])
    assert auto_fetch() == "" and not calls  # conftest: PRISM_SPEC_AUTOFETCH=0
    assert list(cache_root().iterdir()) == []  # switched off: nothing is written either
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")
    assert "v9.0.0" in auto_fetch()
    assert auto_fetch() == "" and len(calls) == 1


def test_a_release_for_a_newer_studio_is_reported_and_an_older_one_taken(monkeypatch, fake_release):
    fake_release()
    plain = spec_fetch.download

    def download(tag, dest, timeout=60):
        top = plain(tag, dest)
        if tag == "v9.0.1":
            (top / "compatibility.json").write_text(json.dumps({"MinimumStudioVersion": "99.0.0"}))
        return top

    monkeypatch.setattr(spec_fetch, "download", download)
    monkeypatch.setattr(spec_fetch, "list_tags", lambda **_: ["v9.0.0", "v9.0.1"])
    message = auto_fetch(force=True)
    assert "v9.0.0" in message and "99.0.0" in message
    assert available_tags()[-1] == "v9.0.0"


def test_validation_names_a_downloaded_release_and_spec_update_runs_it(monkeypatch, tmp_path, capsys):
    from src.cli.commands.spec import cmd_spec_update
    from src.runner import validate_dataset

    monkeypatch.setattr(spec_fetch, "auto_fetch", lambda force=False: "Specification v9.0.0 downloaded.")
    issues, _ = validate_dataset(str(tmp_path))
    assert ("INFO", "Specification v9.0.0 downloaded.") in issues

    cmd_spec_update(SimpleNamespace(json=True))
    assert json.loads(capsys.readouterr().out) == {"success": True, "message": "Specification v9.0.0 downloaded."}


def test_a_studio_update_does_not_reuse_releases_built_on_the_old_schemas(monkeypatch, fake_release):
    import src

    fake_release()
    fetch_release("v9.0.0")
    monkeypatch.setattr(src, "__version__", "98.0.0")
    assert "v9.0.0" not in available_tags()


def test_a_refused_release_is_not_downloaded_again(monkeypatch, fake_release):
    fake_release(minimum_studio="99.0.0")
    plain, calls = spec_fetch.download, []
    monkeypatch.setattr(spec_fetch, "download", lambda *a, **k: calls.append(1) or plain(*a, **k))
    for _ in range(2):
        with pytest.raises(NeedsNewerStudio, match="99.0.0"):
            fetch_release("v9.0.0")
    assert len(calls) == 1


@pytest.mark.parametrize("broken", [{"broken_term": "{not json"}, {"minimum_studio": 5}])
def test_a_broken_newest_release_does_not_hide_the_one_before(monkeypatch, fake_release, broken):
    fake_release(**broken)
    bad = spec_fetch.download
    fake_release()
    good = spec_fetch.download
    monkeypatch.setattr(spec_fetch, "download", lambda tag, *a, **k: (bad if tag == "v9.0.1" else good)(tag, *a, **k))
    monkeypatch.setattr(spec_fetch, "list_tags", lambda **_: ["v9.0.0", "v9.0.1"])
    assert "v9.0.0" in auto_fetch(force=True)


def test_the_sync_script_still_takes_a_release_candidate_tag():
    assert spec_fetch.archive_url("v1.6.0-rc.1").endswith("/v1.6.0-rc.1.tar.gz")
