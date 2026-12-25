---
orphan: true
---

# PRISM Studio v1.27.2

Closes gaps through which exports could reveal participants, and stops imports that lost or mixed up answers without
saying so. **Please update, and check the data described below.**

## Check what you already have

- **Exports you have shared.** Folder and Git LFS exports kept the real participant IDs and question texts, although
  Studio showed both protections as on. ANC packages and `anonymize` output did too in part, and could contain the key
  that links pseudonyms to real IDs. If such a folder has left your lab, replace it with a new export.
- **CSV files with a separator at the end of each line.** The answers to the first question became the participant IDs.
  Look for unexpected `sub-` folders.
- **CSV files with participant IDs written as `1.0`.** They were imported as `sub-10`, which can put one person's answers
  on another.
- **`participants.tsv`.** Older imports could take over birth dates and IP addresses.
- **Data imported with `survey convert` on the command line, without `--session`.** Only one session was imported.

## Changes that can stop a script

- `export project`, `folder` and `git-lfs` leave out `code/` and `derivatives/`; add `--include-code` /
  `--include-derivatives`.
- `export folder`, `git-lfs` and `anc` replace participant IDs, mask question texts, and stop on validation errors. See
  `--no-anonymize`, `--no-mask-questions` and `--validation-mode`.
- `recipes surveys` and `recipes biometrics` stop when results already exist; add `--force`.
- The openMINDS export is gone. Use [bids2openminds](https://github.com/openMetadataInitiative/bids2openminds).
- `python -m src.converters.anc_export` is gone. Use `prism_tools.py export anc`.

## New

- **Export for ANC** is available on the Share & Archive page again. It validates and anonymizes first, and warns about
  scans that are not defaced.
- The validator takes declared dropouts and missing data into account and no longer reports them as missing.
- `.bval` and `.bvec` files stay in Git, so gradient tables can be read in every DataLad clone.

## Fixed

- Imports and scoring no longer drop columns, rows or questionnaires without a message.
- Exports no longer include files from outside the project, and can no longer be written into the project itself.
- Create Project keeps the Dataset Name you enter.
- Scales that are labelled only at their ends are no longer reported as incomplete.

See `CHANGELOG.md` for the full list of changes.

## Downloads

- Windows: `prism-studio-Windows.zip`
- macOS (Apple Silicon): `prism-studio-macOS-AppleSilicon.zip`
- Linux: `prism-studio-Linux.zip`

## macOS First Launch

If macOS blocks the app on first launch, open the extracted release folder and double-click:

`Prism Studio Installer.app`

If App Translocation prevents auto-detection, the installer asks you to select `PrismStudio.app` once.

Fallback:

`Open Prism Studio.command`
