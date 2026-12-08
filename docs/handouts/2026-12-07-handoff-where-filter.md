# Handoff 2026-12-07: `--where` subject filter and the `cohort` term

Worktree `.claude/worktrees/participant-where-filter`, branch `worktree-participant-where-filter`, one commit
(`e42e3187`) on top of `main` 5dac7aa7. Enter it with `EnterWorktree path=...`. Not merged, no PR yet.

## Why

A long-running project gets new students every year. Decision: do not use `ses-<year>` for that (a session is the same
person measured again; `sub-158` with only `ses-2027` would read as a drop-out of 2026 in every longitudinal tool).
Use a `cohort` column in `participants.tsv` instead and make the recipe output and the export selectable by it.

Decided with the user:
- The filter is generic: `--where column=value[,value]` on any participants.tsv column (agnostic rule), not a cohort
  feature.
- `cohort` also becomes a standard but optional term, **after** the filter (free string, never coerced to a number;
  one cohort per subject; distinct from `group` = condition and from `ses-`). It goes in prism-specification first
  (patch release, tag, then `scripts/sync_specification.py --tag <tag>`); it is vendored, never edit it here.
- "Project as template" copies the study design and column definitions (participants.json), not the values.

## Done (CLI, tested)

- `src/participant_filter.py`: `select_subjects(prism_root, where)` returns the `sub-<id>` set or None. Values of one
  term OR, terms AND, exact strings, errors name the available columns.
- `compute_survey_recipes(..., where=[...])` in `src/recipes_surveys.py` filters the TSV files next to `sessions`.
  A filter that matches nothing raises.
- `--where` (repeatable) on `recipes surveys` and `recipes biometrics` (`app/src/cli/parser.py`,
  `app/src/cli/commands/recipes.py`, `run_recipes_job(where=...)`).
- `tests/test_participant_filter.py`: 10 tests, red first. 233 tests green across that file, recipes, CLI and
  `test_cli_studio_parity.py`. The full suite was not run.

## Done 2026-12-08 (commit 0f1705c3, branch rebased on main b98f4d48, not pushed)

Studio trigger and parity test: `where_options()` (`src/participant_filter.py`), CLI `recipes where-options --prism`,
route `/api/recipes-where-options`, `where` in the run route and the logged command, Recipes page "Subjects" (two
pull-downs + chips, `modules/recipe-run/where-filter.js`; not `recipes/`, that folder name is gitignored).
Parity: `test_where_selects_the_same_subjects_in_the_cli_and_in_studio`. Not seen in a browser. Known limit: a value
containing `,` or `;` cannot be picked (the term syntax splits on them).

## To do, in this order

1. **`--boilerplate`** (methods text, `readme_generator.generate_methods_for_dataset`) still ignores `--where`;
   pass it through so the text describes the filtered subjects.
2. **Export**: same flag on `project_export.export_project`; resolve the set with `select_subjects` and pass the
   complement as the existing `exclude_subjects`. CLI flag, Studio trigger, parity test as above.
3. CHANGELOG (recipes part is in) entry and the docs page for recipes/export.
4. Before merging: `ponytail:ponytail-audit` and `/code-review` once on the branch, re-run tests, then
   `superpowers:finishing-a-development-branch`.
5. Then the `cohort` term in prism-specification (separate repo and PR), then a Studio PR with the new tag.

## Notes

- `compute_survey_recipes` is wrapped and supplies `stage_dir` itself; do not pass it in tests.
- `src/participant_filter.py` exists only under top-level `src/`; no `app/src/` copy, so no dual-tree drift.
- Subagents run on Sonnet 5.5 only (`claude-sonnet-5-5`), model set explicitly.
