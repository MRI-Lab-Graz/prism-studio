---
orphan: true
---

# PRISM Studio v1.27.0

## Before you update

- **Update every computer that shares a project.** A project can now hold `TermsVersion` in `project.json`, and an
  older Studio reports an error on it. New projects get it with their first save.
- **Studio now checks for new specification releases** (at most once a day, before a validation) and downloads them
  from GitHub. A download never changes what a project uses. Set `PRISM_SPEC_AUTOFETCH=0` to switch the check off.

## Highlights

- **Your project keeps its versions** of the schemas and terms until you switch them, in the **Versions** section on
  the Project page or with `prism_tools.py modality-version set`.
- **No more stop before validating** when a newer version exists: you get one note.
- **Broken file references are reported:** a `bids::<path>` value in a table that points to nothing is a warning.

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
