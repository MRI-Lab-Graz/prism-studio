# Handoff to Worldline: the rawdata "close" marker

Merged into `main` of prism-studio in PR #343.
Design: `docs/superpowers/specs/2026-12-02-rawdata-close-design.md`.

## What PRISM now does

A PRISM project has two phases. While the rawdata is **open**, data is added or changed (and pulled and pushed by
Worldline). When all data is in, the user **closes** the rawdata. From then on only derivatives are worked on, WITH the
rawdata. PRISM records the decision in `project.json`; Worldline reads it and acts. PRISM never pushes, tags or locks files.

## The contract: `RawData` in `project.json`

```json
"RawData": {
  "Status": "closed",
  "Version": 1,
  "ClosedAt": "2026-12-02T10:15:00Z",
  "PrismVersion": "1.27.0",
  "Exclusions": [{"Participant": "sub-012", "Session": "1", "Category": "participant_withdrew", "Reason": "Withdrew after session 1"}],
  "Deviations": "Scanner upgrade between sub-020 and sub-021.",
  "ReopenLog": [{"At": "...", "Reason": "late participant", "FromVersion": 1}]
}
```

| Field | Worldline needs it for |
|---|---|
| `Status` `"closed"` | **The switch.** Make the rawdata read-only; offer only the derivatives workflow. |
| `Status` `"open"` or no `RawData` key | Rawdata edit, pull and push workflow, as before. |
| `Version` | Starts at 1, raised by every reopen. Suggested tag: `rawdata-v<Version>`, created when `Status` becomes `closed`. Derivatives should record the version they were built from. |
| `Exclusions` | A copy, taken at close, of the project page's **Missing Files** table: missing files and dropouts. Entry: `Participant`, optional `Session` (exact string, never normalized) and `Modality`, `Category` (the reason code), optional `Reason` (detail). A participant is out of the sample when an entry **without `Modality`** has `Category` `participant_withdrew`, `excluded_criteria` or `excluded_quality`; their files stay in the rawdata, derivatives must skip them. An entry with a `Modality` is about that one file only, and so are other categories (e.g. `motion_artifact`). |
| `Deviations`, `ClosedAt`, `ReopenLog` | Information for display and provenance. |

Rules for reading:
- A missing key, a missing `project.json` or an unreadable one all mean **open**. Only the exact value `"closed"` closes.
- `Status` goes `open` -> `closed` -> (`reopen`) `open` with `Version` + 1, then `closed` again keeping that version.
- The block is written by PRISM only; the schema (`app/schemas/stable/project.schema.json`, `RawData`) forbids other keys.
- Other `project.json` writers keep the block (tested for the study-metadata save, `modality-version pin` and
  `dataset cleanup-project-metadata`).

## How to read it without parsing project.json yourself

```
python prism_tools.py rawdata status --project <path> --json
```
prints `{closed, version, missing_files, exclusions, exclusion_lines, deviations, closed_at}`. Same function Studio uses. Exit code 0.

## How the user closes and reopens

- Studio: Projects page, card **Rawdata** (close, reopen). The converter, file-management and JSON-editor pages are
  greyed out while closed.
- CLI: `rawdata close | reopen | methods | status` (see `docs/CLI_REFERENCE.md`, "Close the rawdata").
- Closing is refused until the missing data and the deviations are *declared* (Missing Files has entries, or "nothing
  is missing" is stated; "none" is an answer), the validator reports no errors,
  the required project fields are filled and at least one participant has data. It also writes `code/methods.md`
  (generated, plain git).

## What PRISM enforces, and what it does not

- **CLI:** the 27 commands that change rawdata refuse on a closed project (exit code 2, message names `rawdata reopen`).
  The list is `RAWDATA_WRITERS` in `app/src/cli/dispatch.py`; a test fails when a new command is not classified.
- **Studio:** greys out the three writer pages, and refuses (HTTP 409, `code: "rawdata_closed"`) the 34 routes that run
  a writer command, so an old tab or a direct call cannot write either. The list is `RAWDATA_WRITER_ENDPOINTS` in
  `app/src/web/rawdata_lock.py`; a test derives it from `tests/route_cli_map.json` and fails when they differ.
  The target is every `project_path`, `dataset_path`, `path` or `file_path` the request names (a path inside a closed
  project counts), else the open project.
- **Not enforced anywhere:** a user who edits files by hand or with other tools, or a Studio route that names its
  target with a key other than the four above. A `project.json` that is unreadable at that moment (for example while
  Studio is saving it) counts as open. This is why the read-only flag on the files is still Worldline's job.

## What Worldline should build (suggestions, your call)

1. On pull/open of a project: read `RawData.Status`; `closed` -> files read-only, derivatives workflow only.
2. On the transition to `closed`: tag the commit `rawdata-v<Version>` and push the tag.
3. Guard against pushing rawdata changes while `closed` (next to the sourcedata guard). A reopen changes `Status`
   in `project.json`, so the push of that change is the legitimate way out.
4. Decide what happens when a pulled `project.json` says `closed` but local rawdata files differ (someone edited by hand).
5. Show `Exclusions` and `Version` somewhere visible; derivatives tooling should read `Exclusions`.

## Open questions for Worldline

- Read-only mechanism (file permissions, annex lock, both)? The text policy keeps `project.json` and TSV/JSON in plain git.
- Should a derivatives dataset store `RawData.Version` itself, and who writes it?
- `sourcedata/` is plain git (internal server only, see the DataLad policy in prism-studio CLAUDE.md): does closing apply to it?
  PRISM's CLI guard treats it as part of the project.

## Tests that pin the contract (prism-studio)

`tests/test_rawdata_state.py` (gate, marker, reopen), `tests/test_cli_rawdata.py`, `tests/test_rawdata_guard_cli.py`,
`tests/test_rawdata_api.py` (CLI and Studio write the same files), `tests/test_rawdata_lock_studio.py`,
`tests/test_rawdata_schema_and_save.py`, `app/static/js/modules/projects/rawdata-card.test.js`.
