# Run labels: one rule for every modality (handoff)

**Status 2026-12-10: done, released in v1.26.4** (run map, `run-` scope in code maps, importers moved onto one rule,
guesses removed). The text below is the state before that work. Still open from it: only the related gap at the end of
the audit, column aliases ("item map") for modalities other than surveys.

Found 2026-12-09 while asking how participant codes and runs are mapped. Nothing is built yet. Start a fresh chat,
begin with `superpowers:brainstorming`, then plan, then TDD. Every importer decides run labels on its own, and the
participant code maps know nothing about runs.

## What the user wants

Run separation for **all modalities**, including the mapping layer (code maps). A participant's code can change
between sessions; the same need exists between runs.

## What exists (audit 2026-12-09, read from code, not run)

| Importer | Run source | Treatment |
|---|---|---|
| Survey (`app/src/converters/survey*.py`) | `--run-column` (`app/src/cli/parser.py:1160`), auto-detect `run`/`run_id`/`run_number`/`run_nr` (`survey_participants_logic.py:395`), column suffix `{item}_run-NN` (`survey_processing.py:552 _parse_run_from_column`) | **integer**: `int(m.group(2))` |
| Biometrics (`src/converters/excel_to_biometrics.py:555-566`) | optional `run`/`repeat` column; heuristic on variable-name suffix `_(\d+)$` | lowercased, spaces stripped, `run-` prefixed; the suffix heuristic is a guess |
| Biosample (`src/biosample_import.py:22`) | run column | digits only, "kept as written" (`01` stays `01`): the only exact-string importer |
| Environment (`src/environment_conversion.py`) | none found | not supported |
| Physio / raw batch (`src/batch_convert.py`) | none found | a run survives only if the file name already carries `run-` |
| Participants | none | does not read code maps either |
| `app/src/converters/csv.py:308` | `run` column, `run_override`, default `"run-1"` | invented default |
| Code maps (`src/code_maps.py`, `docs/CODE_MAPS.md`) | none | scopes are `task-` and `ses-` only |

Related and fine: `src/run_renumberer.py` closes gaps in `run-XX` after deletes (file management, not import).
Recipes read the run from the path (`_infer_run_from_path`).

## Open decisions (ask the user, do not default)

1. **Exact string or integer?** Sessions are free-form strings (CLAUDE.md, never normalized). Survey makes runs
   integers, biometrics prefixes free text, biosample keeps digits as written. Recommendation: exact strings,
   same as sessions, and a migration note for survey's integer runs. BIDS only allows `run-<index>`; check what
   the validator accepts before deciding (`prism_template_validation.py:82` has `run-<label>`).
2. **Run map or not?** A `code/run_map.json` like `session_map.json` (`src/session_map.py`), or exact labels and
   no map. Recommendation: no map unless a user has a case where source labels must differ from the written ones.
3. **Code-map scope.** Add a `run-` scope to the file names (`survey_task-ads_ses-2_run-2_code_map.tsv`), after
   `ses-` in the name, same precedence rule (most specific wins, equal-level conflict stops the import). Which
   modalities carry a run at import time (see the table) decides how far this reaches.
4. **Guesses to remove:** biometrics `_\d+` suffix heuristic, `csv.py` default `run-1`. They break "no defaults in
   conversion".

## Rules that apply (CLAUDE.md)

- THE RULE: logic once in `src/` (a shared run resolver, like `src/session_map.py` `session_target`), exposed as
  CLI flags; Studio only triggers. Same flags and defaults in both.
- Be agnostic: one mechanism for every modality, no per-importer special case.
- `tests/test_cli_studio_parity.py` must prove the same files; `tests/test_importers_use_session_policy.py` is the
  model for a test that every importer goes through the run rule or is listed with a reason.
- TDD: failing test first. `docs/CLI_STUDIO_DIVERGENCES.md`: remove entries, never add.
- Document in `docs/CODE_MAPS.md` and `docs/CLI_REFERENCE.md` (`--run-column` is not documented there today, though
  `survey convert` has it).

## Related gap: item aliases are survey-only

The item map (`survey item-map`, `code/item_maps/<task>.json`) maps data columns such as `PA_01` to template
items such as `PANAS01`. Biometrics only has `alias_of` in its Excel template. Decide whether other modalities
need the same map; it is a separate piece of work.

## To verify first

- Does `PA_01_run-02` go through the item map (`survey_column_mapping.py:98` says it tolerates a run suffix)? Test
  it before designing.
- Which importers can know a run at import time: survey (column or suffix), biometrics (column), biosample (column);
  environment and raw physio would need a new input.

## Suggested order

1. Brainstorm the four decisions with the user. 2. Plan (`superpowers:writing-plans`). 3. Shared run resolver +
tests. 4. `run-` scope in code maps (all modalities). 5. Move each importer onto the resolver. 6. CLI flags + docs
+ parity test. One review and one audit on the finished branch.
