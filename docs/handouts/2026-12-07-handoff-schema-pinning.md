# Handoff 2026-12-07: schema pinning and template scope

Branch `worktree-fix-template-scope-conversion` (worktree `.claude/worktrees/fix-template-scope-conversion`), 5 commits on
`main` at `d19117a6`. Not merged, not pushed. Specification tag in use: v1.5.30.

## Why (the user's decisions)

A user's survey-converter dry run gave thousands of warnings from an outdated template. Decided with the user:
a project is **pinned** to explicit modality versions in `project.json` (`SchemaVersions`); templates and checks
follow the pin; a template too old for a version must be updated before the pin moves ("refuse until fixed");
versions are always explicit numbers (never "stable"); a modality without a pin is forced to `update`;
a conversion depends only on the templates it uses (other broken templates never block it).

## Done (committed)

- `9ab4fa0a` Studio preview validated every template in `code/library/survey`; now only the used ones. CLI never did
  (test added).
- `aa8b94cf` `load_schema_for_project()` (`src/modality_versions.py`) is the one place that picks a schema: pin, else
  latest, an explicit `X.Y.Z` loads that exact schema, a legacy `v0.x` ignores the pin. Used by editor Validate/Save/
  completeness/schema, the converter's template gate, `library template-validate|score --project`, new
  `library template-schema`. Save stamps `Metadata.SchemaVersion`.
- `4deb37e1` `modality-version update [--check]`: `check_update()` validates every template of the modality against the
  target (missing `Metadata.SchemaVersion` fails); `update` refuses (writes nothing) while one fails, else stamps
  templates and pins the explicit number; an unpinned modality gets pinned the same way.
- `c0bb1f2a` flashed messages keep line breaks (`.flash-message`).
- `30fe4c05` editor schema-version selector: explicit numbers, starts on the pin
  (`editor_versions()`, `/api/template-editor/schema-versions`, `modality-version list --project`).
- `baa59c8c` Validate page: "<modality> has no version pinned" + Update button.

Last full run (no e2e) before the final three commits: 10162 passed, 4 known `edfio` failures. Targeted runs after
each commit were green. Re-run the full suite before merging.

## Open

1. **Hard refusal in an unpinned project.** Today only the Validate-page notice and `update`. Decide where to refuse
   (conversion, template Save, validation) when a modality is in use (data or templates) but has no pin. A refusal in
   `load_schema_for_project` would break many test fixtures (projects with templates and no pin): measure first.
   The Studio route `decide_schema_version` (`app/src/web/blueprints/validation.py`) is the trigger and already runs
   `update_modality`.
2. **Sidecars.** `check_update` covers templates only. Converted data (`sub-*/survey/*.json`) is not checked against
   the new version before the pin moves.
3. **Before merging** (CLAUDE.md): `ponytail:ponytail-audit`, `/code-review`; full suite; docs already updated
   (`docs/SCHEMA_VERSIONING.md`, `docs/CLI_REFERENCE.md`, `CHANGELOG.md`).
4. Known rough edge: the refusal text is a multi-line flash message (readable, not a list UI).

## Notes

- Test data: `/Volumes/Evo/data/nextcloud/PrismStudio` (shared Nextcloud, read only; work on copies in a scratch folder).
  `dev/01_Krea` has no pin, 11 templates stamped 2.1.7, all pass 2.1.8. `archive.intern/01_survey-templates`: 10 of 21
  templates (1.1.1 / 1.2.0) fail 2.1.8 (`Category` required, empty strings, `Creator`, `I18n.Languages`).
- Validator wheel: `src/modality_versions.py` is in `scripts/validator_manifest.txt`; its lazy import of
  `src/template_validate.py` is allowlisted in `tests/test_validator_manifest_closure.py` (update path, never reached
  by the validator). Do not add `template_validate` to the manifest: it pulls most of the converters in.
- In a worktree: `PRISM_SKIP_VENV_CHECK=1`; JS tests need a `node_modules` symlink to the main checkout (remove it
  after); `sed -i ''` is BSD.
