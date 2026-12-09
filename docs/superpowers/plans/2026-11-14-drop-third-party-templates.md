# Studio drops the third-party templates: plan (Task 8)

> Status: draft for the user's review. Nothing is removed until it is approved. Facts and file:line references:
> `docs/handouts/task8-inventory.md` (untracked working document). Decision basis:
> `docs/superpowers/specs/2026-11-14-template-licensing-decision.md`.

**Goal:** Studio ships only templates PRISM is sure it may redistribute (the vendored DASS and DASS-21, plus
demonstration templates of our own). The other 101 survey templates, the four held recipes and the third-party
citation index leave the repository tip; a verified copy stays in `/Volumes/Evo/work/prism-local-library/official`,
read through the `globalLibraryRoot` setting.

**Execution:** subagent-driven, every subagent and every check on Sonnet 5.5, TDD, one pull request per step,
`ponytail:ponytail-audit` before each merge. Small steps; the repository stays green after every merge.

## Facts that shape the plan

- `globalLibraryRoot` replaces the default `official/` (it does not merge); it expects `<root>/library/survey` and
  `<root>/recipe/survey`. The local folder has that shape (105 templates, 104 recipes). `personalLibraryPath` merges.
- The 100 vendored recipes stay (the sync owns them); recipes run without a template, only the item-ID check is skipped,
  and the recipe builder cannot save without its template.
- `term-ids.txt` (1,478 released IDs) is frozen and vendored. After removal the registry built from the shipped
  templates no longer contains about 1,400 of them, so `terms freeze` and `tests/test_survey_terms.py` fail. This
  needs a policy (decision B).
- 59 test files import the GAD-7 fixture from `tests/template_fixtures.py`; about 61 test files use a specific
  third-party template; 6 to 8 tests count the library; `src/validation_matrix.py:21` hard-codes `survey-brs.json`.
- The workshop, the beginner tutorials, four GAD-7 screenshots, the README, NOTICE, `paper/paper.md:96` ("103") and
  `ROADMAP.md:173` ("104") are built on or name removed instruments.
- Git history cannot be cleaned without a force-push and a history rewrite; clones, tags and release archives keep the
  files. The removal changes the tip only. (A rewrite is not proposed.)

## Decisions needed from the user

- **A. Where do our demonstration templates live?** Recommended: in prism-specification (`library/survey/`), so
  they are vendored, released with the IDs, and every consumer has the same demos. Alternative: Studio only
  (allowed by the lock check's shared folders), faster, but a second home for templates.
- **B. Frozen IDs of removed templates.** Recommended: keep `term-ids.txt` untouched (IDs are never deleted), and
  make the freeze check compare against the registry of the library root that is configured (full library locally and
  in the nightly run via the local folder; where templates are absent, the check reports "template not shipped" and
  does not fail). Alternative: retire the IDs with a recorded reason (breaks the freeze rule, not recommended).
- **C. Demo content.** Recommended: a made-up `survey-demo` (about 8 items, one reverse item, one subscale, a recipe)
  written by us from scratch, plus keeping `survey-mood` and `survey-wellcheck` from `examples/excel_template/`.
  `survey-wellbeing-multi` is not reused as a demo: its wording is not proven to be ours (it is one of the four held
  recipes).

## Steps

0. **No pull request: your own settings.** Point `globalLibraryRoot` at `/Volumes/Evo/work/prism-local-library/official`
   (you do it, or tell me to) and check that the library catalogue lists the 103 templates. Do this before step 5.
1. **Demo content** (prism-specification, if A is "spec"; otherwise Studio): `survey-demo` and `recipe-demo`, passing
   `check_library.py`, `check_mappings.py` and the validators; test: the recipe computes on sample data. Release via
   the usual tag, then sync into Studio (one more small sync PR).
2. **Fixtures first, library untouched:** repoint `tests/template_fixtures.py::GAD7` to the demo, fix the other tests
   that name a third-party template (the 15 largest first), `src/validation_matrix.py` and
   `scripts/limesurvey_integration_manual_check.py` to the demo or DASS. All 101 templates are still present, so this
   PR is safe and reversible.
3. **Make the library-wide tests independent of its size, and implement decision B:** `test_official_survey_library_valid`,
   the categories and encoding tests, `test_survey_terms` counts; the freeze check as decided. The guard must stay
   effective where the full library exists.
4. **Docs and examples:** workshop and `TUTORIAL_BEGINNER_*` on the demo template, `PREPARATION.md`, GAD-7 CLI examples
   and the four screenshots (re-shot with the demo or DASS), settings page examples, README, NOTICE, `paper.md`,
   `ROADMAP.md`. Test: docs build with `-W`; a grep for removed instrument names finds nothing outside the changelog.
5. **The removal:** `git rm` the 101 templates, the four held recipes and `official/library/survey/index.json`
   (regenerate it for the shipped templates with `scripts/generate_instrument_registry.py`); update
   `official/library/NOTICE.md`. Test: full suite, `verify_repo.py` checks (library uniqueness, index freshness),
   `check_specification_lock.py`, and a sync dry run that must not bring the 101 back.
6. **A clear message when a template is missing** (optional): converter, recipe builder and template editor say "your
   library lives in `globalLibraryRoot` or `personalLibraryPath`"; the text comes from `src/` and is the same in the CLI.
7. **Release notes:** what was removed and why, how to keep your own library (`globalLibraryRoot` replaces the default;
   `personalLibraryPath` adds to it), and that the 100 shipped recipes need the user's own template for
   template-checked workflows. Then the docs task (README and ReadTheDocs of both repositories) closes the mission.

## Risks

- Step 5 changes what a fresh install contains: two real templates plus the demos. Mitigated by step 0, step 6 and the
  release notes.
- Weakening a freeze guard in step 3 is a real risk; decision B keeps it where the full library exists.
- Tests with hidden assumptions on GAD-7 item IDs (`GAD701`) will need individual fixes in step 2.

## Decisions (user, 2026-11-14)

- A: the demonstration templates live in prism-specification (`library/survey/`), vendored into Studio.
- B: `term-ids.txt` stays untouched; the freeze check compares against the configured library and reports "template not shipped" instead of failing.
- C: a made-up `survey-demo` (about 8 items, one reverse item, one subscale, a recipe) written from scratch; `survey-mood` and `survey-wellcheck` kept; `survey-wellbeing-multi` is not reused.
