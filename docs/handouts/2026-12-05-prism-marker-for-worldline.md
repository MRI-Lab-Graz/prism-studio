# Handoff to Worldline: is a folder a PRISM project, a BIDS dataset or neither?

Design: `docs/superpowers/specs/2026-12-05-prism-project-marker-design.md`.

## The marker

```json
"PRISM": { "Version": "1.27.0" }
```

in `project.json`. `Version` is the PRISM version that added it; it is never updated.

## What Worldline reads, in this order

| Found in the folder | Result |
|---|---|
| `project.json` with `PRISM.Version` | PRISM, certain |
| No marker; `project.json` with `TaskDefinitions` and `dataset_description.json` with `BIDSVersion` | PRISM, older project |
| `dataset_description.json` with `BIDSVersion` | BIDS |
| Anything else (including unreadable files) | Ordinary folder |

Do not require the fields of the project schema: projects written before 2026-12-06 (the schema was corrected then) do not satisfy it. Only `TaskDefinitions` is required now.

## When it appears

New projects have it. PRISM Studio adds it to recent projects at start-up and to each opened project;
`python prism_tools.py project mark --project <path>` (or `--recent`) does the same. In a DataLad project
`project.json` then shows as modified until the next save. A read-only `project.json` is left alone.
