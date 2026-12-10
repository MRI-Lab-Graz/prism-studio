# Run map and the `code/mapping/` folder (design)

Handoff: `docs/handouts/2026-12-09-handoff-run-labels.md`. Decided with the user 2026-12-09.

## Intent

A study names its sessions and runs itself (`eins`, `vorher`), the dataset writes other labels (`ses-1`, `run-pre`),
and participant codes can change between sessions and runs. The user states both sides explicitly, for all three
levels; PRISM never guesses.

| Level | Source -> written | Today |
|---|---|---|
| Participant | `fbekw` -> `sub-001` | code maps (`code/<modality>[_task-X][_ses-Y]_code_map.tsv`) |
| Session | `eins` -> `1` | `code/session_map.json` |
| Run | `vorher` -> `pre` | none; every importer guesses on its own |

## Goals

- One run rule for every modality: survey, biometrics, biosample, environment, physio/raw batch, Renamer into a
  project. Environment and raw physio get a new `--run` input.
- Written run label is any alphanumeric label (`run-pre`), no integer-only rule, exact strings, never normalized
  (same as sessions).
- A `run-` scope in code-map file names; the run map can be scoped to a written session.
- Remove the guesses: biometrics `_\d+` suffix heuristic, `csv.py` default `run-1`, survey integer runs.
- All mapping files live in `code/mapping/`.

## Non-goals

- The participants import reading code maps (separate gap, own piece of work).
- Item aliases for non-survey modalities.
- An `acq-` or other entity map (the core is generic; no second use now).
- `src/run_renumberer.py` (file management, unchanged).

## Constraints

- THE RULE: logic once in `src/`, CLI commands, Studio only triggers; parity test proves same files.
- Vendored spec: `run-<index>` in `modality_contribution.py` text comes from prism-specification; change it there
  first (`run-<label>`), tag, sync. Studio PR follows with the new tag.
- Sessions are never normalized; `StudyDesign.Timepoints = single` rule stays in `session_map.py`.
- Code maps stay out of exports and git (`is_code_map`, ignore rule); the new folder must keep that.
- No fallbacks: importers read `code/mapping/` only; old projects are moved by a migration command.

## Design

Layout (flat, decided):

```
code/mapping/
  sessions.json                  {"eins": "1", "zwei": "2"}
  runs.json                      {"*": {"vorher": "pre"}, "ses-2": {"v2": "pre"}}
  survey_code_map.tsv            general
  survey_ses-2_code_map.tsv      one session
  survey_task-ads_ses-2_run-post_code_map.tsv
```

- `src/label_map.py`: entity-agnostic core (exact-string JSON map: load, save, set, remove, unmapped, apply,
  optional scope). `session_map.py` keeps its project rules and calls it; `run_map.py` is thin on top
  (`run_target(project, label, written_session)`; empty label -> no run entity; unmapped label stops the import).
- Run lookup: `ses-<written>` entry, then `*`, else unmapped. Two source labels resolving to one written run in one
  session stop the import. A scope adds and overrides; it does not remove `*` entries.
- Code maps: file name `<modality>[_task-X][_ses-Y][_run-Z]_code_map.tsv`, labels are the written ones. Most
  specific file wins, equal-level conflicts stop the import (existing rule, extended by one scope).
- Order in an importer: session -> run -> participant code lookup.
- CLI: `prism run-map set|remove|show [--session S] src=target ...`; `--run` on environment and raw batch;
  `--run-column` documented; `prism mapping migrate` moves old files and reports what it moved.
- Studio: run map next to the session map on the project page (thin trigger only).
- Importer test like `tests/test_importers_use_session_policy.py`: every importer goes through `run_target` or is
  listed with a reason.

## Approaches considered

- A. Copy `session_map.py` for runs: smallest diff, two copies of the same logic. Rejected.
- B. Extract a generic core, use it twice: chosen.
- C. One `label_maps.json` for sessions and runs: needs migration of `session_map.json` for no gain. Rejected.
- Layout A (flat, scope in file name) chosen over one folder per session: matches today's code maps.

## Left to the builder

Names of the CLI subcommands and messages (follow session-map wording); exact migration report text; Studio widget
(reuse the session-map one).
