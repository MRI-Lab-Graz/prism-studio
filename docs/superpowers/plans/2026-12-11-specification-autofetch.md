# Specification Auto-Fetch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** New schema versions and terms of prism-specification reach users without a Studio release; a project changes version only when the user switches.

**Architecture:** `src/spec_fetch.py` downloads a tagged release into a per-user cache. `project.json` pins the versions (schemas per modality as today, plus one term tag). The existing `modality-version` machinery switches them; Studio only triggers it.

**Tech Stack:** Python stdlib only (urllib, tarfile), Flask, plain JS, pytest, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-11-term-autofetch-design.md`

## Global Constraints

- Auto-fetch, never auto-update. Fetch failures never raise out of a validation run and never block it.
- No code from the network: only `schemas/`, `terms/`, `mappings/`, `compatibility.json` are taken from a release.
- From a release's schemas only `stable/<m>.schema.json` and `archive/<m>/*.schema.json` for modalities `<m>` the **shipped** `entities.schema.json` knows. `entities.schema.json` and all other schemas stay shipped (a new kind of data still needs a Studio release).
- Tags match `v\d+\.\d+\.\d+`; any tag read from `project.json` is checked with `re.fullmatch` before it becomes a path or URL.
- `PRISM_SPEC_AUTOFETCH=0` disables fetching; `PRISM_SPEC_CACHE` overrides the cache folder (default `~/.prism-studio/specification`). `tests/conftest.py` sets both, so no test touches the network or the real cache.
- Fetch at most once per 24 h, network timeout 5 s.
- One branch and PR per part (A, B, C), in a worktree.

## Review Focus

1. Offline, proxy or GitHub rate limit: validation runs as before, no traceback (Task 2).
2. Interrupted or concurrent download: no half-filled `<tag>/` folder is ever used (Task 1).
3. Shared project with a hand-edited or unavailable `TermsVersion` (`"../.."`, `v9.9.9`): warning, shipped terms (Task 4).
4. Frozen build and Docker: shipped tag is known although `specification.lock.json` is not next to the code (Task 1).
5. Dataset without `project.json`: always the shipped versions, so results are reproducible (Task 4).

---

## Part A: fetching

### Task 1: Download a release into the cache

**Files:**
- Create: `src/spec_fetch.py`, `tests/test_spec_fetch.py`
- Modify: `scripts/sync_specification.py` (import `archive_url`, `extract`, `download` from `src/spec_fetch.py`, delete its copies), `tests/conftest.py`, `scripts/build/build_app.py` (add `specification.lock.json` to `datas`), `Dockerfile` (`COPY` it)

**Interfaces (Produces):**
- `cache_root() -> Path`
- `shipped_tag() -> str` (from `specification.lock.json`)
- `fetch_release(tag: str) -> Path`: returns `cache_root()/tag`, holding `schemas/` (a copy of the shipped schema folder with the release's modality schemas on top), `terms/`, `mappings/`; raises `SpecFetchError`
- `available_tags() -> list[str]`: shipped plus cached, oldest first
- `release_dirs(tag: str) -> tuple[Path, Path, Path]`: (schemas, terms, mappings); the shipped tag gives the shipped folders
- `newest_tag() -> str`
- `NeedsNewerStudio(SpecFetchError)`: `compatibility.json` `{"MinimumStudioVersion": "X.Y.Z"}` above `src.__version__`; a missing file means compatible

- [ ] **Step 1: Failing tests** (`download` monkeypatched to return a fake extracted release folder)

```python
def test_fetch_release_overlays_modality_schemas_and_keeps_shipped_rules(fake_release):
    fake_release(tag="v9.0.0", survey_version="9.9.9", entities={"modalities": {}})
    schemas, terms, _ = release_dirs(fetch_release("v9.0.0").name)
    assert json.loads((schemas / "stable/survey.schema.json").read_text())["version"] == "9.9.9"
    assert (schemas / "stable/entities.schema.json").read_bytes() == SHIPPED_ENTITIES
    assert (schemas / "stable/project.schema.json").is_file()
    assert available_tags()[-1] == "v9.0.0"

def test_a_broken_release_leaves_no_folder(fake_release):
    fake_release(tag="v9.0.0", broken_term="{not json")
    with pytest.raises(SpecFetchError):
        fetch_release("v9.0.0")
    assert not (cache_root() / "v9.0.0").exists()

def test_release_that_needs_a_newer_studio_is_refused(fake_release):
    fake_release(tag="v9.0.0", minimum_studio="99.0.0")
    with pytest.raises(NeedsNewerStudio):
        fetch_release("v9.0.0")
```

- [ ] **Step 2:** `pytest tests/test_spec_fetch.py -q` fails on the missing module.
- [ ] **Step 3:** Implement. Build in `tempfile.mkdtemp(dir=cache_root())`, parse every `.json`, then `os.replace` to `<tag>`; an existing `<tag>` wins (another process was faster).
- [ ] **Step 4:** `pytest tests/test_spec_fetch.py tests/test_sync_specification.py tests/test_vendored_specification.py -q` passes.
- [ ] **Step 5:** Commit `feat(spec): fetch a specification release into a user cache`.

### Task 2: Auto-fetch and `spec update`

**Files:**
- Modify: `src/spec_fetch.py`, `app/src/runner.py:validate_dataset`, `app/src/cli/parser.py`, `app/src/cli/dispatch.py`, `app/src/cli/commands/spec.py`, `tests/test_spec_fetch.py`

**Interfaces:**
- `list_tags(timeout: float = 5) -> list[str]`: `https://api.github.com/repos/MRI-Lab-Graz/prism-specification/git/matching-refs/tags/v`
- `auto_fetch(force: bool = False) -> str`: a one-line message ("" when nothing new); never raises; stamps `cache_root()/last_check`
- CLI `python prism_tools.py spec update [--json]` = `auto_fetch(force=True)`

- [ ] **Step 1: Failing tests**

```python
def test_auto_fetch_offline_is_silent(monkeypatch):
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")
    monkeypatch.setattr(spec_fetch, "list_tags", lambda **_: (_ for _ in ()).throw(OSError("offline")))
    assert auto_fetch() == ""

def test_auto_fetch_runs_once_a_day_and_respects_off_switch(monkeypatch, fake_release):
    fake_release(tag="v9.0.0")
    calls = []
    monkeypatch.setattr(spec_fetch, "list_tags", lambda **_: calls.append(1) or ["v9.0.0"])
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "0")
    assert auto_fetch() == "" and not calls
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "1")
    assert "v9.0.0" in auto_fetch()
    assert auto_fetch() == "" and len(calls) == 1
```

- [ ] **Step 2:** Run, see them fail.
- [ ] **Step 3:** Implement; `validate_dataset` calls `auto_fetch()` first and adds a non-empty message as an `INFO` issue.
- [ ] **Step 4:** `pytest tests/test_spec_fetch.py tests/test_specification_runs.py -q` passes.
- [ ] **Step 5:** Commit `feat(spec): auto-fetch new releases, spec update command`.

### Task 3: prism-specification tags itself

**Files (repository `prism-specification`, own PR):**
- Create: `.github/workflows/tag.yml`

- [ ] **Step 1:** On push to `main` touching `schemas/**`, `terms/**` or `mappings/**`: run the repository's tests, then push the next patch tag after the highest `v*` tag (`permissions: contents: write`, one `concurrency` group).
- [ ] **Step 2:** `actionlint .github/workflows/tag.yml` is clean.
- [ ] **Step 3:** Commit. The first real tag after the merge (it contains Y-Balance) is the check.

---

## Part B: pinning and switching

### Task 4: Runs use the pinned versions

**Files:**
- Modify: `src/modality_versions.py`, `src/term_registry.py`, `src/specification.py:load_specification`, `app/src/runner.py:_load_schemas`, `app/schemas/stable/project.schema.json` (`TermsVersion`, `TermsVersionAcknowledged`), callers of `load_registry`/`load_mappings` that act on a project (`src/spec_overlay.py`, `app/src/cli/commands/terms.py`, `src/spec_contribute.py`, `src/biosample_import.py`, `src/environment_conversion.py`)
- Test: `tests/test_modality_version_pins.py`

**Interfaces:**
- `term_registry.project_terms(project_root)`: context manager; inside it `load_registry`/`load_mappings` without `root` read the project's pinned tag
- `modality_versions.read_terms_pin(project_root) -> str | None` (None when absent or not a tag)
- `modality_versions._dir(None)` = schema folder of `newest_tag()`; a root without readable `project.json` uses the shipped folder
- `current_survey_schema_version` keeps the shipped folder (writers produce the format their code knows)
- `pin_unpinned_in_use` also pins `TermsVersion` to `newest_tag()`

- [ ] **Step 1: Failing tests** (cache holds a fake `v9.0.0` with one extra term and a newer survey schema)

```python
def test_pinned_project_keeps_its_terms_and_schema_after_a_fetch(project_pinned_shipped, fake_cache):
    spec = load_specification(project_root=project_pinned_shipped)
    assert "new-term" not in spec.terms["biometrics"]
    _, sources = _load_schemas(str(project_pinned_shipped), None, None)
    assert sources["survey"] == "project.json"

@pytest.mark.parametrize("pin", ["../..", "v8.8.8"])
def test_bad_or_missing_terms_pin_warns_and_uses_shipped(project, pin):
    set_json(project / "project.json", TermsVersion=pin)
    spec = load_specification(project_root=project)
    assert "new-term" not in spec.terms["biometrics"]
    assert any("TermsVersion" in p for p in spec.overlay_problems)

def test_dataset_without_project_json_uses_shipped_versions(tmp_path, fake_cache):
    schemas, _ = _load_schemas(str(tmp_path), None, None)
    assert schemas["survey"]["version"] == current_survey_schema_version()
    assert "new-term" not in load_specification(project_root=tmp_path).terms["biometrics"]
```

- [ ] **Step 2:** Run, see them fail.
- [ ] **Step 3:** Implement. A pinned tag that is not cached is fetched once; on failure add the warning to `Specification.overlay_problems`.
- [ ] **Step 4:** `pytest tests/test_modality_version*.py tests/test_specification*.py tests/test_runner_modality_versions.py -q` passes.
- [ ] **Step 5:** Commit `feat(spec): validate with the project's pinned versions`.

### Task 5: Switch to any version; a note instead of a gate

**Files:**
- Modify: `src/modality_versions.py`, `app/src/cli/commands/modality_version.py`, `app/src/cli/parser.py`, `app/src/web/blueprints/validation.py:774` and `:948`, `app/prism.py:458-470`
- Test: `tests/test_cli_modality_version.py`, `tests/test_schema_choice_and_term_note.py`

**Interfaces:**
- `check_update(project_root, name, schema_dir=None, target: str | None = None)`, `update_modality(..., target=None)`
- `set_version(project_root, name: str, version: str) -> str`: `name` is a modality or `"terms"`
- CLI `modality-version set <project> <name> <version>`; `list`, `status`, `update`, `freeze` accept `terms`
- Validation always runs (user decision 2026-12-11). A newer version is one note from `format_pending_hint`, which covers terms and names the versions used. Delete `choice_required` and the tests that expect a stop or a refusal.

- [ ] **Step 1: Failing tests**

```python
def test_set_switches_down_and_up(project, capsys):
    cmds.cmd_modality_version_set(_args(project, name="survey", version=OLDER))
    assert read_pins(project)[0]["survey"] == OLDER
    cmds.cmd_modality_version_set(_args(project, name="terms", version="v9.0.0"))
    assert read_terms_pin(project) == "v9.0.0"
```

- [ ] **Step 2:** Run, see it fail.
- [ ] **Step 3:** Implement; a version that is not available exits with the list of available ones.
- [ ] **Step 4:** `pytest tests/test_cli_modality_version.py tests/test_modality_version*.py tests/test_schema_choice_and_term_note.py -q` passes and `grep -rn choice_required src app tests` is empty.
- [ ] **Step 5:** Commit `feat(spec): switch schema and term versions in a project`.

---

## Part C: the Versions section

### Task 6: Versions on the project page

The project page is the one place where a user switches a project's version. The Validate page prints the versions in use (Task 7 adds the one-run override).

**Files:**
- Create: `app/templates/includes/projects/versions_section.html`, `app/static/js/modules/projects/versions-card.js`
- Modify: `src/modality_versions.py`, `app/templates/includes/projects/page_sections.html` (include after `run_map_section.html`), `app/src/web/blueprints/projects.py`, `app/templates/index.html:81-105` and `:288` and `decide_schema_version` in `validation.py` (read-only badges plus the link), `docs/SCHEMA_VERSIONING.md`, `docs/CLI_REFERENCE.md`
- Test: `tests/test_modality_versions.py`, `tests/test_cli_studio_parity.py`

**Interfaces:**
- `project_versions(project_root) -> list[dict]`: `{"name", "selected", "newest", "versions", "newer": bool}`, one per modality in use plus `"terms"`; also in `modality-version status --json` as `"rows"`
- `GET /api/projects/versions` returns those rows; `POST` `{name, version}` calls `set_version`

- [ ] **Step 1: Failing tests:** `project_versions` lists `survey` and `terms` and no `physio` for a project with survey data only; parity test: `modality-version set` and the POST write identical `project.json` files.
- [ ] **Step 2:** Run, see them fail.
- [ ] **Step 3:** Implement with `section_card` and `field_label`; one pull-down per row, badge when `newer`, texts set with `textContent`.
- [ ] **Step 4:** Tests pass; open the project page with the `run` skill and switch a version both ways.
- [ ] **Step 5:** Commit `feat(studio): Versions section on the project page`.

---

### Task 7: Validate with other schema versions, for one run

**Files:**
- Modify: `app/templates/index.html` (advanced section: one pull-down per modality in use, default "project: X.Y.Z"), `app/src/web/blueprints/validation.py` (pass the choices as `modality_versions` to the runner, parsed by `parse_overrides`)
- Test: `tests/test_cli_studio_parity.py`

**Interfaces:** consumes `project_versions` (Task 6); the CLI already has `--modality-version NAME=X.Y.Z`.

- [ ] **Step 1: Failing test:** the Studio run with `survey=<older>` reports the same issues as `prism.py --modality-version survey=<older>`, and `project.json` is unchanged.
- [ ] **Step 2:** Run, see it fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Test passes; try it in the page with the `run` skill.
- [ ] **Step 5:** Commit `feat(studio): validate with other schema versions for one run`.

---

## Afterwards

Add `Term` to the 33 columns of the Dance_and_Brain sidecars (grip strength, sit-and-reach, Y-Balance with medial → posteromedial and lateral → posterolateral, leg length). Not part of any PR.

Each PR ends with `ponytail:ponytail-audit`, `/code-review` and, for Part A and B (network, project data), `/security-review`.
