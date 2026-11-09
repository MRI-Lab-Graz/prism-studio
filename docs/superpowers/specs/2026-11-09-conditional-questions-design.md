# Conditional questions in LimeSurvey import and export

Date: 2026-11-09. Status: approved, implemented on branch feat/conditional-questions.

## Why

A survey often asks "Did X happen? yes/no" and, only if yes, "How often? / At what age?". LimeSurvey stores the
second question with a *relevance equation*. Today:

- Import copies LimeSurvey's equation unchanged: `((693582X59737X795583.NAOK == "A1"))`. That names a question by its
  internal ID (`795583`) and an answer by its code (`A1`). In a PRISM template neither means anything.
- Import drops the sub-questions of a "multiple short texts" question (type `Q`): THQ01J keeps no "Wie oft?", "Alter",
  "Beschreiben Sie genauer".
- Export writes the same string back. LimeSurvey gives every imported question a new ID, so the reference points at
  nothing (red box in the Studio screenshot), and THQ01J becomes a long free text.

Test data: `.claude/(Prä1)survey_archive_693582.lsa` (original) and `.claude/survey_archive_939812.lsa` (our re-export).

## Decisions (agreed with the user)

1. **The specification does not change.** `Relevance` is already an optional string per item (`docs/specs/survey.md`).
   We only define what goes into it.
2. **A condition is written in PRISM terms**: `THQ01 == 1` = item code, operator, Levels key. Supported: `==`, `!=`,
   `and`, `or`, parentheses (my call: `and`/`or`, not `&&`/`||`). It names no question ID and no answer code, so it is
   independent of the survey tool.
3. **Sub-questions are separate items (option B).** One PRISM item is one data column. Each sub-question of a type `Q`
   question becomes its own text item. Items that came from one LimeSurvey question share the same `Relevance`, and
   that sharing is the "group".

## Behaviour

**Import** (`src/converters/limesurvey.py`, one new small module `src/survey_relevance.py`):
- Build a lookup from every LimeSurvey variable name to the PRISM item that was emitted for it: `SIDXGIDXQID`
  (+ sub-question code), and the title form `THQ01.NAOK` / `THQ01_SQ001.NAOK`.
- Translate the equation: variable to item code; the compared answer code to the Levels key via the referenced item's
  `LimeSurvey.answerCodes` (`A1` to `1`). Literal numbers and strings on items without answer codes stay as they are.
- Add `Q` to `LS_ROW_TYPES` so its sub-questions become items (same path as the matrix rows in `_row_items`).
- An equation the translator cannot express (functions, arithmetic, unknown variable) is not written. The import notes
  (`_import_notes`, shown by CLI and Studio alike) name the item and print the original equation. (My call; the
  alternative is to keep it verbatim in `LimeSurvey.relevance`. Say so if you prefer that.)

**Export** (`app/src/limesurvey_exporter.py`, replacing `_build_relevance_equation`):
- Translate back: item code to the LimeSurvey code the exporter gives that item, Levels key to the answer code the
  exporter writes for it. Result e.g. `((THQ01.NAOK == "A1"))`. Using the code, never a question ID, removes the
  stale-ID problem.
- `ConditionalDisplay.showWhen` is read through the same function (no second code path).
- A `Relevance` that names no item of the template (old imports such as `693582X59737X795583.NAOK`) is reported at
  export and written as "always shown"; it is not copied.

**CLI and Studio**: no new options. Both call the same functions; Studio shows the same import/export messages. A
parity test (`tests/test_cli_studio_parity.py` style) imports the .lsa through both and compares the files.

## Not in scope

- Conditions on whole groups (`grelevance`), calculated or function-based equations, `count()`.
- A grouped item with sub-fields (needs prism-specification first).
- Validator check that `Relevance` names an existing item (worth adding later).

## Tests (written first, each must fail before the code exists)

1. Unit: LimeSurvey equation to PRISM and back, including `!=`, `and`/`or`, answer-code mapping, unknown variable.
2. Import of the (Prä1) archive: THQ01J has three items, each `Relevance: "THQ01 == 1"`.
3. Round trip import to export to import gives the same `Relevance` and the same number of items.
4. Parity: CLI and Studio write identical templates and messages.
