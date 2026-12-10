# Handoff 2026-12-07: open streams

`main` is at `d19117a6` (PR #369), clean. All pull requests of 2026-12-06/07 (#360-#363, #365-#367, specification
#72/#73) are merged and their branches and worktrees deleted. Specification tag in use: v1.5.30.
One stream per chat; take them in this order.

## 1. Recipe anonymization: done (PR #368, merged 2026-12-07)

Left to the user: `*_scores.tsv` files from earlier anonymized `flat` runs and DataLad history of earlier anonymized
runs still hold real IDs.

## 2. Propose changes page theme: done (PR #369, merged 2026-12-07)

Old branch deleted. Open review nits: the theme's info tip is a focusable glyph without an accessible name of its own
(it is also part of the field's name); the example headings are `label`s without a field; the hand-written `.info-tip`
spans in `includes/projects/study_metadata.html` are not keyboard reachable.

## 3. Draft documents in `../prism-studio-foundation` (detached HEAD)

Uncommitted: a change to `docs/superpowers/specs/2026-11-14-template-licensing-decision.md`, five untracked plans and
specs of 2026-11-14/15, and `docs/handouts/`. They exist nowhere else. Ask the user what to keep; never delete unasked.

## Small things noted, not done

- The paper/Word questionnaire does not print the new item field `QuestionText`.
- Conditional questions (#367) were never tried in a live LimeSurvey.
- The Recipe Builder's per-language score Label inputs (#365) were not looked at in a browser.
- `build_invert_transform` (`src/reversed_migration.py`) is a second copy of the Recipe Builder's JavaScript.

## Working notes for this machine

- Tests in a worktree need `PRISM_SKIP_VENV_CHECK=1`. The full suite without e2e takes 7-12 minutes.
- The 4 physio HTML report test failures (`ModuleNotFoundError: edfio`) were a stale venv, not a code bug: `edfio` is declared in
  `requirements-runtime.txt`. Fixed 2026-12-07 with `uv pip install edfio`; a fresh venv needs `uv pip install -r requirements.txt`.
  A full run should now end with no known failures: read any failure as real.
- JS tests in a worktree: symlink the main checkout's `node_modules`, run `node_modules/.bin/vitest`, remove the link.
- Accessibility tests in a worktree need the same `node_modules` link (`axe-core`).
- `sed -i` is BSD sed here: `sed -i ''`.
