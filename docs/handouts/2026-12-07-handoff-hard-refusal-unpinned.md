# Handoff 2026-12-07: hard refusal in a project without a pinned schema version

One stream, one chat. Read `docs/handouts/2026-12-07-handoff-schema-pinning.md` first (what is built and why).
Worktree `.claude/worktrees/fix-template-scope-conversion`, branch `worktree-fix-template-scope-conversion`
(6 commits on `main` d19117a6, not merged). Work in that worktree; commit there.

## The decision to implement

The user: "if no SchemaVersion, we force to update". A project that **uses** a modality but has **no pin** for it
(no entry in `project.json` `SchemaVersions`) must not silently run against the latest version. The user is told
to run `modality-version update <project> <modality>` (CLI) or press the Update button (Studio Validate page,
already built); `update` checks the templates first and pins an explicit number.

"Uses a modality" = the project has data of it (`present_modalities()`) or templates of it
(`code/library/<modality>/*.json`, `_template_files()`). A new project with neither is NOT refused (nothing is in
use; the first save can pin it, see question 2).

## What exists

- `load_schema_for_project(name, project_root, schema_dir, version)` in `src/modality_versions.py`: the one schema
  choke point (pin, else latest; explicit `X.Y.Z` loads exactly that; legacy `v0.x` ignores the pin). Called by:
  `template_validate.load_template_schema`, `template_save.gate_schema` / `save_template`,
  `template_completeness`, `tools_helpers._load_prism_schema`, `editor_versions`, `library template-schema`.
- Converter gate: `require_complete_template(..., project_root=...)` in `app/src/converters/survey.py` (used tasks
  only) and `src/survey_template_check.py`.
- Validation: `app/src/runner.py` (~l.111) resolves `read_pins` + `resolve_modality_versions` (pin, else latest).
- `update_modality()` / `check_update()` / `format_update_report()`; Studio trigger `decide_schema_version`
  (`app/src/web/blueprints/validation.py`); pending-update hint `format_pending_hint`.

## Open questions to settle first (ask the user, one at a time)

1. **Where to refuse.** Options: (a) in `load_schema_for_project` (one place, widest effect: editor, save, converter
   gate); (b) only conversion and template Save; (c) also validation (`prism.py` / Studio Validate). The validator
   on a legacy project would otherwise keep producing the flood the user reported. Recommendation: (a) for
   everything that writes (convert, save), and for validation a single clear message instead of per-file warnings.
2. **First save in an unpinned project with no templates:** pin the modality at the version it was checked against
   (like an import does), or refuse? Recommendation: pin (an import already does).
3. **Message.** One sentence naming the modality, the version it would use, and both ways to fix it
   (command and Studio button). Same text in CLI and Studio (CLI executes, Studio triggers).

## Risk to measure before coding

A refusal in `load_schema_for_project` will break every test fixture that has a project with templates or data but
no pin. Measure first: add the refusal behind the failing test, run `pytest tests --ignore=tests/e2e -x -q` in the
background with output to a file, count the failures, then fix fixtures by pinning (a small helper in `tests/`
that writes `SchemaVersions`) rather than weakening the rule. Known local failures to ignore: 4 `edfio` physio
report tests.

## TDD plan (CLAUDE.md: always)

1. Failing test: a project with a template (or data) and no pin: `load_schema_for_project` raises
   `ModalityVersionError` naming the fix; an empty project and an explicit `X.Y.Z` do not raise.
2. Failing parity test: `library template-validate --project` (CLI) and `/api/template-editor/validate` (Studio)
   give the same refusal text.
3. Failing test: converting in such a project is refused with that text (CLI `survey convert`; Studio uses the
   same backend).
4. Then the minimal implementation; then fixtures.

## Pitfalls

- Studio routes catch `Exception` and may swallow the message (`list-merged` sets the schema to None): make sure the
  refusal text reaches the user.
- Do not add `src/template_validate.py` to `scripts/validator_manifest.txt` (see the other handoff).
- `src/` is the backend; Studio only triggers (`tests/test_cli_studio_guard.py` fails on a Studio-only backend call).
- Session IDs, text-file annex policy and the other CLAUDE.md rules are unaffected, but `project.json` writes go
  through `_write_pins` (atomic).
- Before merging: `ponytail:ponytail-audit`, `/code-review`, full suite, update `docs/SCHEMA_VERSIONING.md`
  and `CHANGELOG.md`. Sidecar checking is a separate stream (see the other handoff, item 2).

## Test data

`/Volumes/Evo/data/nextcloud/PrismStudio` is a shared Nextcloud folder: read only, work on copies in a scratch
folder. `dev/01_Krea` has no pin and 11 templates (the exact case this refusal is for). Running
`prism_tools.py modality-version ...` on a copy needs a complete `project.json` (Name, Authors, Keywords,
Timepoints), else the project gate blocks the tool.
