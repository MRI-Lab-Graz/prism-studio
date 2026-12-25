# Share / Export

Share & Archive is where a project leaves Studio — as an anonymized ZIP, a plain
folder copy, or an ANC upload package. It's distinct from
scored derivatives, which stay inside the project (see
[Recipe Builder](recipe_builder.md)).

![PRISM Studio Share & Archive screen](../_static/screenshots/prism-studio-export.png)

## Standard Export & Save

The main export path. Produces a ZIP written to a folder you choose (defaults to the
project's parent folder).

**Anonymization** (accordion, on by default where noted):
- **Randomize Participant IDs** (on by default) — e.g. `sub-001 → sub-R7X2K9`. The
  mapping is written to `code/anonymization_map.json` inside the *source* project —
  it is never included in the exported ZIP. Recipe outputs (SPSS etc.) use the same
  file, so a participant has one pseudonym everywhere.
- **Mask Copyrighted Question Text** (on by default)
- **Scrub sensitive fields from MRI JSON sidecars** — with tag-group checkboxes
  (scanner/site, timestamps, personnel, patient/subject, UIDs, protocol/comments,
  geometry, private patterns), or a single "scrub all known sensitive MRI tags"
  shortcut.
- Optional BIDS `phenotype/` bridge export (lossy compatibility export only).
- Optional anatomical MRI defacing (`pydeface`) — applied to the exported copy only,
  never to your source project.

**Export Content & Filters** — include/exclude `derivatives/`, `sourcedata/`,
`code/`, `analysis/`, plus per-subject/session/modality checklists.

**Repository mode** (for DataLad projects): `datalad_free` (default — strips
`.git`/`.datalad`), `datalad_preserving`, or `git_lfs`.

**Validation mode** — PRISM+BIDS / PRISM only / BIDS only / none. Export is blocked if
validation errors are found under the selected mode.

**Survey dates are never shipped.** The `SurveyStartDate` column (and its sidecar
entry) and the import ledger `code/survey_imports.json` (response dates, LimeSurvey
tokens) are removed from every shared copy, because dates identify people. Your source
project keeps them.

## Upload-Ready ZIP

Same export pipeline, with a preset that strips `code/`, `derivatives/`, `analysis/`,
and DataLad traces — for sending a dataset to a collaborator or reviewer who only
needs the raw project.

## Folder Export

Writes a plain, DataLad-free folder copy instead of a ZIP. For DataLad projects, annex
content is materialized into a temporary clone first so the copy contains real files,
not symlinks. Anonymization, question masking and the validation mode apply as in the
Standard Export. The Git LFS export works the same way.

An anonymized export lists files that may still name a participant (for example an ID
written without `sub-` in a script). Check them before you share the export.

## Template Export

Writes `<project>_template_export.zip` — keeps project metadata/structure but drops
all participant-specific content. Use this to turn a project into a reusable starting
template for a new study.

## ANC (Austrian NeuroCloud) Export

**Export for ANC** (command line: `export anc --project /path/to/project`) writes `<project>_anc_export/` next to the
project, with a generated `README.md`, `.bids-validator-config.json` and `CITATION.cff`. Upload the dataset at the ANC
portal (`upload.anc.plus.ac.at`), which the section links to. Two options in the section: Git LFS
(`--convert-to-git-lfs`) and CI example files (`--include-ci-examples`).

Participant IDs are randomized and question texts masked, as in the other exports, and `sourcedata/` is left out. Clear
the check boxes above (`--no-anonymize`, `--no-mask-questions`) to keep the real IDs with `sourcedata/`, or the texts.
The result lists files to check by hand. Each run writes to a new folder. The validation mode applies
(`--validation-mode`): errors stop the export. MRI sidecar scrubbing applies too
(`--scrub-mri-json`, `--scrub-group`). The output folder and the content filters do not. Scans are not defaced: the
result warns about scans that still need it. In a DataLad project, get all files first
(`datalad get -r .`).

## Back up to a server (rsync)

Accordion section on the same page: copy the project to an SSH server or a local or mounted drive as a plain
backup. Each sync is additive: local files are kept, and files already copied are not deleted from the
destination. `sourcedata/` is part of the copy, so use the internal lab server only, never a public host.

Snapshots are on the [DataLad page](datalad.md); sending them to the lab's DataLad server is done in
[Worldline Desktop](https://worldline-desktop.readthedocs.io/en/latest/install.html).

## CLI equivalents

```bash
python prism_tools.py export project --project /path/to/project --include-derivatives
python prism_tools.py export folder --project /path/to/project --output-folder /path/to/out
python prism_tools.py anonymize --dataset /path/to/project --output /path/to/out --random --mask-questions
python prism_tools.py template-export --project /path/to/project --output /path/to/out.zip
python prism_tools.py recipes surveys --prism /path/to/project --format flat
```

`export anc` runs the ANC export. `code/`, `derivatives/`, `sourcedata/` and `analysis/`
are left out unless you add the `--include-...` flag, as with the check boxes in Studio.

## Common failures

- **Export blocked by validation errors** — fix them or relax the validation mode,
  understanding that relaxing it may ship a non-compliant dataset.
- **Anonymization map missing after export** — check `code/anonymization_map.json`
  in the *source* project, not inside the exported ZIP; it's deliberately excluded
  from the export itself.

## What's next

- [Recipe Builder](recipe_builder.md) for scored derivatives that live inside the
  project rather than being exported
- [Projects](projects.md)
