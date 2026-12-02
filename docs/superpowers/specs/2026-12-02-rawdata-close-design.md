# Closing the rawdata of a project (design)

Status: draft, 2026-12-02. Not implemented.

## Why

PRISM manages rawdata first. With Worldline (DataLad server sync) a project has two phases:

1. **Rawdata open**: data is added or changed, pulled and pushed.
2. **Rawdata closed**: all data is in; the work happens in derivatives, WITH the rawdata, which no longer changes.

There must be one explicit moment, "close", that ends phase 1, records what the study needs to
report about its sample, and tells Worldline to treat rawdata as read-only.

## Who does what

| Part | Owner |
|---|---|
| Rule, gate, marker, methods summary | PRISM `src/` (one function) |
| Command | `prism_tools rawdata close` / `reopen` / `methods` |
| Button | Studio, triggers that command (no logic of its own) |
| State | `project.json` (travels with the dataset) |
| Read-only rawdata, tag, sync, push guard | Worldline, reads the marker |

Studio and the CLI have no push path (see CLAUDE.md); closing never pushes. A parity test
(`tests/test_cli_studio_parity.py`) proves Studio and the CLI write the same files.

## The marker in project.json

```json
"RawData": {
  "Status": "closed",
  "Version": 1,
  "ClosedAt": "2026-12-02T10:15:00Z",
  "PrismVersion": "1.27.0",
  "Exclusions": [
    {"Participant": "sub-012", "Session": "1", "Category": "participant_withdrew", "Reason": "Withdrew after session 1"}
  ],
  "Deviations": "Scanner upgrade between sub-020 and sub-021.",
  "ReopenLog": []
}
```

- `Status`: `open` (also: key absent) or `closed`. Worldline acts on this one value.
- `Version`: starts at 1, incremented on every reopen. Derivatives can record which rawdata version they used.
- `Exclusions` and `Deviations`: both required to be declared, see below. `Deviations` is free text (`""` = none).
- `ReopenLog`: one entry per reopen (`At`, `Reason`, `FromVersion`).
- The schema addition goes into `app/schemas/stable/project.schema.json` (not vendored).

## Required information (the forcing part)

Closing is refused until each item below is answered. **An explicit "none" is a valid answer; silence is not.**

1. **Missing data and dropouts are declared, once, in Missing Files.** (Revised: they are no longer typed into the
   Rawdata card; the project page's Missing Files table, `MissingData.MissingFiles`, is the one place.)
   - Missing Files has entries, **or** "nothing is missing" is stated. CLI: `--no-missing-data`; Studio: a checkbox.
     Both at once is refused.
   - An entry (`subject | session | modality | reason | detail`) needs a subject and a reason. The reasons include
     `participant_withdrew`, `excluded_criteria` and `excluded_quality`, which take a participant out of the sample.
   - A subject that is not in the dataset (a dropout may have no data) is a warning, not an error.
   - At close the entries are copied into `RawData.Exclusions` (`Participant`, `Session`, `Modality`, `Category` =
     the reason code, `Reason` = the detail), so derivatives get a list that no longer changes.
   - Excluding is metadata only: the participant's rawdata stays untouched. Derivatives read `Exclusions`.
2. **The validator has no errors.** Warnings are listed and need confirmation (`--yes`).
3. **Deviations are declared.** The key `RawData.Deviations` must exist: a text (scanner change, protocol
   change, interrupted sessions, ...) or the empty string for "no deviations". CLI: `--deviations TEXT` or
   `--no-deviations`; Studio: a field plus a checkbox.
4. **The required project metadata is complete** (the same Required tier the project page shows).
5. **At least one participant with data exists.**

## Generated methods summary

`close` writes `code/methods.md` (plain git); `prism_tools rawdata methods` regenerates it at any time.
Built only from the data and the run's `Specification` (`current_specification()`), so every modality is treated
equally:

- number of participants and sessions (session labels as the exact strings found);
- files and participants per modality;
- instruments used, with template ID and version;
- the exclusions as entered, and the number of participants remaining after them;
- PRISM and specification versions.

Nothing in it is typed by the user. It is overwritten on regeneration, so it carries a "generated, do not edit" line.

## Commands

```
prism_tools rawdata close  [--no-missing-data] [--deviations TEXT | --no-deviations] [--yes]
prism_tools rawdata reopen --reason TEXT
prism_tools rawdata methods
```

- `close` is idempotent on a closed project (reports "already closed", writes nothing).
- `reopen` is optional to use but always available; it sets `Status: open`, increments `Version`, appends to `ReopenLog`.
- Rawdata-writing commands (importers, file management, rewrites) refuse on `Status: closed` and say which
  command reopens it. The guard is one function in `src/`, called by every writer; it is listed in a test like
  `tests/test_importers_use_session_policy.py` so a new writer cannot forget it.
- Same messages and defaults in Studio and the CLI (a difference is a bug).

## Studio

- A "Close rawdata" card on the project page: the number of Missing Files entries (with Refresh), a "nothing is
  missing" checkbox, a deviations field, the gate result, the Close button. It does not repeat the Missing Files table.
- Closed: badge "Rawdata closed (v1)", import and edit pages disabled, a Reopen button with a reason field.
- Only UI state lives in the page; the gate and the write are the CLI function.

## Worldline (contract, not built here)

Reads `RawData.Status` from `project.json`. `closed`: set rawdata read-only, create a tag (e.g. `rawdata-v<Version>`),
offer only the derivatives workflow. `open`: the rawdata edit, pull, push workflow. The sourcedata push guard stays there.

## Out of scope

Per-session or per-participant closing; expected-sample-size targets; locking in PRISM itself beyond the refusal guard.

## Tests (TDD)

- Gate: each required item missing refuses with its own message; `--no-missing-data` passes item 1; `--no-deviations` passes item 3; an entry without subject or reason is refused.
- Marker round trip; `reopen` increments `Version` and logs.
- Writers refuse when closed (one test per writer family, plus the "every writer is listed" test).
- Methods summary: counts per modality for a fixture project with two modalities, and with a local modality from `code/specification/`.
- Parity: CLI and Studio close identical project copies and write identical `project.json` and `methods.md`.
