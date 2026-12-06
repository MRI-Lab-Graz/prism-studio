# Handoff: code maps for all importers (updated 2026-12-01)

Branch `feat/code-maps`, pushed, not merged, no pull request. Current `main` (up to #342) is merged in.

## State

Plan `docs/superpowers/plans/2026-11-26-code-maps-all-importers.md`: tasks 1-4, 6 and 7 done.
Task 5 (participants) is left out on request; `participants_backend.py` is the one listed gap.
Also done: one branch review with fixes; in a project with maps a raw file without a map for its modality
stops; the Renamer uses the maps when it saves into a project.

Full suite 2026-12-01: 10230 passed, 72 failed, all browser accessibility tests stopping on a file missing
in the worktree.

## Before merging

`ponytail:ponytail-audit`, `/code-review`, `/security-review`. The branch review predates the last two features.

## Release notes

- Batch convert (and the Organizer) and biometrics follow the project's session rule: one timepoint means
  `ses-1`; multiple timepoints stop on unmapped sessions.
- An existing `code/<modality>_code_map.tsv` is applied without being asked.
- With code maps, a raw file whose modality has no map stops unless it names a participant of a map.
- Two files that end up as one output now stop the save instead of overwriting.

## Open, not changed

- CLI `physio batch-convert --modality` offers only `all` and `physio`; Studio's Organizer sends others
  (CLI/Studio parity gap).
- `tests/e2e/test_file_management_flows.py::test_organizer_folder_upload_previews_then_copies_into_the_prism_layout`
  fails when the browser tests run after other tests (probably a leaked stub; not traced).
- A file name that is not `sub-..._...` is logged as typed.
- The Varioport sidecar records a temporary path for the `.def` file.
- Studio's survey and biometrics logs echo the first 4 uploaded lines, including typed codes.
- The Renamer's preview, ZIP and `--output` show names as renamed.
