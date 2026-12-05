# Design: a marker that says "this is a PRISM project" (2026-12-05)

## Why

Worldline must know whether a folder is a PRISM project, a BIDS dataset or an ordinary folder. Today it can only
guess: a newly created `project.json` records no PRISM version and does not satisfy the project schema (no
`Metadata`, no `Sessions`, and keys the schema forbids).

## Approaches

- **Explicit marker in `project.json` (chosen).** A statement by PRISM; stays valid when study metadata changes.
- Guess from existing fields. No change in PRISM, but any change to those fields can silently break it.
- Strict schema validation. The schema would have to be fixed first; older or incomplete projects would be lost.

## The marker

```json
"PRISM": { "Version": "1.27.0" }
```

`Version` is the PRISM version that **added** the marker. It is written once and never updated, so opening a project
with a newer PRISM does not change files.

## Who writes it

One function in `src/`, used by everything below.

1. **Project creation** (new project, and PRISM set up on an existing BIDS dataset).
2. **Old projects, Studio start-up:** every project in the recent-projects list that is reachable.
3. **Old projects, opening in Studio:** covers projects that are not in that list.
4. **CLI:** `prism_tools.py project mark --project <path>` for one project, `project mark --recent` for the list.
   Studio start-up and project opening only call the same function.

An old project gets the marker only if **both** hold:
- `project.json` is a readable JSON object with `TaskDefinitions`, and
- `dataset_description.json` has a non-empty `BIDSVersion`.

Anything else is left untouched. A BIDS dataset or a foreign `project.json` is never turned into a PRISM project.

Rules:
- Only the `PRISM` key is added; all other content stays. An existing marker is never rewritten.
- A closed rawdata project is marked too: the marker is not rawdata.
- A missing drive, a read-only file or invalid JSON never stops start-up or opening. The project is skipped with one
  line in the log (the CLI command reports it and exits non-zero for `--project`).
- Start-up does not wait for it (slow network drives).
- No commit is made. In a DataLad project `project.json` shows as changed until the next save.
- Every other writer of `project.json` must keep the block.

## What Worldline reads, in this order

| Found in the folder | Result |
|---|---|
| `project.json` with `PRISM.Version` | PRISM, certain |
| No marker; `project.json` with `TaskDefinitions` and `dataset_description.json` with `BIDSVersion` | PRISM, older project |
| `dataset_description.json` with `BIDSVersion` | BIDS |
| Anything else (including unreadable files) | Ordinary folder |

## Changes in this repo

- The shared function, the `project mark` command, the calls at creation, start-up and opening.
- `PRISM` block in `app/schemas/stable/project.schema.json`; `docs/specs/project.md` and `docs/CLI_REFERENCE.md`.
- A handoff note for Worldline with the table above.
- Tests first: creation writes it; the eligibility rule (including the "leave untouched" cases); never rewritten;
  other writers keep it; skipped projects do not break start-up; CLI and Studio write the same file.

## Not part of this

- Fixing the other mismatches between the project schema and what PRISM writes (separate bug).
- Changes in Worldline.
- A command that classifies folders. Worldline reads the files itself and does not need PRISM installed.
