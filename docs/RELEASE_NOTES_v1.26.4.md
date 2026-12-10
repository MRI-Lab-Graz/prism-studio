---
orphan: true
---

# PRISM Studio v1.26.4

## Before you update

- **Mapping files moved to `code/mapping/`.** A project with `code/session_map.json` or code maps directly in `code/` stops imports until you move them once: `prism_tools.py mapping migrate --project <project>` (`--dry-run` lists the files), or the button on the Projects page.
- **Run labels must be mapped.** In a PRISM project, a run label that is not in `code/mapping/runs.json` stops the import and names the command to run. Add entries with `prism_tools.py run-map set` or on the Projects page.
- **No more guessed runs.** A `_1`, `_2` suffix on biometrics columns is no longer read as a run, and the CSV converter no longer writes `run-1` on its own. Give a run column (`--run-column`) or `--run` (environment).
- **Physio output now keeps `run-<label>`.** Check earlier imports where one subject, session and task had several raw physio runs: they were all given the same file name.

## Highlights

- **Run map:** turn the run labels in your data (`vorher`) into the names written to the dataset (`run-pre`), for all sessions or one session, for survey, biometrics, biosample, environment and raw files.
- **Run-specific code maps:** for example `survey_ses-2_run-post_code_map.tsv` when participant codes differ in one run.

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
