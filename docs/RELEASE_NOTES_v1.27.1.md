---
orphan: true
---

# PRISM Studio v1.27.1

Fixes a validator error that rejected datasets with data, and changes how projects use terms.

## Before you update

- **Terms now follow the newest specification release.** New projects are no longer pinned. Projects that Studio
  1.27.0 created or opened keep their pin; to follow the newest terms again, choose "not pinned" for Terms in the
  **Versions** section on the Project page, or run `prism_tools.py modality-version set <project> terms latest`.
- **Update every computer that shares a project.** Studio 1.27.0 pins the terms of a project it opens.

## Fixed

- **"No subjects found" for datasets that have data.** Studies without session folders that only hold `anat/`,
  `beh/` or other data the BIDS validator checks, studies with only `pet/`, `meg/`, `perf/`, ... and DataLad
  datasets whose files have not been downloaded are accepted now. Misplaced files and empty subject folders are
  still reported.

## New

- 15 biometrics terms for leg length and the Y-Balance test (specification v1.5.32).

## You may see new warnings

In studies without session folders, `anat/`, `beh/`, `dwi/`, `fmap/` and `eeg/` files are now counted. Consistency
warnings (for example "Missing task") can therefore appear, as in studies with sessions.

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
