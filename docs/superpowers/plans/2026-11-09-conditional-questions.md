# Conditional questions (LimeSurvey import/export) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A LimeSurvey "show only if" condition survives import and export as a PRISM `Relevance` (`THQ01 == 1`), and the sub-questions of a multiple-short-text question become items.

**Architecture:** One pure module translates a condition between LimeSurvey and PRISM terms. The importer calls it after all items exist; the exporter calls it with the codes it actually writes. CLI and Studio already call the importer/exporter, so they get it for free; a parity test proves it.

**Tech Stack:** Python, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-09-conditional-questions-design.md`

## Global Constraints

- The specification (`docs/specs/survey.md`, `app/schemas/**`) is vendored: do not edit it.
- `Relevance` grammar: comparisons `ITEM == VALUE` / `ITEM != VALUE`, joined by `and`, `or`, parentheses. `ITEM` is a PRISM item ID, `VALUE` a Levels key (or a plain literal when the item has no Levels).
- Session labels and answer codes are never normalized beyond what `_sanitize_answer_code` already does on export.
- Same function in CLI and Studio; no logic in `app/src/web/**`.
- Work in a worktree on a branch (`superpowers:using-git-worktrees`); TDD: every test below fails before its code exists.
- Dual-tree check: `src/converters/limesurvey.py` is physical in `src/`; `app/src/limesurvey_exporter.py` is physical in `app/src/`. New module goes in `src/` only. Confirm with `python3 -c "import src.survey_relevance as m; print(m.__file__)"`.

## Review Focus

- Condition on a checkbox/matrix row (`THQ05_SQ001.NAOK == "Y"`): the variable has a sub-question code; must map to that row's item.
- Both quote styles and unquoted numbers: `== 'A1'`, `== "A1"`, `== 1`.
- Export shortens answer codes (`n/a` to `na`, long codes to 5 characters): the compared value must use the same shortened code as the answer row.
- "Was answered" idiom `THQ01.NAOK != ""`: passes through as a plain literal, both ways.
- A condition naming an item that is not in the template (old raw `693582X59737X795583.NAOK`): reported, written as always shown, never copied.
- `&&` / `||` in LimeSurvey become `and` / `or` and come back as `&&` / `||`.

---

### Task 1: The translator

**Files:**
- Create: `src/survey_relevance.py`
- Test: `tests/test_survey_relevance.py`

**Interfaces:**
- Produces:
  - `from_limesurvey(expr: str, variables: dict[str, str], answer_codes: dict[str, dict[str, str]]) -> str | None`. `variables` maps every LimeSurvey variable name (`693582X59737X795583`, `THQ01`, `THQ05_SQ001`) to a PRISM item ID; `answer_codes` maps item ID to `{stored code: Levels key}`. Returns the PRISM condition, or `None` when `expr` is not made only of comparisons, `and/or/&&/||` and parentheses, or names an unknown variable.
  - `to_limesurvey(expr: str, ls_codes: dict[str, str], value_codes: dict[str, dict[str, str]]) -> str | None`. `ls_codes` maps item ID to the LimeSurvey code written in the survey; `value_codes` maps item ID to `{Levels key: written answer code}`. Output wraps as `((CODE.NAOK == "VAL"))`, with `&&`/`||`. `None` when an item is unknown.
- Both: a trailing/leading space, extra parentheses and `.NAOK` suffix are accepted on input; a value not found in the code map passes through unchanged.

- [ ] **Step 1: Write failing tests** in `tests/test_survey_relevance.py`: `test_import_names_item_and_level` (`((693582X59737X795583.NAOK == "A1"))` with `variables={"693582X59737X795583": "THQ01"}`, `answer_codes={"THQ01": {"A1": "1"}}` gives `THQ01 == 1`); `test_import_both_quotes_and_unquoted_number`; `test_import_and_or_symbols_become_words`; `test_import_row_variable` (`THQ05_SQ001`); `test_import_answered_idiom_passes_literal` (`THQ01.NAOK != ""` gives `THQ01 != ""`); `test_import_unknown_variable_is_none`; `test_import_function_call_is_none` (`count(THQ01.NAOK) > 1`); `test_export_uses_code_and_written_answer` (`THQ01 == 1`, `ls_codes={"THQ01": "THQ01"}`, `value_codes={"THQ01": {"1": "A1"}}` gives `((THQ01.NAOK == "A1"))`); `test_export_symbols`; `test_export_unknown_item_is_none`; `test_round_trip` (import then export with inverse maps gives an equal-meaning expression).
- [ ] **Step 2: Run** `pytest tests/test_survey_relevance.py -v`. Expected: FAIL, module not found.
- [ ] **Step 3: Implement** both functions in `src/survey_relevance.py`. Approach: one compiled regex for a comparison; replace each match through the maps; the remainder of the string, after removing matches, must be only `() &|` whitespace and `and`/`or`, else return `None`.
- [ ] **Step 4: Run** the test file. Expected: all PASS.
- [ ] **Step 5: Commit** `git add src/survey_relevance.py tests/test_survey_relevance.py && git commit -m "feat(survey): translate conditions between LimeSurvey and PRISM terms"`.

### Task 2: Import

**Files:**
- Modify: `src/survey_export_settings.py` (nothing expected; verify only), `src/limesurvey_attributes.py` (`LS_ROW_TYPES`), `src/converters/limesurvey.py` (`_row_items`, `_build_prism_template_from_parsed`, `_questionnaire_template`, `_build_questionnaires`)
- Test: `tests/test_limesurvey_conditions_import.py` (synthetic `.lss` built like `tests/test_limesurvey_row_types.py`: `_row`, `_sub` helpers)

**Interfaces:**
- Consumes: `from_limesurvey` (Task 1).
- Produces: `_build_prism_template_from_parsed(..., dropped_relevance: list[str] | None = None)`; when given, an entry `"<item>: condition <original> was not imported"` is appended per untranslatable condition. `_build_questionnaires` adds these to each questionnaire's `info["notes"]`.

- [ ] **Step 1: Write failing tests**: `test_multiple_short_texts_are_one_item_per_subquestion` (type `Q` with sub-questions `THQJ01`, `THQJ02` gives items `THQJ01`, `THQJ02` with DataType `string`); `test_follow_up_items_carry_the_condition` (survey with `THQ01` type L answers A1/A2 and `THQ01J` type Q with relevance `((SIDXGIDXQID.NAOK == "A1"))`: every item of THQ01J has `Relevance == "THQ01 == A1"`); `test_condition_uses_numbers_once_answer_codes_exist` (item has `LimeSurvey.answerCodes` `{"1":"A1"}` gives `THQ01 == 1`); `test_unknown_or_complex_condition_is_not_written_and_is_noted` (`count(...)` equation: no `Relevance` key, the note names the item and prints the equation); `test_no_condition_means_no_relevance_key`.
- [ ] **Step 2: Run** `pytest tests/test_limesurvey_conditions_import.py -v`. Expected: FAIL.
- [ ] **Step 3a: Implement** `Q` in `LS_ROW_TYPES`; in `_row_items`, type `Q` returns one item per sub-question, text item (`as_type("S")`), id hint and column suffix = sub-question code (same shape as the checkbox rows).
- [ ] **Step 3b: Implement** the translation at the end of `_build_prism_template_from_parsed`, before `strip_export_settings` runs: build `variables` from every question (`f"{sid}X{gid}X{qid}"`, its title, and, for row items, `title_SQcode` and `sidXgidXqid+SQcode`) to the item ID actually emitted, and `answer_codes` from each item's `LimeSurvey.answerCodes` inverted. Replace `ls_props["relevance"]` with the translation; delete it and append to `dropped_relevance` when the result is `None`. Pass the list from `_questionnaire_template` and merge into the notes in `_build_questionnaires`.
- [ ] **Step 4: Run** the new file plus `tests/test_limesurvey_row_types.py tests/test_limesurvey_import_notes.py tests/test_limesurvey_structure.py`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "feat(survey): import conditions as PRISM Relevance and sub-questions of multiple short texts"`.

### Task 3: Export

**Files:**
- Modify: `app/src/limesurvey_exporter.py` (`_build_relevance_equation` at ~494, the two answer-writing loops at ~1345 and ~1499, `code_map` at 953/1296/1387)
- Test: `tests/test_limesurvey_conditions_export.py`

**Interfaces:**
- Consumes: `to_limesurvey` (Task 1).
- Produces: `_answer_code_map(levels: dict) -> dict[str, str]` (Levels key to the code written, using `_sanitize_answer_code` in Levels order); both answer loops use it, so the written answer rows and the relevance share one implementation. `_build_relevance_equation(q_data, ls_codes, value_codes, unresolved: list[str]) -> str`: `Relevance` first, then `ConditionalDisplay.showWhen` (same translator), else `"1"`; an unresolvable condition appends `"<item>: <expr>"` to `unresolved` and returns `"1"`.

- [ ] **Step 1: Write failing tests**: `test_condition_is_written_with_codes_not_question_ids` (two-item template, export, parse the `.lss`: relevance of the second is `((THQ01.NAOK == "1"))` and the answer rows of THQ01 contain code `1`); `test_shortened_answer_code_is_used_in_condition` (Levels key `corrected_glasses`: both the answer row and the condition say `corgl`); `test_old_raw_reference_is_reported_and_always_shown` (`Relevance: "693582X59737X795583.NAOK == \"A1\""` gives relevance `1` and a message in the export report); `test_condition_on_matrix_row` ; `test_round_trip_import_export_import_keeps_relevance_and_item_count` (build `.lss` as in Task 2, import, export both ways `generate_lss` and `generate_lss_from_customization`, import again).
- [ ] **Step 2: Run** `pytest tests/test_limesurvey_conditions_export.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Record `ls_codes[item] = final_code` (matrix rows: `title_SQcode`, i.e. the `title[SQcode]` of `code_map` with `[`/`]` turned into `_`) and `value_codes[item] = _answer_code_map(levels)` where `code_map` is filled; call `_build_relevance_equation` with those. A referenced item written later than the condition is `unresolved` (LimeSurvey also forbids forward references). Surface `unresolved` through the export's existing warning/report channel used by `generate_lss*` (same text for CLI and Studio).
- [ ] **Step 4: Check** `src/converters/pavlovia.py` (has its own `Relevance` reader around line 53) still receives a usable string: run `pytest tests -k pavlovia -q`; change Pavlovia only if a test fails, and say so in the commit.
- [ ] **Step 5: Run** `pytest tests/test_limesurvey_*.py tests/test_survey_relevance.py -q`. Expected: PASS.
- [ ] **Step 6: Commit** `git commit -am "feat(survey): export Relevance with the codes written into the survey"`.

### Task 4: Parity, docs, verification

**Files:**
- Modify: `tests/test_cli_studio_parity.py` (one test), `docs/LIMESURVEY_INTEGRATION.md` (a section: how conditions and follow-up questions import/export, the not-imported note, re-import for old templates), `docs/CLI_STUDIO_DIVERGENCES.md` (only if an entry mentions this)
- Do not edit `docs/specs/**`.

- [ ] **Step 1: Write the failing parity test**: import the same synthetic `.lss` through the CLI command and Studio's adapter on identical copies; assert identical template files and identical messages (including the "condition ... was not imported" note).
- [ ] **Step 2: Run** it. Expected: PASS if both already share the importer (nothing to add); if FAIL, the difference is a bug in the adapter, delete the second implementation.
- [ ] **Step 3: Docs** section written.
- [ ] **Step 4: Verify** (`superpowers:verification-before-completion`): `pytest tests/test_survey_relevance.py tests/test_limesurvey_*.py tests/test_cli_studio_parity.py tests/test_no_compat_shims.py tests/test_repo_symlinks.py -q` and `python tests/verify_repo.py --check dual-tree-drift --no-fix`; then by hand, import `.claude/(Prä1)survey_archive_693582.lsa`, expect `THQ01J*` items with `Relevance: THQ01 == ...`, export it, import the result in LimeSurvey. Quote the results; name what was not run.
- [ ] **Step 5: Before merge** run `ponytail:ponytail-audit` and `/code-review` (CLAUDE.md), apply what is worth it, re-run the tests, then `superpowers:finishing-a-development-branch`.
