---
orphan: true
---

# PRISM Studio v1.26.3

## Before you update

- **Did you run anonymized recipe scoring?** Real participant IDs could stay in the project: in `*_scores.tsv` files of anonymized `flat` runs, in folder and file names of `prism` format runs, in `_anon` folders of failed runs, and in the DataLad history. New runs are clean; check earlier ones before you share a project.
- **Exported a LimeSurvey survey with negative answer codes** (e.g. -3 to 3)? The minus sign was lost, so -3 was read back as 3. Check data already converted and export the survey again before collecting more.
- **Opening a project changes `project.json`.** It is marked as a PRISM project, and every modality in use without a schema version is pinned to the latest one (also on the first `prism_tools.py --project` command). A DataLad project shows the file as modified until the next save.
- **A newer schema must be decided before you validate** (Studio, and `prism.py` in a terminal): choose Update or Keep. Scripts and the save check are not stopped.
- **Reversed items are read only from the recipe.** Run `prism_tools.py recipes migrate-reversed --templates <dir> --recipes <dir>` (add `--apply` to write) on your own templates and recipes. A template with flagged items and no recipe yet only gets a warning.
- **`participants convert` without a saved mapping keeps your column spelling** (`Age` stays `Age`; before it became `age`).

## Highlights

- **Close the rawdata** of a project when all data is in; writing commands and pages are then blocked until you reopen it.
- **Code maps for every importer:** link the codes people typed to participant numbers. Code maps are never exported or committed.
- **Score or export only some subjects** by any participant column: pick groups (`education=1,2,3`) or compare numbers (`"age<20"`), also in Studio.
- **Copied data is recognised:** tables imported twice and subjects whose answers copy another subject are reported.
- **LimeSurvey:** conditional questions survive export and import, and sociodemographic codes and column names come back as in the template.
- **SPSS exports** declare the missing sentinel as missing and show whole numbers without decimals.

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
