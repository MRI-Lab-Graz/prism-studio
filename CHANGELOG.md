# Changelog

All notable changes to the PRISM project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- **WCAG enhanced view (Settings) now meets the WCAG 2.2 AA points it missed:** no sideways scrolling at 320 px
  (400% zoom), click targets of at least 24 x 24 px, field and checkbox borders with 3:1 contrast, and no invisible
  keyboard stop on the participants file field.

## [1.27.2] - 2026-12-25

### Removed
- **The openMINDS export**, in Studio and on the command line (`export openminds`, `export openminds-tasks`). To make
  openMINDS metadata, run [bids2openminds](https://github.com/openMetadataInitiative/bids2openminds) on the project.

### Changed
- **`export project`, `folder` and `git-lfs` leave out `code/` and `derivatives/` by default**, like Studio. Add
  `--include-code` / `--include-derivatives` to a script that needs them (`--no-code` and `--no-derivatives` still work).
- **`recipes surveys` and `recipes biometrics` stop when results already exist**, where Studio asks. Add `--force`.
- **The ANC export anonymizes and masks by default**, like the other exports, and then leaves out `sourcedata/`; add
  `--no-anonymize` / `--no-mask-questions` to keep them. Survey dates are always removed. A second run writes to a new
  folder (`..._anc_export_2`) instead of mixing with the old one.
- **`python -m src.converters.anc_export` is gone**; it skipped these options. Use `prism_tools.py export anc`.
- **The ANC export validates first and stops on errors**, like the other exports; `--validation-mode ignore` exports anyway.
- **Birth dates and IP addresses are not imported into `participants.tsv` by default.** Check older imports for them.

### Added
- **The validator no longer reports declared dropouts and missing data as missing.** It reads *Missing Files* on the
  project page: a participant who withdrew or was excluded is not expected from the named session on, other reasons
  cover that session only. Data found after a withdrawal is reported (`PRISM604`). In `methods.md`, a participant who
  dropped out later in the study now stays in the sample count.

### Fixed
- **Folder and Git LFS export now anonymize.** Studio showed "Randomize Participant IDs" and "Mask question text" as on,
  but these two exports copied the real IDs and texts and skipped the validation. **Check folders you have already
  shared.** Both now do what the ZIP does, and never contain the pseudonym key (`code/anonymization_map.json`).
  `--no-anonymize`, `--no-mask-questions` and `--validation-mode` switch this off on the command line.
- **Studio shows the "Export for ANC" button again**, with its Git LFS and CI options; nothing on the page could make it visible.
- **The ANC export no longer copies nested Git/DataLad history** (`derivatives/.../.git`), which still held the real IDs. It
  follows the MRI JSON scrubbing setting (`--scrub-mri-json`) and warns about scans that are not defaced.
- **The ANC export no longer contains the pseudonym key, the import ledger or session logs**, and the template export no
  longer contains the ledger or logs. **Check ANC packages you have already uploaded.**
- **A separator at the end of each line no longer shifts the columns.** In such a CSV (Excel and some survey tools write
  them) the answers to the first question became the participant IDs. Extra empty cells are now ignored, rows with extra
  values are refused. **If you imported such a file, check the `sub-` folders.**
- **`survey convert` imports all sessions.** Without `--session`, it kept only the alphabetically first session label and
  dropped the participants of the others without an error. Studio was not affected.
- **`anonymize` no longer puts identifying files into its output**: the import ledger, code maps and its own key. The key
  is now `code/anonymization_map.json` of the project. `sourcedata/` is left out, and `--mask-questions` works. Delete
  output folders of earlier runs and create them again.
- **Anonymized exports also replace IDs in `README.md`, `CHANGES`, scripts, JSON keys and other text files**, and name
  the files that may still show an ID without `sub-`. An ID such as `1` is replaced in ID columns only; the ZIP also
  replaced equal answers. Spreadsheets in the project root are left out like the others.
- **Reverse-scored answers outside the recipe's scale are reported**; they silently became missing.
- **Biometrics import reports values outside the template's range and values that are not numbers.**
- **The validator reports a column name that appears twice.**
- **`dataset rename-subjects` has `--add-text` and `--add-position`**, like Studio.
- **`participants convert` writes the same descriptions as Studio, and `prism.py` the same code (`PRISM999`) for a
  finding without a code of its own.**
- **One pseudonym per participant.** The project ZIP and anonymized recipe outputs (SPSS etc.) now share
  `code/anonymization_map.json`; a pseudonym once given stays. Outputs shared earlier may carry other pseudonyms.
- **Studio masks question text by default when exporting**, like the command line, and says when files that cannot
  be anonymized are left out.
- **Cited works in `CITATION.cff` are no longer credited to the dataset's authors**; without known authors they say
  `Unknown`. Regenerate the file to update it.
- **Excel template import adds no German (or English) text fields to a file without that language.**
- **A `--dry-run` no longer pins schema versions in `project.json`.**
- **Participant IDs written as `1.0` are participant 1.** Survey and biometrics imports made `sub-10` of them, which
  put one person's answers on another. If you imported such a CSV, check the `sub-` folders.
- **Biometrics import refuses two rows with values for the same participant, session, run and task.** The last row
  used to win silently, and a later row without values for a task could blank the earlier one.
- **Wide to Long no longer drops or overwrites a column.** With `age` beside `T1_age`/`T2_age`, or an existing
  `session` column, it now stops and names the column.
- **A project's settings survive simultaneous saves.** `.prismrc.json` and the app settings are written in one step,
  and a damaged `.prismrc.json` is no longer replaced by default settings.
- **Nothing disappears silently any more.** An unreadable recipe stops the scoring instead of dropping its
  questionnaire; a repeated answer column and a biometrics file without any known column are refused; the survey
  import reports rows without an ID and changed participant labels; an import says when it replaces other answers.
- **The validator reports damaged project files** (`project.json`, `sessions.json`, library templates) by name, and
  warns about a survey file with several rows and about text in an item that has a unit.
- **Imports check write access before the first copy**, an export to an impossible folder ends with an error, project
  names reserved by Windows are refused, and UTF-16 tables are read.
- **Exports no longer copy files from outside the project through links.** ZIP, folder, template and defacing-copy
  exports leave such links out and name them; git-annex files and a linked `sourcedata`, `derivatives` or `sub-*`
  folder are copied as before.
- **An export can no longer be written into the project it exports.** The ZIP packed itself and grew until the disk
  was full. ZIP, folder, Git LFS, template and defacing exports now refuse such a destination.
- **Create Project keeps the Dataset Name.** The folder name was written to `dataset_description.json`,
  `CITATION.cff` and `project.json` instead. For a project created that way, open it and click *Save Changes*.
- **Scales labelled only at their ends are no longer reported as incomplete.** The validator now follows the template
  editor: empty labels between two labelled ends are not warned about. Exports keep the two end labels, and the
  Jamovi/R helper keeps answers without a label as their code instead of turning them into `NA`.
- **Re-annotating levels with NeuroBagel replaces their old term codes, and a level that already carries the term of a
  listed option shows that option.** Before, saving a column whose new levels have no term (e.g. education) left the old
  `TermURL`s in `participants.json`, and "Keep dataset code" was shown next to a level that had a term.
- **`.bval` and `.bvec` files are kept in Git, not git-annex**, so DWI gradient tables can be read in every clone.
  New DataLad datasets, subject datasets included, also keep all other text files in Git (`text2git`). For an
  existing dataset, use *Save DataLad Snapshot* on a computer that has the files: it moves them into Git
  (before, DataLad could put them straight back into git-annex). Files that are not downloaded are left as they are.

## [1.27.1] - 2026-12-13

### Changed
- **Terms follow the newest specification release; they are no longer pinned by default.** An official term only
  grows, so new and opened projects get no `TermsVersion` and there is no note about newer terms. To freeze them, use
  `modality-version set <project> terms <tag>`; `... terms latest` removes the pin. Existing pins stay, and a pinned
  project gets one note when a newer release exists.

### Added
- **Specification v1.5.32** with 15 new biometrics terms: leg length and the Y-Balance test (anterior,
  posteromedial, posterolateral, composite), each also for the left and right side.

### Fixed
- **A dataset is no longer rejected with "No subjects found" although its subjects have data.** This hit studies
  without session folders that only hold `anat/`, `beh/` or other data the BIDS validator checks, studies with only
  `pet/`, `meg/`, `perf/`, ... and DataLad datasets whose files have not been downloaded. Misplaced files and empty
  subject folders are still reported, now saying that the `sub-*` folders hold no data.
- **Flat studies count their `anat/`, `beh/`, `dwi/`, `fmap/` and `eeg/` files in the statistics.** Consistency
  warnings (for example "Missing task") can therefore appear there, as in studies with sessions.
- `modality-version list` no longer names the newest terms for a project with a malformed `TermsVersion`.

## [1.27.0] - 2026-12-11

### Added
- **New specification releases arrive without a Studio update.** New schema versions and terms of
  prism-specification are downloaded at most once a day before a validation, or with `prism_tools.py spec update`.
  A download never changes what a project uses. `PRISM_SPEC_AUTOFETCH=0` switches the automatic check off.
- **A project pins its terms.** `project.json` holds `TermsVersion` next to `SchemaVersions`; a new project gets it
  with its first save. `modality-version set <project> <modality|terms> <version>` switches to any available version.
- **Versions on the Project page.** One pull-down per modality in use and one for the terms, with "Keep" where a
  newer version exists. The Validate page can use another schema version for one run.
- **References to files are checked.** A `bids::<path>` value in any table (for example the raw transcript of an
  interview in `sourcedata/`) is now a warning when nothing is there. A warning only: a shared copy without
  `sourcedata/` stays valid.

### Changed
- **Validation uses the project's pinned versions.** A newer version is one note; validation no longer stops to ask
  you to choose first. The Validate page lists the versions in use and links to the Project page to change them.

### Fixed
- **Term proposals keep your description.** A column description stored by language (`{"en": ...}`) was replaced by
  the column name; the English text is used now.

## [1.26.4] - 2026-12-10

### Changed
- **Physio output keeps the run.** `run-<label>` in a raw physio file name is now part of the written name; before, it
  was dropped and a second run of the same recording hit the same file name.

### Fixed
- An item map also renames run-suffixed columns (`PA_01_run-02`).

### Added
- **Run map and one `code/mapping/` folder.** Run labels are mapped like sessions: `code/mapping/runs.json` (`run-map show|set|unset`, Projects page card) turns the label in your data into the written `run-<label>` (any letters and digits; a `ses-<n>` section overrides `*` for one session). All importers (survey, biometrics, biosample, environment, raw files) use it; code maps also take a `_run-` scope (`survey_ses-2_run-post_code_map.tsv`). New `--run-column` (survey, biometrics) and `--run` (environment). **Upgrade note:** the session map and code maps now live in `code/mapping/`; move old projects once with `prism_tools.py mapping migrate`. Run labels no longer pass through unmapped: an unmapped label stops the import and names the command to run. See `docs/CODE_MAPS.md` and `docs/CLI_REFERENCE.md`.

## [1.26.3] - 2026-12-10

### Added
- **Tables imported twice, and copied subjects, are recognised.** `survey convert --skip-existing` now also skips an
  Excel/CSV table whose answers are already in the project (matched by their answers, not a LimeSurvey token). A
  subject whose answers agree on 90% or more of at least 10 shared answers with another subject is reported as a
  suspected copy (still imported). `participants copies --project` and the "Check for copied subjects" button on the
  participants page compare whole subjects, participants.tsv columns and survey answers together (only the ID
  changed); saving a survey import into a project warns about the same.
- **Score only some subjects: `recipes surveys|biometrics --where column=value[,value]`.** Number columns also take
  `<`, `<=`, `>`, `>=` (`--where "age<20"`; in Studio an operator and a number); coded columns show their level names. Any participants.tsv column
  works (e.g. `cohort`, `site`); values of one column are alternatives, several `--where` terms must all match. A filter
  that matches nobody stops with an error. The Recipes page has the same choice ("Subjects": pick a column, then its
  values; they become chips), and `recipes where-options --prism <project>` lists the columns and values it offers.
- **Export only some subjects: `export project|folder|git-lfs|annex-availability --where column=value[,value]`.** Same
  syntax as for recipes; every subject that is not selected is left out, next to any `--exclude-subject`. The export
  page has the same picker under the subject list. A filter that selects nobody stops with a message.
- **SPSS exports declare the numeric sentinel as missing and show whole numbers without decimals.** With
  `--missing-policy numeric-sentinel` the `.sav` marks the sentinel (e.g. -99) as a user-defined missing value, so SPSS
  leaves it out of statistics. Columns that hold only whole numbers get the display format `F8.0` (1, not 1.00); columns
  with decimals keep SPSS's default.
- **A project without a SchemaVersion is pinned when it is opened.** Studio (and `modality-version ensure`) tells the user
  that SchemaVersion is required and pins the latest version, as an explicit number, for every modality in use that has
  no pin; templates are checked and stamped first, and a failing one blocks that modality and is named.
  Every `prism_tools.py` command given `--project` does the same on first use, so a CLI-only run no longer works
  silently against the latest schema.
- **Conditional questions survive LimeSurvey export and import**: an item's `Relevance` is written into the `.lss` with the question and answer codes the survey really has, and `.lss` conditions come back as `Relevance`; items that were sub-questions of a "multiple short texts" question are one question again, with the question above the inputs (new item field `QuestionText`, also set for checkbox lists). Only `==`/`!=` comparisons joined by and/or are translated; **a condition that cannot be translated is written into the survey as it is and reported**, so check those in LimeSurvey; on import, such a condition is left out and reported. See `docs/LIMESURVEY_INTEGRATION.md`.
- **Code maps for every importer** (`code/<modality>[_task-X][_ses-Y]_code_map.tsv`): the codes people typed are linked to participant numbers in surveys, biometrics, biosamples, environment data and raw files (physio, eyetracking, ...), in Studio and on the command line, as described in `docs/CODE_MAPS.md`. A code map is never exported, shared or committed (git is told to ignore it). In a project with code maps, a raw file whose modality has no map stops the import unless it already names a participant of a map; two files that end up as one output stop the save instead of overwriting; the Renamer uses the maps when it saves into a project. Batch convert and biometrics follow the project's session rule (one timepoint means `ses-1`; multiple timepoints stop on unmapped sessions). An existing `code/<modality>_code_map.tsv` is applied without being asked.
- **PRISM projects say that they are PRISM projects**: `project.json` carries `"PRISM": {"Version": "..."}`, so other tools (Worldline) can tell them from plain BIDS datasets. New projects have it from the start. Studio adds it to your recent projects at start-up and to each project you open; **this changes `project.json`, which a DataLad project shows as modified until the next save.** On the command line: `prism_tools.py project mark --project <path>` or `--recent`.
- **Close the rawdata of a project.** When all data is in and work continues in derivatives, `prism_tools rawdata close` (Studio: the **Rawdata** card on the Projects page) ends the rawdata phase; `rawdata reopen --reason`, `rawdata methods` and `rawdata status [--json]` complete it. Closing needs the missing data and dropouts declared (the **Missing Files** table of the project page has entries, or `--no-missing-data`), the deviations declared (`--deviations` or `--no-deviations`), no validator errors, the required project fields, and at least one participant. It writes the `RawData` block of `project.json` (`Status`, `Version`, `Exclusions`, `Deviations`, `ReopenLog`), which Worldline reads to make the rawdata read-only, and `code/methods.md`. While closed, the commands and the Studio routes that change rawdata refuse, and the converter, file-management and JSON-editor pages are greyed out. Missing Files has two new reasons: **Excluded (criteria)** and **Excluded (data quality)**. See `docs/CLI_REFERENCE.md`.
- Validation now says when a newer schema exists than the one a project pins. You decide: `modality-version update` or `freeze`, or the Update and Keep buttons on the Validate page.

### Changed
- **A newer schema must be decided before you validate.** Studio and `prism.py` in a terminal stop until you choose
  Update or Keep. Scripts and the save check go on with the version your project uses.
- **Columns that are not official terms give one note in all,** listing them, instead of one long note per column.
- **The Validate page flags a modality in use that has no pinned version.** It shows "<modality> has no version pinned" with an Update button: the same `modality-version update` (it checks the project's templates first, then pins an explicit number).
- **The Template Editor names its schema version as a number.** The selector lists explicit versions (newest first, then the legacy bundles) and starts on the project's pin, or the latest; it no longer says `stable`. `modality-version list --project` names the version a project uses. A flashed message with several lines (the list of templates that stop an update) keeps its line breaks.
- **`modality-version update` checks the templates first.** Every template in `code/library/<modality>` is validated against the new version (one without `Metadata.SchemaVersion` fails too); while one fails, nothing changes and each is listed. `update --check` only reports. When all pass, the pin moves to the explicit version number, the templates are stamped with it, and a modality without a pin is pinned the same way.
- **The template editor and the template checks use the project's pinned schema version.** Validate, Save, the
  completeness rings and the converter's template check ask the version pinned in `project.json` (the latest when the
  project has no pin), and a saved template's `Metadata.SchemaVersion` is the version it was checked against.
  `library template-validate` and `library template-score` have `--project` for the same.
- **The Propose changes page looks like the project page.** It has its own heading ("Propose changes"), its fields use the
  theme's field headings (uppercase label, OPTIONAL badge, ⓘ tip that the keyboard reaches) in the
  project page's field size, and the side menu's group headings are small again. The theme now colours `alert-primary`,
  `alert-secondary`, `alert-light` and the active list item in Studio green and grey, so no page shows Bootstrap's blue.
- **Scoring facts live in the recipe, not in the survey template.** Reversed items are read only from the recipe (`Transforms.Invert`); the template's `Reversed` flag no longer prefills the Recipe Builder or prints "(R)". `prism_tools.py recipes migrate-reversed --templates <dir> --recipes <dir>` (add `--apply` to write) copies the flags into existing recipes; **a template with flagged items and no recipe yet only gets a warning, so mark those items when you build the recipe.** Item counts are counted from the items (no stored `ItemCount`), the methods text takes subscale names from the recipe's scores (new `Label` per language, English required), and leaves out the item count for a template with several forms. Needs specification v1.5.29.
- **Renaming subjects that are their own DataLad datasets is faster**: each subject is committed inside itself and the project records all renamed subjects in one save at the end (also when the batch is cancelled or stops on an error), instead of one commit per subject. On 20 subjects: 39 s to 27 s, 43 to 24 commits.
- **New logo** (brain, test tube, survey and eye icons) in the README, the documentation and Studio. The light splitting into its colours is animated: it loops in the README and on the documentation front page and plays once on the Studio home page; with reduced motion all three show a still image. The logo in the terminal at Studio startup is animated too, in a colour terminal that is wide enough.

### Fixed
- **Anonymized recipe runs no longer leave real participant IDs in the project.** The scores were written with real IDs
  and anonymized afterwards: the default `flat` file never was, the `prism` format kept IDs in folder and file names,
  DataLad saved before anonymizing, and a failed run left the IDs in the `_anon` folder. Anonymized and masked output is
  now built outside the project and moved in finished. **`*_scores.tsv` files from earlier anonymized `flat` runs, and
  the DataLad history of earlier anonymized runs, still hold real IDs: check them before you share a project.**
- **Form buttons on the Validate pages no longer answer "Forbidden"** (validating an uploaded folder, re-validating,
  discarding a result): the browser sent these forms without their origin, so Studio took them for cross-site requests.
- **A broken recipe that is not selected no longer blocks scoring.** Only the selected recipes are validated.
- **A project's own survey template wins over a colliding one in a farther library.** Two templates sharing item IDs
  (e.g. a project `survey-pss` and a personal `survey-stress`) stopped the import with "Duplicate item IDs"; the farther
  one is now left out, with a warning naming both files.
- **The folder picker lists Nextcloud folders** (on Windows they were hidden), and DataLad is refused for a project
  inside a Nextcloud sync folder, because syncing corrupts `.git/annex`.
- **Deleted projects leave the recent-projects list** when Studio starts; projects on an unmounted drive stay.
- **The Template Editor folds long lists of notes**, language warnings no longer replace the import notes, and a scale
  labelled only at both ends is no longer warned about blank levels in between.
- **Surveys from the official library carry their `Version` and `DOI` into the sidecar again.** The registry index
  was out of date and did not list 17 of the shipped templates.
- **`recipes surveys --boilerplate` writes the methods text from the CLI too.** The flag was read but never passed on
  (only Studio wrote `methods_boilerplate.md`), and a leftover call to a function that does not exist made every run
  end with "Could not generate methods boilerplate". `recipes biometrics` now has the flag as well.
- **The "NeuroBagel Harmonize To" list shows each diagnosis once.** Healthy Control, Patient and Schizophrenia were
  listed two or three times (one entry per spelling of the code); the other spellings are now aliases of one level.
- **Anonymised `.xlsx` exports no longer fail on Windows.** Reading the workbook left it open until Python's garbage
  collector ran, so moving the finished export out of its staging folder could fail with `PermissionError [WinError 32]`.
  The workbook is read in one call that closes the file (the SPSS CI job now runs the xlsx cases on Windows too).
- **The missing-value policy is validated once, in the job.** Studio no longer has its own copy of the check, so a bad
  `--missing-policy`, a missing sentinel number or a sentinel that is not a number gives the same message in the CLI and
  in Studio (parity test added).
- **A broken template no longer blocks a conversion that does not use it.** The survey converter's preview checked every
  template in `code/library/survey`, so an outdated template of another questionnaire stopped the conversion of a valid one.
  Only the templates the conversion uses are checked now.
- **The project schema describes the `project.json` that Studio writes**: a new project failed `project.schema.json` (it required `Metadata` and `Sessions`, which Studio does not write, and forbade `Basics`, `Overview`, `MissingData`, `References`, `name`, `icon`, `paths`, `app` and `governance`, which it does). Only `TaskDefinitions` is required now; the other sections are declared. Nothing checked the file against the schema while running, so no project changes.
- **Windows: a request naming a path with a null byte no longer passes the closed-rawdata lock** in Studio; as on macOS and Linux, the open project is checked instead.
- **Reading the rawdata state works on an unfinished project** (`rawdata status` and the project page). Closing, reopening and `rawdata methods` still need the required project fields.
- **Negative answer codes were exported to LimeSurvey without their minus sign.** On a scale from -3 to 3 (e.g. `febo`), an answer of -3 was read back as 3 without any message, and positive answers were rejected. -3 is now exported as `N3` and read back as -3. **A survey exported before this fix still has the old codes: check data already converted from it, and export it again before collecting more.**
- **Survey conversion writes the template's code** when a response holds LimeSurvey's short form of it (`nonry` → `nonbinary`); before, the short form was accepted and written as it was.
- **LimeSurvey archives made from the sociodemographics template import with the template's codes again.** LimeSurvey answer codes have 5 characters, so `nonbinary`, `trans_man`, `trans_woman` and `n/a` came back as `nonry`, `traan`, `tran1` and `na` (`trans_woman` could not be translated back at all). The participants import now restores them, says so, and lists every template option with its label in the annotation panel and in `participants.json`. This applies only when the archive's answer codes and labels are the template's.
- **`--limesurvey` / "Data exported by LimeSurvey" (Advanced)** applies the same restoring to CSV and Excel files exported by LimeSurvey. Codes are restored only in columns where every value is a code of the template column; columns with numeric codes or no values are not matched, since numbers say nothing about their meaning.
- **LimeSurvey column names get their template names back** on participants import of a `.lsa` (`educationlevel` → `education_level`), and the import says which. A saved mapping that uses the short name still works. A project imported earlier may already have the short column; a merge then adds the long name beside it.
- **Imported participant columns named as in the official template get their `"Term"`** (`prism:education-level`).
- **`participants convert` (CLI) imports the same columns as Studio.** It had its own short list, so columns such as `educationlevel` or `native_language` were silently left out. Without a saved mapping, column names now keep their spelling (`Age` stays `Age`; before it became `age`).
- **Neurobagel:** `gender` is no longer treated as biological sex, and the sex value `O` has its term (`snomed:32570681000036106`).
- Studio no longer cuts off the start of validation messages that begin with a file name followed by words (the term code warning lost the column and the code).
- The wrong or withdrawn term code warning has its own code, `PRISM711`, instead of `PRISM999`.
- The schema version mismatch warning now says when the project pins an older schema, and gives the `modality-version update` command.
- Studio no longer shortens the paths inside a `prism_tools.py` command shown in a validation message, so the command can be copied and run.

## [1.26.2] - 2026-11-29

### Removed (breaking)
- **Sending, syncing and getting data moved to Worldline Desktop.** `prism_tools publish` and `prism_tools datalad sync | update | put-on-server | open-from-server | get-data` are gone, with their Studio routes (Sync now, Put on server, Open from server, Get data, Publish). Use [Worldline Desktop](https://worldline-desktop.readthedocs.io/) (0.6.3 or later refuses to send a project that tracks `sourcedata/` to a public host). The DataLad page keeps Enable DataLad and Save; `datalad enable | save | status | doctor | identity` and `save-gate` stay.
- If you installed the old pre-push hook (`publish --install-hook`), run `prism_tools save-gate --install-hooks --project <root>`: it removes that hook, which would otherwise block every push.
- `datalad status` no longer takes `--check-server` or `--validate` and no longer reports `reachable`, `other_servers`, `valid` or `error_count` (use `datalad doctor`). The save audit log is now `.git/prism/save.jsonl`; an existing `publish.jsonl` is renamed on the next save.
- The DataLad page and the server-backup note now tell people to install Worldline Desktop and link to its install guide (before: its docs front page). PRISM does not launch the app.

### Added
- **Participant columns have shared term IDs** (specification v1.5.28). `participants.json` columns carry `"Term"`, the validator gives notices for them (never errors), and the `terms` and `spec local add-term` commands take `--modality participants`. `height` and `weight` are new biometrics terms.
- **Recipe Builder: help and worked examples for formulas and best-of entries; clearer example-value boxes and check messages.**
- **Recipe Builder: formula scores and Best of N.** A score can use Method `formula` (item pull-down, check with example values, rendered formula) and the new Best of N section writes `Transforms.Derived` `max`/`min` entries, so a recipe like the Y Balance Test needs no JSON editing. New commands `prism_tools recipes formula-check` and `recipes formula-latex` run the same check and rendering.
- **Biometrics measures have shared IDs** (`prism:resting-heart-rate`, `prism:grip-strength` with `.left` / `.right`, ...), and the fitness template names them. Biometrics sidecars, also ones without `Term`, now get the same term notices as biosample and environment (specification v1.5.26).
- **A survey ID can be deprecated**, naming its replacement: it is marked `deprecated` and may leave its template; a released ID is never removed (specification v1.5.27).
- `prism_tools terms coverage [--modality M] [--project P] [--missing]`: how many IDs have a link to an outside vocabulary, and which have none.
- `prism_tools terms export-links [--project P] [--out FILE]`: the links of `mappings/` (and a project's own) as an SSSOM table.
- **A project can recognise its own surveys by their wording.** `prism_tools spec local add-survey --sidecar FILE` stores fingerprints of item wording and scales (never item text), `remove-survey` takes them out, and `terms resolve --project P` uses them; an instrument only the project has gets a `local:` name.

### Changed
- Recipe Builder: the Inversion box can be folded (folded by default when no item is inverted).
- Recipe Builder: a newly added scale opens expanded.
- A survey's `OriginalName` and `Instructions` take any language; no `en` entry is needed (survey schema 2.1.7, specification v1.5.25). The template editor says which fields are English and which keep the original language.

### Changed (EDF)
- **PRISM runs on Python 3.14**: the installers require it (they rebuild an older `.venv`), and the release builds and Docker validator use it. The PyPI `prism-validator` still supports Python 3.10 and later.
- EDF files are read and written with `edfio` (installed by default) instead of `pyedflib`. Converted Varioport files now name microvolts `uV` (before: `AuV`) and leave the unknown start date empty (before: the time of conversion).

### Fixed
- Participants converter: while a preview was re-running, the annotation of the previous one could still be confirmed, and "Create Participant Files" then did nothing.
- The recent-projects list could be emptied when Studio read it while saving it.
- File picker: double-clicking a file while the dialog was still fading in picked it but left the dialog open.
- A card inside another card no longer lifts on hover; the added lifts could make links and buttons jitter under the pointer.
- Contribute page: a column just added to the project was still offered until the list had reloaded, and clicking it again was rejected.
- Recipe Builder: confirming a scale name very quickly left the name dialog open over the page.
- Export page: an output folder typed while the saved preferences were still loading was blanked, so the ZIP was written next to the project.
- Export page: choices made while the saved preferences were still loading (validation mode, repository mode, content filters) were reset to the older saved values, so e.g. an export with "Ignore validation" was still blocked.
- **Windows: the Projects, DataLad, Settings and Export pages lost the backslashes of the current project's path** (`C:\Users\...`), so their requests failed with "Invalid project path".
- Windows: `spec propose-new-kind` with a sample file that has Windows line endings no longer writes doubled line breaks.
- Recipe formulas can use `participants.tsv` columns: saving and scoring no longer reject them as unknown items, and the Recipe Builder offers them. A template item is never filled from a participant column of the same name. `recipes validate-file` takes `--project`.
- Template editor: after an import with another primary language, `Study.Description`, `RecallPeriod` and `License` offer the English entry the schema requires, so the template can be completed.
- **PRISM validation is much faster** on projects with many files (a 121-subject project: 19 s to 1.4 s, same messages). Each schema is now prepared once per run, and identical sidecars are checked once.
- **A dataset's save check no longer needs PRISM Studio.** `pip install prism-validator` now provides `prism-validator save-gate --check`, and the commit hook uses it when `prism_tools` is not there. Hooks written earlier keep asking for `prism_tools`: run `prism_tools save-gate --install-hooks --project <root>` once to update them.
- **Participant annotation suggestions: columns that only contain a variable name were labelled as that variable** (`native_language` and `language` as "Age", typed continuous). Only the variable's name or a known alias (e.g. `Alter`, `Geschlecht`) counts now; check `Description` and `VariableType` in existing `participants.json` files.
- **Survey conversion broke `Study.LicenseByLanguage`** (e.g. DASS-21): the sidecar got the German licence entry in place of the language-keyed structure, so validation failed with a schema error. The language keys are now kept. Convert affected data again.
- **Important: `participants.json` could say two opposite things about one code** (for example `Levels` "1": "Male" but `Annotations.Levels` "1": "Female"). Saving annotations updated only `Annotations.Levels`, and saving survey fields replaced only `Levels`. Both now stay together. The validator reports existing contradictions as an error: **re-validate your projects**, check each reported column against its codebook, and check exports made from it (e.g. Neurobagel). Correct a reported column in `participants.json` **before** saving it again in the annotation panel: the panel keeps the stored term URL next to the `Levels` label, even when the two disagree.
- A conversion no longer replaces the project's `dataset_description.json` with placeholder values (survey, biometrics, physio saves).
- `max` or `min` as a score `Method` was silently left empty (`n/a`); the validator now rejects it and points to `Transforms.Derived`.
- Recipe Builder only lists modalities that exist in the project and says 'no project loaded' instead of 'failed to load templates'. New command `recipes modalities --project P`.
- A DOI containing `//` (for example `10.1026//0012-...`) is accepted; `.`, `..` and a trailing `/` are still refused.
- Saving after a subject rename: a renamed `sub-*` dataset that the superproject had not registered yet was checked as a whole dataset ("Missing dataset_description.json", "No subjects found") and the save was refused.

### Fixed (term codes in participants annotations)
- **The education level codes Studio offered were gene codes** (`ncit:C17781`-`C17785`, `C20432`); `ncit:C41185` ("study group") is "Concentration". The codes for handedness, sex "Other" and four fields of the official participants template are not in the current SNOMED CT edition, and the autism code is retired. All are removed (labels stay).
- Validation warns about each of these codes in a project's `participants.json`. **Projects annotated earlier keep them until you remove them.**

### Fixed (codebook import)
- **Answer labels containing commas are no longer cut off.** In a comma-separated scale cell, "3 = meistens, die ganze Zeit" was imported as "meistens" and "0,5 Jahre" as "0"; different answers could end up with the same label. A comma now separates answers only in front of the next `code =`. **Templates imported earlier keep the cut labels: check them against their codebook.**
- Codebook imports now warn when text is ignored, a code is defined twice or several codes get the same label.
- Studio's template generation endpoint (`/api/limesurvey-to-prism`) accepted `.csv` and `.tsv` codebooks and then failed on every one of them.

### Fixed (survey import, from a real longitudinal study)
- **LimeSurvey's `id` is no longer accepted as the participant ID** by survey conversion, `participants preview`/`convert` and `sessions review`. It numbers the responses of one survey and restarts in each one, so every timepoint was filed under other people. Choose the participant column, or map the response numbers with `--id-map`.
- A raw LimeSurvey response export (`.xlsx`/`.csv`) is now read completely: `Group[ITEM]` headers match their template items, and the responses are recorded in `code/survey_imports.json` like those of an `.lsa`.
- A template whose file name and `TaskName` disagree is reported, so files are not silently written under another task name than recipes expect.
- `survey convert --dry-run` shows the `--session` it was given instead of "default ses-1"; empty cells are no longer reported as rewritten decimal zeros.
- Survey conversion no longer prints debug output, including the first rows of the input and participant codes.
- A schema error in a sidecar is reported once, not once per data file, and says when the project pins an older schema (`modality-version update`).

## [1.26.1] - 2026-11-20

### Fixed
- **The packaged desktop app no longer crashes on the Converter page.** The biosample template and import read their schema from an `app/schemas` folder next to the source, which a packaged app does not have; both read it from the folder Studio loads its schemas from. (1.26.0 was published to PyPI only; its desktop builds failed this smoke test.)

## [1.26.0] - 2026-11-20

### Changed
- **A task label is letters and digits only (BIDS), so no hyphen.** Synced from prism-specification v1.5.24 (survey schema 2.1.6): `Study.TaskName` and the survey `task` entity refuse a hyphen, and a template with one is refused on save. The 29 hyphenated library tasks are renamed (`ecr-g-10` is now `ecrg10`, `bfi-s` is `bfis`), and so are their IDs (`prism:ecrg10.ecrg1001`); the readable name stays in `ShortName`. The phenotype importer derives letters-and-digits task names. Existing projects: `dataset rewrite-entities --modality survey --entity task --current-value gold-dsi --replacement golddsi` renames the data files.
- **Survey converter: "Force session" (optional) replaces the required "Session ID".** The session normally comes from the file's session column or from the dates; fill the box only if the whole file is one fixed session. The picker no longer preselects the only existing session.

### Fixed
- **Surveys with a hyphen in the task name were missing from the validator's survey list, the filename-parts rename list and the task readers** (`gold-dsi`, `maia-2`, `pss-10`); they are listed and can be renamed now.
- The footer shows the Zenodo DOI.
- **A project's link folder is never followed outside the project.** `terms check-links --project` refuses a symbolic `code/specification`, and writing local links rejects an ID that is not a valid local ID.
- Dialogs of the converter, template editor and survey customizer carry `role="dialog"`, and the conversion log `role="log"` (HTML validity).

### Added

- **Ontology-ready.** PRISM IDs are stable and resolvable (`https://w3id.org/prism-specification/...`); links from IDs to external vocabularies live in a separate, checked `mappings/` layer; PRISM never changes data to carry meaning. New page `docs/ONTOLOGY_READY.md`, README badge and landing pill. No ontology tool is included.
- `terms check-links (--dir <folder> | --project <project>)`: a lab checks its own mapping files (links from PRISM IDs to external vocabularies) with the specification's own checker. Read-only, exit 1 on problems.
- `spec local add-term --link VOCABULARY=URL`: a local term can carry links to any vocabulary, stored in the project's `code/specification/mappings/` and shared by `spec propose`. The LOINC special cases are gone: the sidecar column field `LOINC` (biosample schema 1.1.3; synced prism-specification v1.5.22; the biosample-inflammation template lost its two `LOINC` fields, the codes live in `mappings/biosample/`), its conversion in the proposal builder, and its inheritance in the validator.
- Proposals can carry links to external vocabularies: `terms propose --link` and `spec propose-metric --link VOCABULARY=URL` (and a field on the Propose-changes page) add a `mappings/` file to the proposal; a `LOINC` term field is refused (it is a link). Synced prism-specification v1.5.21.
- **Ontology links for surveys: `terms show` reads them, and 29 vocabularies are known.** Synced from prism-specification
  v1.5.20. `mappings/survey/dass.json` and `dass21.json` link every DASS item to the SNOMED CT score of its subscale
  (`prism_tools.py terms show prism:dass21.dass2101 --modality survey` prints it under `Measures`); the demo has a
  `ValueRules` example. `mappings/vocabularies.json` now accepts links to SNOMED CT, LOINC, ChEBI, NCIT, HPO, MONDO,
  DOID, MFOEM, MFOMD, Uberon, PATO, CMO, OBA, EFO, ICD-11, ICD-10, MeSH, UMLS, Wikidata, Cognitive Atlas, NIH CDE,
  PubChem, UniProt, ATC, Orphanet, OMIM, HMDB, DrugBank and RxNorm. Links are `unreviewed` until a maintainer checks them.

### Changed
- **Documentation and examples no longer depend on third-party instruments.** The workshop and the beginner tutorials
  (`TUTORIAL_BEGINNER*`, `WORKSHOP`, `EXAMPLES`) are built on the demonstration questionnaire (`demo`, items
  `DEMO01`-`DEMO08`, recipe `recipe-demo.json` with `Total` and `Routine`); the example project is `demo_study`
  and the numbers shown come from running the commands. `examples/wellbeing_multi_demo` is now
  `examples/multi_version_demo` (task `demo-multi`, its own CC0 template in `code/library/survey/`). The advanced
  Excel template example uses neutral habit statements. CLI and template examples use `demo` and `dass21`. Eight
  Studio screenshots in `docs/img/limesurvey/` that showed third-party item text were removed and replaced by a text
  description. README, paper and roadmap describe the library as demonstration templates, DASS and bring-your-own
  through `globalLibraryRoot` / `personalLibraryPath`; `official/library/NOTICE.md` says the library was reduced to
  templates that may be redistributed.

### Removed
- **BREAKING: `survey convert --alias` is gone** (and the `alias` upload of Studio's convert, preview and validate routes,
  which now answer HTTP 400). The project item map (`code/item_maps/<task>.json`) is the only item-name mapping: use
  `survey item-map` or the Studio item-mapping dialog. A map applies only to its own survey: two surveys may map the
  same column names; select the survey (`survey convert --survey gad`) when converting a file both maps fit.

### Added
- **`sessions forget-import`** takes imported subjects/sessions or reviewed responses out of `code/survey_imports.json`
  so a re-import treats them as new (a wrong session numbering can then be redone). Files are not deleted; the
  command lists the folders to remove by hand.

### Changed
- **Session review: clashing rows are red.** Responses that would give one participant the same session twice are
  marked in the table, next to the warning.

### Changed
- **Add Language runs in the backend too.** The editor's Add Language (bar and Languages field) now calls
  `src/template_languages.py::add_language`, the same function as the new
  `prism_tools.py library template-add-language --template T --language fr [--output F]`. It adds an empty text for the
  language to every item, answer level and the instructions (never the general header) and declares it in
  `I18n.Languages`.

### Added
- **`prism-studio.py -rp` and `--browser-app` without a name list their choices.** `-rp` prints the recent projects
  (numbered, most recent first) and `--browser-app` the browsers installed here, then both exit instead of starting Studio.
- **Warning for a copied study description.** Validate and Save now warn when `Study.Description` is the same text as an
  item's description, which is what older Excel imports produced (they took it from the first item).

### Changed
- **General header text is English by default.** *Convert to multilingual* on a header field (description, citation,
  license, ...) writes the existing text under `en`; only `OriginalName` uses the template's original language
  (`Technical.Language`). In an Excel import a General-sheet `Description` without a language suffix becomes
  `Study.Description.en`; `Description_<lang>` columns still name their own language.

### Fixed
- **Preview Questionnaire shows the answers.** In the Survey Customizer the preview drew a text box for every item that did not
  share its scale with the next one (sex, gender, handedness, languages ...). It is now drawn by the backend from the same
  blocks as the Word export (`render_questionnaire_html`; `survey export-questionnaire-docx --format html` writes the same
  page), and the second renderer in JavaScript is gone.
- **Remove Language no longer empties the general header.** Removing e.g. `en` from a template deleted it from
  `Study.OriginalName`, `Description`, `Citation`, ... too, so a German-only template lost required fields. Only
  item descriptions, answer levels and `Study.Instructions` are per-language now; the header is never touched, the
  language bar ignores it, and if the default language is removed another remaining one becomes the default. The
  logic moved into the backend (`src/template_languages.py`): Studio calls it, and
  `prism_tools.py library template-remove-language --template T --language en [--output F]` runs the same function.
- **Excel import: the study description comes from the General sheet, not from the first item.** `Description`,
  `Description_<lang>` on the General sheet were dropped because the item sheet has columns of the same name, and the
  first item's text became `Study.Description`. General-sheet descriptions are now read as study descriptions (a plain
  `Description` fills the template's default language), item rows never feed `Study.Description`, and no empty
  `de`/`en` entries are invented for a template that has other languages.

## [1.25.1] - 2026-11-12

### Fixed
- **Saving a survey import into a project no longer overwrites `participants.tsv` / `participants.json`.** The staging
  folder's ID-only files replaced the project's own and dropped every column (e.g. from a Sociodemographics import).
  The project's files now go into staging first and only subjects the project lacks are added; the log lists only
  those. Project save leaves the participants files alone when the project has no participants table.
  If a project already lost columns, restore `participants.tsv` from git/DataLad history.
- **The convert preview checks `MinValue` / `MaxValue`** also for items without `Levels` (e.g. "hours per week", 0-20),
  so such a value no longer surfaces only from the validator later.

- **The Session assignments review opens when a session label clashes.** Relabelling a response to a label the same
  participant already has made the table fail to open (HTTP 400), so it could not be fixed. The table now opens and lists
  the clash as a warning; the conversion still refuses it. (`sessions review` in the CLI behaves the same.)

### Added
- **Answer code numbers can be changed at any time.** After *ADS0 → 0* was applied, the template editor lists the items
  again in a folded "Answer code numbers" box (number and stored code); `survey answer-codes --template T --set 0=1,1=2,...`
  does the same. Plain numeric items without stored codes are never touched.

## [1.25.0] - 2026-11-06

### Changed
- **DataLad has its own page** (`/projects/datalad`, the **DataLad** item in the navbar, now always shown and still
  carrying the count of unsaved changes). It shows one next step for the open project, decided by the backend
  (`datalad status`): Open from server..., Enable DataLad, Put on server..., Save, Sync now; *More* holds Get latest,
  Get data (with the export's filters, starting at the CLI's defaults), Check this computer and the link to your name
  and email. Long steps show progress with Cancel; validation errors are listed with *Send anyway, I understand this
  dataset has N errors*. Every button runs the matching `prism_tools.py datalad` command. Clicking the navbar item
  opens the page; it no longer saves. See `docs/studio/datalad.md`.
- **`datalad status --check-nested`** (Studio: `?check_nested=1`, asked by the DataLad page, not by the navbar) counts the
  subject datasets that are not registered yet (`nested_unregistered`, `nested_unregistered_paths`); if some are left,
  the next step is `enable` with `enable_kind: "finish"`, shown as *Finish enabling DataLad*. `enable_kind` is `"first"`
  when DataLad is off.

### Fixed
- **Survey language `auto` from Studio is no language** (#220): it no longer lands in `Technical.Language`, and `auto` keeps a German template German.
- **`survey validate` checks a library template with the Template Editor's schema and task-name rule**, so both agree.
- **Export:** modality names are made id-safe before they reach an `id` attribute.
- **Template Editor:** the REQUIRED badge of a field turns green once the field is filled (it stayed red), as on the project page; the rule lives in the theme (`StudioTheme.setFilled`).
- **Template Editor:** the same for the Selected item form: an item's REQUIRED badges (Description, ...) turn green once filled and red again when emptied.
- **Validator page:** its title is the page's `h1`; underlined text links, scroll padding under the sticky navbar.
- **`prism_tools datalad enable` registers every nested dataset**, like Studio: the backend says (`enable_continue`)
  whether another batch is needed, or that registration is stuck; the CLI and the page only repeat the call.
- **Open from server** accepts a new target inside folders that do not exist yet. **Put on server** reads `~` as the home
  folder, as open-from-server does.
- **A nested dataset's url must start with `./`** (a bare `sub-01` from the server is refused).
- **"Save anyway" also works when the validator cannot run**; the snapshot says `[saved without validation: the validator could not run]`.
- **A half legacy git identity** (only a name, or an email) stays in the project instead of being deleted without a trace.
- **DataLad status:** a server with nothing saved yet counts as reachable, and the check keeps your own `core.sshCommand`.
- **DataLad page:** a second job for the same project is refused while one is unfinished; Cancel says when the job has already started.
- **Get data** also installs nested datasets outside `sub-*` (derivatives, code, ...) that the filters keep.
- `run_datalad_get_paths(..., no_data=True)` fetched the data after all: it passed `--on-failure` after `get` (DataLad rejects it there) and the fallback dropped `-n`. The option is gone, paths follow `--`, and a no-data get stays a no-data get.

### Removed
- **The DataLad card on the Settings page and the DataLad panel on the Share page**, replaced by the DataLad page.
  The Share page keeps the rsync backup; Settings keeps your name and email. The Share page's *Publish (validated)*
  button went with the panel (*Sync now* sends only a valid dataset; the results page keeps *Publish*).
- **RIA support is dropped.** The server is a plain repository (the project's `origin`). `datalad config` (and the
  project keys `riaStoreUrl`, `siblingName`, `siblingAlias`: old ones are ignored and removed at the next save),
  `datalad doctor --project` (use `--url`), `POST /api/projects/datalad-server/config`,
  `GET /api/projects/datalad-server/status` and the RIA create-sibling code are gone. Sync, update and publish
  default to the sibling `origin`.
- **Finalize & disconnect, the RIA-store connect step and the unvalidated sync are gone** (`datalad finalize`, the Finalize
  button, "verify after sync", the alias field). Sync works with the project's own copy and the lab server.

### Added
- **WCAG enhanced view** (Settings, off by default): stronger contrast and focus, and the pages take the theme green.
- **Edit the saved session mapping on the project page** (#221).
- **Every conversion lists the subjects it wrote in `participants.tsv`.** DataLad keeps the logs and the pseudonym map out of git.
- **A participants row without a `sub-*` folder is prescreening**: valid, and out of the sample.
- **Get data.** `prism_tools datalad get-data --project <root> [export filters] [--json]` (Studio: `POST /api/projects/datalad/get-data`, a job) fetches the annexed data of your copy from the server with the export's filters (subjects, sessions, modalities, acq, task, derivatives, code, analysis, sourcedata). The export's "which files" logic moved out of `export_project_to_plain_folder` into `src/export_selection.py` and both use it; the export selects the same files as before. One helper adds the filter flags to the export commands and to `get-data`.
- **Open a project from the lab server.** `prism_tools datalad open-from-server --location <folder | user@host:path |
  ssh://host/path> --target <empty or new folder> [--json]` clones the project with the server as `origin`, installs the
  nested subject datasets level by level without their data, only from addresses inside the project on the server
  (the server's `.gitmodules` and `.datalad/config` are checked first, against the few keys PRISM writes; a nested path must be a real nested dataset of its own parent, not a link
  or a deeper path; a folder server must be real folders, no links, `gitdir:` files or alternates), and installs the save-gate hook in every dataset (git does not copy
  hooks). A target that is not a full path, not empty or inside a git repository, missing tools, a missing git
  name/email and web or `-` locations are refused before cloning. Studio's `POST /api/projects/datalad/open-from-server` runs it as a job; the page then opens the copy.
- **Put a project on the lab server.** `prism_tools datalad put-on-server --project <path> --location <folder |
  user@host:path | ssh://host/path> [--sibling-name] [--allow-invalid] [--as] [--json]` creates the dataset there
  (subject datasets too) as `origin`, then sends it with the same checks as publish (saved, valid or acknowledged, no
  public host while `sourcedata/` is tracked), all before anything is created on the server. A non-empty location is
  refused ("open it from the server instead"); web addresses and locations starting with `-` are refused. Studio's
  `POST /api/projects/datalad/put-on-server` runs it as a job.
- **`datalad status` tells the next step** (`install_datalad`, `enable`, `put_on_server`, `save`, `sync`), the server
  (`origin`, with `--check-server` whether it is reachable; unreachable is never an error), other servers, and with
  `--validate` the error count. Studio's `GET /api/projects/datalad/state` returns the same JSON as `--json`.
- **The navbar shows how many changes are not yet saved to DataLad**, as a yellow number next to "DataLad". It is looked at again
  after every validator run (the results page). `prism_tools datalad status --project <path> [--json]` prints the same.

- **Get the latest from the server.** Opening a DataLad project brings in what others saved on the server;
  `prism_tools datalad update --project <path>` does the same. It only fast-forwards (never merges), refuses while the project
  has unsaved changes, and skips a project that has no server yet.

### Fixed
- **`prism_tools datalad status` ran nothing** (the command was parsed but not dispatched); it now prints the state.
- **Get latest and Sync no longer fail on a server with nothing saved yet** (a dataset just created on the server);
  there is nothing to get, and the push fills it.
- **"Save anyway" (`--allow-invalid`) now gets through the save-gate hook.** The pre-commit hook used to refuse the
  acknowledged save. One variable, `PRISM_ACK_INVALID`, is set only for the acknowledged command; `save-gate --check`
  and `publish --check` (both git hooks) honour it and log it.

### Changed
- **Publish and sync can send a dataset with acknowledged errors.** `prism_tools publish --allow-invalid`,
  `prism_tools datalad sync --allow-invalid` and the same option in Studio's routes push despite validation errors; the
  result is `pushed_with_errors` (errors still listed) and the audit log records it with the error count.
- **Sync now gets the latest, then sends only a valid dataset.** `prism_tools datalad sync` and Studio's *Sync now* run
  `update`, then the validated publish (saved, valid, to the lab server). The server is the project's `origin` by default
  (it was `ria-store`). Nothing is ever merged.
- **A snapshot saved with "Save anyway" says so.** Its message ends with `[saved with N validation error(s)]`.
- **Saving a DataLad snapshot needs a PRISM-valid dataset.** With validation errors the save is refused and nothing is written;
  `prism_tools datalad save --allow-invalid` and Studio's "Save anyway" prompt override it. Automatic saves (on project switch,
  when enabling DataLad) are not gated.
- **The git name and email belong to the person, not the project.** They are read from and saved to the computer's git
  settings (Settings page or `prism_tools.py datalad identity`). A project no longer stores them, so they cannot travel to
  other users with a push or pull; the "several people use this login" setting and the per-project identity card are gone.
  An older project's saved name and email move to the computer's git settings once (only if it has none) and are removed
  from the project file.

## [1.24.0] - 2026-11-02

### Fixed
- **The Create Project form asks about DataLad and shows the rest only on yes.** Only the "Use DataLad version control" switch is
  visible; the explanation, "What does DataLad give me?", the availability status and "Check DataLad setup" open when the switch
  is turned on (also when the *DataLad for new projects* setting starts it on).
- **A grey Create Project button says why.** A hint right beside the button explains that it stays grey until all required fields in
  Study Metadata are set, and names the ones still missing (it used to appear only at the end of the Study Metadata card).
- **Create Project no longer turns green before the session labels are answered.** A new project with several timepoints must say
  whether its sessions follow time or content; the button used to look ready and then refuse on click.
- **Recent projects keep a history of 20.** The project page shows the last 5 and lists the older ones in a pull-down.
- **Init on a BIDS dataset keeps the dataset's own CITATION.cff and README.md.** Authors, keywords, DOI, license and abstract from
  an existing `CITATION.cff` fill the still-empty project fields, so the next "Regenerate citation" no longer replaces them with
  placeholders. The file is rewritten in PRISM's format only when nothing in it is lost; otherwise it stays as it came and the log
  says why. The dataset's README text is kept below the generated README. The project is named after the dataset (`Name` in
  `dataset_description.json`); the Display Name field is gone from the form.

### Changed
- **A new project needs its required metadata.** Choosing "Create new project" opens Study Metadata, and Create Project stays grey
  until dataset name, author (with email), three keywords and timepoints are filled in. "Create anyway" and Preliminary Save are
  gone from the create form, and a loaded project is saved the same way: Save stays grey until the required fields are in, and the hint says which are missing (there is no "preliminary state" any more). The project page opens on one score row (Required / Core / FAIR) with every section heading in view and its fields folded; the Required tally counts Authors only with a corresponding author and email, as Save does. The Template Editor shows nothing
  below the template pickers until a template is loaded or created. The project-name `pattern` was an invalid regular expression
  in current browsers and is fixed. The "Project Loaded" box no longer shows the Validator link or the DataLad version-control row
  (DataLad is on the Settings page), and loading a project opens Study Metadata the same way a new project does.

### Added
- **Time or content sessions.** A project declares whether its sessions follow time or content (`SessionLabels`). In a content
  project each participant has a session order file, and date-numbered sessions are named from it; the order is edited in Studio
  and with the `session-order` commands. A response named by hand is final.
- **Settings page.** The global settings (libraries, monitoring, terminal, study-application import) moved from the bottom of the
  project page to their own `/settings` page (gear icon in the navbar). Beginner help mode moved there from the Projects menu. New
  setting `datalad_for_new_projects` (`prism_tools.py settings set --datalad-for-new-projects on`, off by default) starts the Create
  Project form with the DataLad switch on; DataLad stays an opt-in, and the form's text now recommends it. The DataLad card (state,
  enable/repair, snapshot) of the loaded project moved to the Settings page too; the project page keeps a one-line "Version control"
  row whose "Manage DataLad" button opens it. The card's code is one module (`datalad-card.js`) shared with the open-project flow.
- **Recipe builder as commands.** `recipes templates|draft|load` return what the builder page shows (templates offered, the
  items/descriptions/scale ranges a new recipe starts from, a saved recipe). `recipes save` now resolves the global template
  library like Studio (configured, else official) instead of only the official one.
- **Export is driven by the command line; Studio's export page only triggers it.** New commands `export project|folder|git-lfs|
  annex-availability|structure|deface-report|deface-preflight|deface|anc|openminds|openminds-tasks`, each running the function the
  page's route runs (the export core moved from Studio's tree to `src/`). Differences removed on the way: the synchronous export
  route now validates before exporting like the async one and the command (`validation_mode`, default `both`); `template-export`
  validates first and, without `--output`, names its zip `<project>_template_export.zip` next to the project like Studio.
- **`file-management rename-physio --apply --project`** renames files into a project like Studio's renamer (`--dest-root`,
  `--flat-structure`, `--subject-rewrite-mode`, DataLad-aware copy, a warning for subject folders that do not exist yet).
- **`prism_tools.py settings show|set`: the Settings page as commands.** The library folders (global templates, recipes, your
  personal library), the default modalities, the defacing confirmation mode, the terminal and monitoring switches and the study
  application import could only be changed on Studio's Settings page. The page's routes and the command now run one function
  (`src/settings_update.py`), with the same checks (a folder must exist, a library folder must hold what it should).
- **Validation warns when a project survey template changed after its data was converted (`PRISM710`).** The root
  `task-<name>_survey.json` is written from `code/library/survey/survey-<name>.json` at conversion, so editing the template
  later (for example remapping answer codes to numbers) left a sidecar that no longer matched it, silently. The warning names
  the survey and the changed items and says how to bring data and sidecar in line (`survey convert --force`) - or to revert the
  template. Only item definitions are compared, so edits to `Technical`, `Study` and `Metadata` are not reported.
- **A personal template library: your own folder of templates, used by all your projects and never part of one.** Set it
  under Settings > Personal Template Library (same layout as a project's `code/library`: `survey/`, `biometrics/`). A
  template is taken from the nearest library that has it: the project, then your personal library, then the global one. The
  template editor lists your personal templates (and the global ones) in the second dropdown, grouped by library, and
  **Save to Personal library** (CLI: `library template-save --to personal`) saves into it. A conversion copies the templates
  it used into the project's `code/library`, so a shared project stays complete without access to your folder.
- **`prism-studio.py -v` (or `--version`) prints the version and the folder Studio runs from, and the terminal shows the same
  line at start** (`Version: 1.23.2 (/path/to/prism-studio)`), so an old install still running is easy to spot.

### Changed
- **Template editor restructured; converting or exporting needs a complete template.** General info is now "Questionnaire
  info": closed sections (identity, edition, authors, license, administration, quality, languages, record, advanced) that show
  how many required fields are empty. The selected item and Bulk edit live in the Items tab. Templates no longer carry
  LimeSurvey export settings (the Tool Properties panel is gone; choose them when you export). A save always works and lists the
  required fields still empty; `survey convert`, Quick Export, the LimeSurvey customizer and Pavlovia export refuse an
  incomplete template and name the file and the missing fields. Converting into a project also needs `Respondent`,
  `AdministrationMethod` and `SoftwarePlatform`; exports need only the global fields. Specification v1.5.3 (survey schema 2.0.0).
- **The template editor shows how complete a template is, live.** An empty required field is red until it is filled, the
  section badges count what is still empty (and turn green at zero), and two rings replace the old bar: **REQ** (required
  fields filled; 100% means the template can be used) and **FAIR** (recommended fields: short name, version, authors, DOI,
  construct, description, instructions; never blocks). The numbers come from the backend, also as
  `library template-score --template <file> [--is-global] [--json]`.
- **A refused conversion leaves the template in the project to fix.** When `survey convert` (or Studio) is refused because
  a used template is incomplete, the templates are copied into the project's `code/library/survey` and the message names
  those copies, so the missing fields can be filled in the Template editor (a library file cannot be). Studio's
  pre-conversion template check now asks the same backend gate instead of validating against the raw schema, so it
  reports the same fields, in the same words, as the CLI. The check is also a command:
  `library template-check --project <folder> [--tasks a,b]` (exit 1 when a template is incomplete).
- **LimeSurvey export types.** Items with no `InputType`/`Levels` and an integer/float `DataType` export as numeric (`N`);
  the types `Y`, `G`, `5` export as list (`L`); `*` and the text array become text (`T`); date (`D`) cannot be produced.
- **The startup shows the PRISM logo and keeps quiet about what works.** `prism-studio.py` and `prism-studio.py -v` draw the prism
  (a beam in, a rainbow out) in the terminal, with the name on its base and the version in the white beam; the pre-flight checks report only warnings and errors instead of one line each.
- **One template choice for the converters, in the CLI and in Studio.** Studio used to try the project's templates, and only
  when nothing matched retry with the official library (and copy those into the project); the command line could not do
  either. Both now build one merged library (project, personal, global: nearest first, per template) and copy the templates a
  conversion used into the project. A file mixing a project survey and an official one converts both.
- **`survey convert` picks its template library the same way Studio does.** Without `--library` it stopped with "Could not find a
  survey template library", because it looked in folders this repository does not have. The choice now lives in one place
  (`src/survey_library_resolution.py`) used by both: the project's `code/library`, then its `official/library`, then the
  configured global library, then `official/library` of the app. The same data and project now convert with the same
  templates on the command line and in the GUI.

### Fixed
- **The Physio Renamer and `file-management rename-physio` follow one rule.** Their copies of it had drifted in both directions: Studio's
  renamer let you organize a task-bound physio file into `physio/`, an events file into a non-existent `events/` folder, or a raw
  EDF into `beh/func/eeg`, which the command refused (with a pointer to the Physio converter); the command accepted a new file name
  that was empty or held a path separator, which Studio refused. Both now refuse all of it. The Varioport conversion with its Type-7
  retry is one function for `convert physio` and Studio's Physio converter, too.
- **`biometrics convert` and `physio batch-convert` save into the project like Studio.** `biometrics convert` now uses the project's
  templates, matches participant IDs against the project's `participants.tsv` (the same table gave different `sub-` IDs on the
  command line and in Studio) and takes `--project` and `--dry-run`. `physio batch-convert` takes `--project`, `--dest-root`,
  `--flat-structure` and `--subject-rewrite-mode`. Both save through the shared function Studio's routes call. Studio's
  synchronous physio batch no longer differs from its async one (it never registered sessions or wrote `dataset_description.json`).
- **`prism-studio.py -v` and `--help` answer at once.** They used to print the startup banner and run the pre-flight
  checks (and the shutdown cleanup) before the version or the usage text. Now nothing else starts.
- **`survey convert` into a project saves like Studio's Convert.** Studio converted into a staging folder and then saved into the
  project (a DataLad-aware copy with a commit, the source file archived in `sourcedata/`, the template versions registered in
  `project.json`, the recipe offsets synced); the command wrote straight into the output and did none of it. One function now does
  all of it for both (`src/conversion_to_project.py`), Studio's three survey routes use it instead of three slightly different
  copies, and the command has `--archive-sourcedata`. Biometrics, physio and environment follow.
- **Studio's Convert and `survey convert` are now one code path, with the same options.** The command takes the options
  Studio had and it lacked (`--strict-levels`, `--allow-near-item-match`, `--near-match-tasks`, `--separator`, `--id-map`),
  runs Studio's own options object and service, and `--force` no longer differs: left unset it is on when the output is a PRISM
  project (writing there is what a conversion is for), as it always was in Studio. Saving a template is one function too:
  `library template-save` skipped the task-name check for library templates that the editor's Save always made.
- **A CI guard keeps it that way**: `scripts/check_cli_studio_parity.py` lists every backend function Studio imports that no CLI
  command does; a new one fails `tests/test_cli_studio_guard.py`. The existing ones (about 150, to review) are in
  `scripts/cli_studio_baseline.json`, and the list may only shrink.
- **`survey convert` and Studio write the same files.** Three differences removed: the command line compiled multilingual
  templates itself while Studio left that to the converter (it now hands the language over like Studio, and `--lang` defaults
  to the template's own language instead of `de`); a dry-run now leaves the templates it used in the project, as Studio's
  preview did (it still writes no data); and sidecars written from a multilingual template now say the language their texts
  are in (`Technical.Language` kept the template's tag, so English texts were labelled `de`). A new parity test runs both on the
  same project and compares the files. The rule behind it, and the differences still open, are written down in `CLAUDE.md`
  and `docs/CLI_STUDIO_DIVERGENCES.md`.
- **Validating no longer rewrites `participants.tsv`.** The command line validator and Studio's Validate page used to apply a saved
  `participants_mapping.json` before every validation, silently changing the dataset. That is a conversion, not a check, and it
  needed the full converter (so the PyPI validator never did it). It is removed from both; applying a mapping is
  `participants convert` (with `participants save-mapping`) as before. If you relied on the validator applying the mapping,
  run `participants convert` first. Validation only reads, in the full and in the PyPI validator.
- **The PyPI validator now reports what the full validator reports.** Two checks silently did nothing in the wheel because the
  code they need sat behind the conversion stack and pandas: the participants.tsv-against-folders check (`PRISM707`, in the strict
  mode) and the template-change warning. The small pure parts they use (the participant ID rules, picking a language out of a
  template) moved into dependency-free modules (`src/participant_ids.py`, `src/survey_localize.py`) that the wheel carries, and
  the converters import them from there. Two tests keep it so: one runs the staged wheel and the full validator on the same
  project and compares their findings, one adds a made-up modality to the staged specification and checks that its data is
  validated from the schema alone. Still open: the participants-mapping step of the CLI writes `participants.tsv` before
  validating and needs the full converter, so it does nothing in the wheel.
- **The conversion preview no longer reports answers like `ADS0` as "not one of 0, 1, 2, 3" when the template maps those codes to numbers.**
  The preview's scale check compared the raw answer with the template's levels, while the conversion itself already read each
  stored code through the item's `LimeSurvey.answerCodes` (`ADS0` as `0`). Both now read the answer the same way, so a template
  recoded with `survey answer-codes` previews and converts without data issues.
- **Starting a new Studio no longer reopens an older one that is still running.** A second launch used to open the browser at
  whatever Studio held the port, even a previous version (for example after replacing the install folder while the old
  process was still running: the page showed the old version and missing features). `/health` now reports the version and
  folder, and a running Studio of another version is stopped and replaced.
- The fallback that stops an old Studio (`--force-clean-start`) stops only the process listening on the port; it used to
  pick the first process connected to it, which could be the browser. Without `lsof` it now says how to stop it
  (`pkill -f prism-studio.py`).

## [1.23.2] - 2026-10-29

### Fixed
- **A new project is ready right after it is created.** Creating a project with only the required fields (name, authors,
  keywords, timepoints) left `Name`, `Authors` and `Keywords` out of `project.json`, so the converter and other tools said
  the required fields were missing until the project was saved once more without any edit. Creating now writes them there.

## [1.23.1] - 2026-10-29

### Fixed
- **The packaged app loads the converter and tools pages again.** In v1.23.0 the survey convert preview imported the validator
  runner at start-up, which the packaged app cannot do at that point, so `/converter` and the tools pages answered 404 in the
  Windows, macOS and Linux builds (the v1.23.0 application build failed its own smoke test and published nothing). The import
  now happens when the preview needs it.
- The validator manifest carries `text_sanitizer.py`, so the PyPI validator can import the survey converter; the footer and
  folder-picker titles no longer skip heading levels; a validation reads the project tree once instead of twice.

## [1.23.0] - 2026-10-29

### Added
- **Pavlovia responses can be converted: `survey prepare-pavlovia`.** The responses `.csv` downloaded from Pavlovia has no
  participant or session column, `_rt` columns, answers under `block/` and renamed questions. The new command settles all of
  that against the survey `.json` (ID from `--id-columns` with `--id-pad`, session from the choice text, `--rename OLD=NEW`,
  repeats of a row dropped, different attempts kept for `--duplicate-handling`) and reports every change; its output goes to
  `survey convert --id-column participant_id --session-column session`.
- **Environment measurements are grouped (specification v1.4.1).** The official environment terms carry a `Group` (temperature and
  humidity, wind/pressure/rain, sun and light, place and time, air quality, pollen). On the Propose changes page you choose the group
  first, then one of its measurements; option texts are short and the ID and unit appear under the choice. A new measurement can carry a
  group (`spec propose-metric --group`). Pull-downs no longer run wider than their card. Environment schema 2.1.0: a `count` window column
  is unitless.
- **Environment time windows.** `environment convert --window VAR:DURATION:STAT` (repeatable, e.g. `temp_c:P3D:max`) summarises a
  variable over an ISO 8601 duration before the session (mean, min, max, sum, count; windows are half-open, years and months are
  refused). The Environment page has a "Time windows" list. Rows left empty and rows from a partial window are reported in the
  conversion summary and as `window_problems` in the CLI JSON.
  A `count` window column is unitless (`Units: "1"`): it takes no unit, type or range from its term, and the validator gives no
  unit-difference notice for it.
- **Environment variables can be proposed** (Propose page, `spec propose-metric --modality environment --name ... --description ... --units dB`
  or `--level CODE=LABEL`, optional `--cf-standard-name`); `terms propose --modality environment` works too.
- **The Propose page is a drill-down.** Pick the kind of data, then see the accepted example beside your proposal, with "Missing..." and
  "Unknown" pull-downs for what you cannot fill in, then the measurements. "Nothing fits: a new kind of data" starts a new kind instead.
- **A "Not sure" tick and the chosen entries travel with a proposal** as context for the maintainer.
- **Propose a new kind of data** (page and `spec propose-new-kind`): a description plus a made-up sample. The sample is never put in the
  link. Nothing validates until the maintainer merges it and a release carries it.
- `spec example`: shows a kind of data and its accepted example.
- `spec propose-values` and `spec propose-metric` take `--not-sure`, `--entry` and `--closest`.
- **Added values can be shared for every modality.** `spec propose-values` drafts a proposal for any modality's list, and the Propose page
  lists every modality that has a list (it used to offer biosample only).
- **Session controls grey out in a one-timepoint project.** When Study Design says `single`, the Survey, Biometrics and
  Environment pages show the session as **ONE TIMEPOINT** (greyed, `ses-1`), the Sociodemographics page cannot split values
  by session, and the pages no longer ask for a session. The Survey page keeps its "from dates" grey for LimeSurvey archives.
- `dataset validation-matrix`: injects known defects one at a time into a clean control project and reports, per defect,
  whether the validator caught it with the catalogue's code (and through `prism.py`, the Projects page check, or both).
  Documented gaps are pinned in `src/validation_matrix.py`.
- **One timepoint means `ses-1`.** In a project with `Timepoints: single`, the survey, participants, biometrics, physio batch
  and environment importers always write `ses-1`, report any other label they replaced, and project registration records
  `ses-1`. In a `multiple` project the biometrics, physio batch and environment importers now use the session map too.
- `session-map suggest`: proposes defaults 1, 2, 3 for unmapped labels (pre-filled and editable in the session map panel;
  never saved unasked).
- `requirements-eyetrack.txt`: opt-in install of eye2bids from GitHub (pinned commit), for converting eye-tracking recordings to BIDS.
- **Additions to a modality.** A value an existing schema does not allow yet (for example a new `Technical.SpecimenType`
  such as `sweat`) can be used in your project right away: `prism_tools.py spec local add-values|remove-values` or the
  *Addition to a modality* tab store a schema patch in `code/specification/patches/biosample.json`, which the validator
  applies to a copy of the schemas for that project's run only. The enum error now prints the exact command, and the
  validator says when a project uses local additions or when one has become official. `spec propose --patch` (and
  `--all`) share them: the bot in prism-specification applies the patch and prepares the schema release (archive,
  minor version, spec tables) for a maintainer. Studio carries prism-specification `v1.2.2`.
- **Share many metrics at once.** `prism_tools.py spec propose --all` (or `--term` repeated) and *Share all local
  metrics…* on the Propose changes page put every local metric of a project in one proposal, in
  [prism-specification](https://github.com/MRI-Lab-Graz/prism-specification)'s new proposal format v2 (up to 40 term
  files, each at its repository path; v1.2.0 and v1.2.1). Studio carries prism-specification `v1.2.1`.
- **Local metrics.** A metric PRISM does not know yet can be used in your project right away: `prism_tools.py spec local
  add-term` (or *Specifications → Propose changes* in Studio) stores it in the project at `code/specification/terms/`, and
  the validator reads it together with the official registry (the official one always wins; a local metric never reaches
  another project). The validator says when a column uses a local term, when a local term has become official, and when
  an overlay file was skipped. `spec local list|remove` and `spec propose` (shares a local term; nothing is sent
  without `--open`) complete the set. The unknown-metric notice now offers both "use it here now" and "share it".
- **Propose a metric.** `prism_tools.py terms propose --sidecar FILE --column NAME [--open]` turns an unknown biosample
  column into a proposal for the term registry and opens a prefilled "Propose a Metric" form in
  [prism-specification](https://github.com/MRI-Lab-Graz/prism-specification) (nothing is sent without `--open`). A bot
  there checks it against the current registry; for trusted authors it opens a draft pull request, for everyone else a
  maintainer takes over. The validator's
  "not an official metric" notice now names the command. Studio carries prism-specification `v1.1.0`.
- **Biosample term registry (phase 1).** Biosample columns can name a shipped term (`"cort": {"Term": "cortisol"}`;
  stable IDs such as `prism:cortisol` and `prism:cortisol.saliva`) and inherit its unit, range and LOINC code. A metric
  the registry does not know still passes, with an info that lists similar official terms. A term for another specimen
  than the sidecar's `SpecimenType` is an error. New command `prism_tools.py terms list|show|suggest`. Design:
  `docs/superpowers/specs/2026-10-22-biosample-term-registry-design.md`.
  The biosample schema is now `1.1.0` (a column may use `Term` instead of `Description` and `Units`); `1.0.0` is archived
  in `app/schemas/archive/biosample/` and the shipped example template carries `1.1.0`.

### Changed
- **The measurement form on the Propose changes page is clearer.** Environment asks first whether a measurement is a number with a unit or a
  choice from fixed values and shows only the matching field; the description has a grey example from a real term; other names and the CF
  standard name are folded under *Optional details*; a line under each button says what it does. The new-kind form shows its limit first, describes the data in four short fields
  (`spec propose-new-kind --measured/--holds/--device/--row`), checks the suggested name while you type (`spec check-kind-name`) and says what happens next.
- **Converting a real LimeSurvey 6 archive of a survey exported from PRISM: three wrong reports and one wrong value.** Found
  by exporting a test survey, importing it into LimeSurvey 6, answering it and converting the `.lsa`. (1) The "missing
  items" count ignored aliases and columns read by item name, so PHQ-9 (`PHQ01…` in LimeSurvey, `PHQ901…` in the template)
  was reported as 9 missing items although every answer was converted; it now counts an item as present when it, an
  alias of it, or a column named like it is in the data. (2) The match warning "medium confidence (0/9 items)" for such
  a survey came from comparing LimeSurvey's shortened codes with the template's; the match now compares through the
  CodeMap that PRISM exports carry. (3) Integer and float items came out as LimeSurvey stores them (`55.0000000000`); they
  are written as `55` (the participants import already did this), text items keep their value, and the conversion notes
  say how many values changed. (4) The generic formula of a calculated item was exported as `{a.NAOK}+{b.NAOK}`, which
  LimeSurvey stores as the text `3+4` because it only evaluates what is inside the braces; it is now one expression,
  `{a.NAOK+b.NAOK}`. A `lsFormula` is still used as written.
- **The LimeSurvey export is a LimeSurvey 6 file: DBVersion 636.** It wrote DBVersion 415 (LimeSurvey 5). It now writes 636
  and the structural columns a LimeSurvey 6 export has on questions, sub-questions and question texts (`same_script`,
  `other`/`mandatory`/`encrypted`, `script`). The same survey exported as 415 and as 636 was imported into LimeSurvey 6
  with identical summaries (questions, sub-questions, answers, attributes, groups, languages); LimeSurvey only reads the
  version number of an imported file below 339, so this makes the file match its own exports without changing how it imports.
- **Quick Export and the Survey Customizer export use one LimeSurvey builder.** Quick Export (`generate_lss`) was a
  second ~900-line copy of the Customizer's export; it now feeds the same builder from the template files, so the two
  cannot drift apart again. Checked against the old Quick Export on 555 cases (all library templates in single-language,
  matrix and multilingual modes, several files, `include`, runs, per-file matrix options, the participants template and
  templates imported from LimeSurvey): the surveys are the same except for two harmless additions (empty survey URL and
  policy fields, as in LimeSurvey's own exports; no `sid` on matrix-row texts). The Customizer export now also writes
  the group name and survey title in each language, and the Customizer loader orders questions by the template's own
  `DisplayOrder` when it has one.
- **BREAKING: environment format 1.1.0 is retired (environment 2.0.0, specification v1.4.0).** Environment sidecars now have
  `Technical`/`Study`/`Metadata` blocks (no `Privacy` block), the columns point to official terms (weather, air quality, pollen,
  sun and moon, season, time of day, heat status, weather regime with the codes `high-pressure`, `low-pressure`, `frontal`) and the
  `filename`/`relative_time` columns are gone. The validator reports a 1.1.0 file with the fix: re-run
  `python prism_tools.py environment convert ...` on your source data. The validator checks environment like biosample
  (term notices are INFO, any declared unit is accepted, values outside a term's levels are WARNING).
- **Sharing additions refuses a bad kind-of-data name by name**, and list labels keep acronyms whole (DOI, License ID).
- **Studio's own "Propose a New Modality" issue form and bot are retired.** prism-specification takes new kinds of data; `modality propose`
  stays as the maintainer's drafting tool.
- Studio carries prism-specification v1.3.0 (modalities described as data, proposals for every modality).
- **The validator's column checks follow the specification.** Column-value checks and the strict file-name check read each modality's
  `describedColumns` from the specification instead of a hand-written list (`TABULAR_MODALITIES` is gone), so a new kind of data added in
  prism-specification is checked without a Studio code change.
- **A project's added values validate for every modality.** `spec local add-values --modality <any>` now applies to every modality's
  value lists in that project's validation, not only biosample's; `spec local list` and `spec propose --patch` take `--modality` too.
  "Use in my open project" and the additions list on the Propose page work for every kind of data.
- **Modality schema conventions are checked by the vendored `scripts/specification/check_modalities.py`** in CI; Studio's own check is removed.
- **`modality propose` drafts the entities entry** with `description` and `describedColumns`, and its `REGISTRATION.md` points to prism-specification.
- **Internal: the validator reads one specification per run.** What a validation uses (modality rules, schemas, terms)
  is now one object that is current for the run (`src/specification.py`); validation code no longer reads constants
  frozen at import or hand-written modality lists (a test guards the files that matter). Today it holds the official
  rules, the schemas the project's pins select, and the official terms; it is the hook for a project's own, not yet
  official modalities, field values and metrics, which will apply to one project without leaking into another.
  No change in what is reported.
- **The specification lives in its own repository.** The modality schemas (with their archive), the term registry and
  the specification pages are now edited and released in
  [MRI-Lab-Graz/prism-specification](https://github.com/MRI-Lab-Graz/prism-specification) (CC BY 4.0, scripts MIT) and
  carried here as a hash-locked copy of a tagged release (`specification.lock.json`, `v1.0.0`), at the same paths as
  before. `python scripts/sync_specification.py --tag <tag>` is the only way the copy changes; the CI job
  `Vendored specification` replaces `Modality schema versions` (that job now runs in prism-specification).
  `project`, `recipe.survey`, `tool-limesurvey` and `instrument-registry` schemas and `project.md` stay here.

### Removed
- **The `eyetracking` modality.** Eye tracking is BIDS physio (`PhysioType: eyetrack`, BIDS 1.11), so PRISM no longer has
  its own folder, schema, converter tab or `convert physio --modality eyetracking`. Studio carries prism-specification
  v1.2.3. An `eyetracking/` folder is reported by the validator with the way forward (eye2bids, then the datatype folder
  of the task). A converter around eye2bids is parked in `docs/superpowers/plans/2026-10-24-drop-eyetracking.md`.

### Fixed
- **The Template Editor opens the "Data Collection Software" group itself when `SoftwareVersion` is required and empty.** After a
  Pavlovia import the field was in a closed group and the validation message gave no hint where it is.
- **The Pavlovia (SurveyJS) import no longer changes scales and drops questions silently.** A rating with `rateMin`/`rateMax`/`rateStep`
  keeps its range (0-4 used to come out as 1-5); texts given per language are read in the chosen language; a matrix becomes one item per
  row and multiple text one item per field; "other"/"none" options are levels (with a comment item). Checkbox/ranking/expression, html
  blocks, hidden items, choices from another question and unsupported types are reported as import notes in the preview and on the
  command line.
- **A wrong `v*` tag no longer publishes anything.** The PyPI, validator-image and application-build workflows now stop first
  unless the tag is `v<__version__>` (`scripts/ci/check_tag_version.py`). A spec tag pushed here by mistake had pushed an image to ghcr.io.
- **LimeSurvey responses reach the right items.** A response field (`{sid}X{gid}X{qid}{row}`) is now split using the
  survey's own question ids. Before, numeric row codes ran into the question id (ADS rows `1`–`20` came out as
  `384861`… and were never converted), and a row code two arrays share (`SQ001`) could put one group's answers into
  the other's template. Item IDs are unchanged; a field without an item of its own (an "Other" text, a shared row)
  keeps LimeSurvey's name (`education[other]`) and is listed as unconverted.
- **Checkbox lists, ranking and the special arrays import as items, and their answers convert.** Multiple choice
  (`M`, with comments `P`), ranking (`R`), the text and number arrays (`;`, `:`) and the dual-scale array (`1`) were
  imported as one plain item or dropped their rows, so their response columns stayed unconverted. Now each checkbox
  option, comment, ranking position, array cell (row x column) and array row x scale is an item named after
  LimeSurvey's column (`SQ001`, `SQ001comment`, `rank[2]`, `T1_K1`, `D1-0`; LimeSurvey 6 writes the dual-scale columns with a hyphen, older
  versions with `#`, both are read), dual-scale rows keep their own answer
  options per scale, and response columns are matched to the template items themselves. Unchecked boxes are empty in
  LimeSurvey's data and import as missing; the import notes say so. When exporting such items one by one, the
  Customizer path now also turns a lone matrix row, checkbox option or ranking position into a list with its options
  (before, only Quick Export did).
- **The LimeSurvey import reports what it cannot represent.** Multiple choice, ranking and the two-dimensional and
  dual-scale arrays (their options or second scale are not items), "Other" and comment fields, unknown question
  types, and built-in answer labels in a language other than English/German were only noted in the terminal. They are
  now listed under "Check after import" in the Template Editor (also after validation), returned as `notes` by the
  import route, and printed by `survey import-limesurvey`.
- **LimeSurvey design options and equations survive the import.** `maximum_chars`, `prefix`/`suffix`, `numbers_only`,
  `answer_width`, `repeat_headings`, `cssclass`, `page_break` and the other design attributes the Survey Customizer
  already knew are kept in the item's LimeSurvey settings (base-language value, defaults left out) and written back by
  both exporters; an Equation question takes its formula from the `equation` attribute before the question text.
  The survey title and welcome/end texts come from the base language's settings, not the first language row.
- **Multilingual LimeSurvey surveys import with every language.** LimeSurvey 6 took each question, row and group
  text from whichever language row came first and filed it under the base language (a German survey could import
  English text as `de`); LimeSurvey 3 kept only the base language; `.lsq`/`.lsg` files were always `en`. Descriptions,
  row texts, help, array stems (Instructions) and answer labels now carry every survey language, the base language
  decides the main text, and the base language comes from the file. The exporters log a warning when a translation
  is missing and English is used instead.
- **LimeSurvey export keeps the Template Editor's LimeSurvey settings.** Required, show-condition (relevance), help
  text (per language), the "Other" option and text-box rows set in the Template Editor, or brought in by a LimeSurvey
  import, were dropped on export: the exporters read other keys (`Relevance`, `Help`, `Mandatory`, `OtherOption`).
  Both exporters and the Survey Customizer now read both; a relevance of `1` (always shown) no longer hides a
  `ConditionalDisplay` condition.
- **LimeSurvey questions with built-in answers get their Levels.** Yes/No, Gender, 5-point choice and the arrays
  5-point, 10-point, Yes/Uncertain/No and Increase/Same/Decrease have no answer rows in the `.lss`, so they were
  imported without Levels (type `5` was even "Unknown"). They now get LimeSurvey's stored codes (`Y`/`N`, `F`/`M`,
  `1`-`5`, `1`-`10`, `Y`/`U`/`N`, `I`/`S`/`D`) with its labels in English or German. Exporting such a template no longer
  writes answer rows LimeSurvey ignores, and a lone array row is exported as a list instead of an array without rows.
- **LimeSurvey texts are imported as clean plain text.** Question, answer, help and group texts had HTML entities
  left in (`&lt; 5`, `&nbsp;`), words glued at line and paragraph breaks (`Satz eins.Satz zwei.`), and anything
  after a `<` that was not a tag cut away (the equation `{if(a<3, 1, b>2)}` became `{if(a2)}`). One function,
  `html_to_text`, now removes only real tags, keeps breaks as line breaks and decodes entities.
- **A survey exported from PRISM converts back with its answers.** Matrix rows are written with 5-character codes
  (`PHQ901` -> `PHQ01`), but the CodeMap in the hidden PRISMMETA question recorded the unshortened code, so a
  matched template got every answer as `n/a`. Both exporters now record the column each item was really written to
  (`PHQ901=MPHQ901[PHQ01]`), and the response import and the Template Editor import read it.
- Participants import: numbers with padded decimal zeros (LimeSurvey exports ages as `23.0000000000`) are read as `23`;
  `44.50` becomes `44.5`. The value is the same number, so the preview and `participants.tsv` show it without the zeros.
- **Linux launcher in the applications menu.** `install.sh` now writes `prism-studio.desktop` to `~/.local/share/applications`
  (and a copy on the Desktop when that folder exists). On GNOME (Fedora Workstation) there are no Desktop icons and `.desktop`
  files cannot be started from a folder, so the Desktop-only shortcut never appeared.
- **`LICENSE` is the plain AGPL-3.0 text again**, so GitHub detects the license (the custom header made it report "Other").
  The copyright line and the relicensing note moved to the README.
- **`pydeface` is no longer installed by default**: it needs FSL, pulls in nipype and slows every install (and needs a C compiler on
  ARM Linux). Without it structural images are not defaced; `docs/INSTALLATION.md` says how to add it.
- **A survey file name must carry the task entity** (`sub-01_task-brs_survey.tsv`; `acq` and `run` stay optional): a survey without a task
  could not be matched to its template or sidecar, and used to pass filename validation. Studio carries prism-specification v1.2.4.
- `prism.py` (and the Validate page) now report a missing `project.json` (`PRISM010`), a missing `participants.tsv` next to subject
  folders (`PRISM004`) and PRISM folders absent from `.bidsignore` (`PRISM501`), as warnings; the Projects page check always did.
  The `.bidsignore` check follows the specification's modality list (it used to know only survey, biometrics, physio and events).
- The validator now reports what it used to accept silently: a data row with more or fewer cells than the header, columns the
  sidecar does not describe (a trailing space or the wrong separator hides items), NaN/Infinity in a sidecar (not JSON), an empty
  sidecar file (`PRISM203`), a wrong field type (`PRISM302`) and a participant listed twice in participants.tsv. A data file saved
  with a byte-order mark no longer loses its first column to the check.
- Data problems were reported as `PRISM901` (internal error): a TSV without a header (now `PRISM401`), a value that is not
  a number where the template expects one (`PRISM402`) and "session appears only in N subjects" (`PRISM601`).
- The hostile demo project is now a finished project (required fields set, sessions `1`, `01` and `pre` mapped one-to-one).
- **Biosample folders no longer fail BIDS validation.** The BIDS validator reported `NOT_INCLUDED` for
  `sub-*/ses-*/biosample/` (so "validation failed" on a project Studio had just created, once it held biosample data),
  because the list of PRISM-only folders was hand-written and had never gained `biosample`. It is derived from the
  entity rules now, so a newly registered modality cannot be forgotten there.

## [1.22.0] - 2026-10-22

### Added
- **Methods section export and richer text.** `prism_tools methods generate` (and the Studio Projects page) writes the
  Methods as Markdown, HTML, Word, TeX, or a BibTeX file of the instrument references; sections follow journal order,
  and the text now covers acquisition parameters and session counts from the sidecars, scoring recipes and software
  versions. Missing facts are reported as warnings, not invented. `preregistration draft` gained `--format md|html|docx|tex`.
- **Re-importing a LimeSurvey export only brings in what is new.** "Skip surveys already in the project"
  (on by default for `.lsa` files; command line: `survey convert --skip-existing`) skips responses already
  imported per subject, session and survey, flags a response stored under a different session, and reports (never
  overwrites) a different response in an occupied slot. Choosing an `.lsa` file now also preselects "Number as
  sessions by date".

### Changed
- **LimeSurvey imports no longer write `tool-limesurvey` files.** The per-subject `_tool-limesurvey_survey.tsv/.json`
  files are gone; the `startdate`/`seed`/`token` fingerprint that "skip surveys already in the project" relies on now
  lives in one `code/survey_imports.json`, outside the PRISM-checked folders. Projects imported before keep their old
  files (the validator still ignores them); their skipped responses are matched by file name until re-imported.
- **Skip-existing judges whole responses, and the session review lists only new data.** A response already recorded in
  `code/survey_imports.json` is skipped even if the project lacks a file for one of the export's questionnaires. Each
  import also remembers every response of the file, finished or not, in the state it was reviewed in. With "Skip
  surveys already in the project" on, "Review session assignment" (and `sessions review --skip-existing`) then lists
  only new data: responses not seen before, or unfinished ones that have changed since. Their skip marks are shown, so
  a half-filled response can still be taken. Manual session overrides stay listed (highlighted yellow); sessions are
  still numbered across the whole file. The first import after updating shows everything once, because earlier
  imports did not record what they had seen.
- **`.bidsignore` no longer hides `_physio` files.** The `*_physio.*` and `task-*_physio.json` lines are gone from the
  rules PRISM writes, so the BIDS validator sees task-bound physio in `beh/`, `func/` and `eeg/`. Existing projects keep
  their old `.bidsignore` line; delete `*_physio.*` (and `task-*_physio.json`) from it by hand.
- **BREAKING: physio is task-free; `events/` and `physiological/` folders are retired.** The validator now
  reports both folders as errors, and `task-` in a `physio/` filename or sidecar as an error naming `beh/`,
  `func/` and `eeg/`. Fixes: rename `physiological/` to `physio/`; move each `_events.tsv` next to its task in
  `func/`, `beh/` or `eeg/`; move task-bound physio out of `physio/` (the entity rewriter can remove `task-`).
- **Task-bound physio conversion needs a destination.** `physio batch-convert` and `convert physio` take
  `--destination beh|func|eeg` and write BIDS `_physio.tsv.gz` + sidecar there; files without a task go to
  `physio/` as before. The Studio converter has a matching "Destination for files with a task" select, and the
  file-management renamer offers `beh`/`func`/`eeg` for physio with the task optional.

### Fixed
- The validator no longer checks `tool-limesurvey` system-variable files against the survey schema
  ("'Technical' is a required property").

## [1.21.0] - 2026-10-19

### Added
- **Repeated rows in the Sociodemographics converter.** Several rows per participant with identical values collapse
  quietly. When a value changes between rows (e.g. age across sessions) you choose: keep one session, or one column
  per session (`age@ses-1`, `age@ses-2`; command line: `--session-column` with `--split-sessions`).
- **Modality proposals.** A new modality can be proposed with a filled-in Excel workbook and a small synthetic
  sample file: `prism_tools.py modality propose` checks names against PRISM and BIDS, checks the sample against
  the column dictionary, and generates the schema, an example sidecar, a fixture dataset and maintainer
  registration steps. A GitHub Issue Form and bot open a draft pull request from the same files.

- **Eligibility criteria checked by the validator.** Study Metadata > Eligibility takes structured *Checked
  Criteria* (NeuroBagel terms such as Age or Sex, or any other measure; numeric ranges and category labels;
  include or exclude). In the Sociodemographics converter a column is linked to a criterion (chosen by you,
  never pre-selected), and the validator warns (`PRISM602`, never an error) once per criterion with the number
  of participants outside the limits, also on a partly collected dataset. The limits are entered once, in the project metadata.
  New criteria are drafts until accepted with the check mark; accepted ones count towards the Core
  Inclusion/Exclusion fields.
- **One rule for add-a-row controls on the Projects page.** Authors, funding, the criteria and list fields,
  known issues, missing files, DOIs, checked criteria and the location picker now behave the same: a new row
  is a draft with a green check (and Cancel), the red cross appears only on accepted rows, and saving is
  blocked, with the pending rows highlighted, while a draft with content is pending. The plain list fields
  (variables, inclusion/exclusion criteria, quality control) are one input with green chips below, like the
  CRediT roles, and so are funding, known issues, missing files, recruitment locations and checked
  criteria (with a short summary on each chip); the Study Design fields now line up, and the
  Dataset-description errors link to the field they name.

### Changed
- **Breaking: project tools are blocked until the required fields are set.** A project needs Name, Authors,
  Keywords and Timepoints (single or multiple). Until they are set, the converters, recipes, validator, file
  management, exports and publishing answer with a message that links back to the Projects page (HTTP 409 in the
  GUI, a non-zero exit with the keys to set in `project.json` on the command line). Saving the Projects page,
  creating/opening projects, session maps, environment commands, diagnostics and saving stay open. Projects created
  before the Timepoints field existed are blocked until it is set once. Projects created from the command line
  (`create_project`, `init-on-bids`, demo builders) do not set these fields yet: set them in `project.json` or on
  the Projects page. `src/project_ready.py` is the one rule; `session_target()` is added for the importer rollout and
  changes no import yet.
- **One file picker.** The native operating-system file and folder dialogs and the "connected to server" switch
  are gone; every page uses the in-app picker. Browser uploads (`<input type="file">`) are unchanged.
- **Breaking for scores: a `sum` is empty (`n/a`) when any of its items is missing** (before, the answered items
  were summed, so a skipped item lowered the total). A `mean` still uses the answered items. A recipe can choose per
  score with `"Missing": "ignore"` (sum the answered items; combine with `MinValid`) or `"Missing": "require_all"`;
  Recipe Builder's "If answers are missing" shows and saves the choice. Scores exported earlier may differ for
  participants with skipped items: re-run the recipes.

### Fixed
- **Converter previews tell you what they change or skip.** The sociodemographics, survey and biometrics
  previews now list rows without a participant ID (skipped), participant and session labels that were cleaned to
  BIDS-safe form (`'P 1' → sub-P1`), and, for sociodemographics, different IDs that become the same participant.
  Text in a numeric column and an age outside 0-120 are errors (Convert stays locked; `participants convert` refuses
  the file). The survey preview lists every answer outside a template's scale with the participant.
- **"Auto-detect" now finds semicolon-separated CSVs** (German Excel exports) in every tabular import; the reason
  an empty or unreadable file fails is shown next to the ID column.
- **Template editor.** Item IDs must be letters, digits, `_` or `-` (they become column names) and IDs differing
  only in case are refused; Validate fails on `MinValue` above `MaxValue`, warns about odd IDs, integer items with
  fractional bounds and templates without items, and explains the TaskName rule instead of showing a regex.
  A template always needs a task name (taken from the file name when a library template has none), language
  codes must be real ISO 639-1 codes (`en`, `de-AT`) wherever they are typed or stored, a language cannot be added
  twice, bulk edit asks before changing every item, and errors inside an item name the field instead of printing the
  whole item.
- **File management.** The text to add in the subject/session ID rewrite and the new value in the filename-part
  rename accept only ASCII letters and digits (no accents; at most 32 characters). Delete says which deleted subjects
  `participants.tsv` still lists (the table is never edited silently). The file renamer's preview and copy both refuse
  a new name that is empty or contains a folder separator instead of failing with an operating-system error.
- **Recipes.** A scoring run now lists, next to the result, answers outside the questionnaire's scale (with the
  participant and item), text answers (counted as missing) and sums left empty because an item is missing. The length
  of anonymized IDs must be 4-12, and a score cannot be named like an ID column or an item of the questionnaire.
  Excel exports now hold scores as numbers (they were stored as text), and SPSS variable names that differ only in
  case are made unique.
- **Environment and batch converters.** Environment rows get BIDS-safe subject and session labels (letters and
  digits only; a participant `P/4` or `../x` no longer creates nested or escaping folders), say in the log which
  labels were cleaned, default to `ses-1` like the other converters, and warn about slash dates that could be
  day-first. `physio batch-convert --dry-run` (command line) no longer writes the converted files into the output
  folder and reports new versus existing files correctly; `SUB-003`/`SES-1` in file names are written in lowercase.
- **Survey generator exports.** Control characters pasted from Word or PDFs (vertical tab and similar) are dropped from
  question texts, because they made the LimeSurvey `.lss` and the PsychoPy file invalid XML and made the Word export
  fail.
- **DataLad.** A snapshot message that starts with `-` (for example `--wip`) was read as an option and the save
  failed; messages are passed as `--message=...` now. A server sibling name or alias must be a plain label (letters,
  digits, `.`, `_`, `-`), so it can no longer break the remote name or place a store alias outside the store.
- **Modality proposal example.** The shipped example is now `examples/modality_proposal/bloodwork.yml` (the
  former `biosample` example became a real modality), so `modality propose` on it works again.
- **Projects page.** An inverted criterion range (min above max) and an author who is already listed cannot be
  accepted; a `|` in a known-issue text no longer splits it.

### Security
Findings of a full security review; each fix has a regression test.
- **Publish guard.** A project with `sourcedata/` could still be pushed to a public host written as `git+ssh://git@github.com/...` or with a trailing dot (`github.com.`); both are recognised as public now.
- **Remote command execution via ssh options.** A host or URL starting with `-` (for example
  `-oProxyCommand=...`) reached `ssh`/`rsync`/`datalad` as an option. It was reachable from any web
  page through the DataLad doctor GET route, and from a shared project's `.prismrc.json` through
  rsync backup. Such targets are now rejected and every ssh/rsync call puts `--` before the host.
- **Cross-site requests are rejected.** A page you visit can no longer post forms or fire requests
  at the local server (`Sec-Fetch-Site` / `Origin` guard); responses also carry `nosniff`,
  `frame-ancestors 'none'`, `X-Frame-Options` and `Referrer-Policy`.
- **Validator plugins are opt-in.** `<dataset>/validators/*.py` and `plugins` in `.prismrc.json` run
  only with `--plugins` (replaces `--no-plugins`); `--list-plugins` requires it too.
- **`--public` needs a token.** Every request must carry the token in the printed startup URL.
- **Anonymised export.** Real IDs are also replaced in every TSV cell (e.g. `scans.tsv` `filename`)
  and in `.csv`/`.txt`/`.R` files; `.xlsx`/`.sav` and similar files that cannot be rewritten are
  left out and reported. The pseudonym map (with its key) and `code/logs/` are git-excluded, the
  map is written `0600`, and logs are no longer in ZIP exports. Files already tracked by git are not
  affected: remove them from history before publishing.
- **Generated R helper** escapes every template-derived value (a shared template could inject R code).
- **XSS** from template/data values in the survey version wizard, physio page and JSON editor alerts.
- **`.xlsx` exports** keep free text such as `=HYPERLINK(...)` as text, not a live formula.
- Zip-upload size cap, sibling-folder path escape in sourcedata download, the filesystem-root delete
  guard, formula-engine size limits, `git annex unannex --`.
- CI/distribution: least-privilege workflow tokens, no shell injection through the composite action's
  inputs, validator image runs as non-root.

### Added
- **New `biosample` modality** (assay results on blood, serum, plasma, saliva, urine, ...): schema, validator support, `<LOD`/`<LLOQ`/`>ULOQ` codes for censored values, recommended-field warnings and an example template. Phase 1 of 5; converter and GUI follow.
- **Windows symlink and long-path detection**: `cross_platform.windows_symlinks_supported()` and
  `windows_long_paths_enabled()` report whether this Windows machine can create symlinks (Developer
  Mode / admin rights) and whether `LongPathsEnabled` is set; the DataLad/git-annex preflight status
  shown during project setup now includes both.
- **One import pipeline for every template source.** Excel/CSV/TSV, LimeSurvey and Pavlovia imports all go through
  the same step (library match, optional library template, editor payload), so an Excel import now also reports the
  library match and offers to share a new template. New CLI: `prism_tools.py survey import-codebook` (with `--project`).
- **Import a Pavlovia survey as templates.** Template Editor > Import Template Source accepts a Pavlovia
  (SurveyJS) survey `.json` and offers one template per page (or the whole survey), with the library match.
  `visibleIf` becomes `Relevance`; hidden items are flagged. CLI:
  `prism_tools.py survey import-pavlovia --input survey.json [--list | --select p1 p2|all --output DIR] --language de [--software-version V]`.
  The file has no language, so the editor asks for it in the language bar before the template can be validated,
  and the CLI needs `--language` to write.
- **Export languages are chosen in Customize & Export.** The Survey Generator only picks a Base Language; the
  customizer offers a language only when every selected questionnaire has it and names the ones that lack it.
- **Share a new template with the PRISM team.** After saving a template imported from LimeSurvey that has no
  library match, Studio offers to download it and open a prefilled mail to mri-lab@uni-graz.at. CLI:
  `prism_tools.py library share-template --input <file>`.

### Fixed
- **A configured global template library is now used by the Template Editor and Recipe Builder.**
  The built-in `official/library` used to win over the folder set in settings.
- **Global library/recipes paths are checked when saved:** the template library needs a `survey/`
  subfolder, the recipes folder a `survey/` or `biometrics/` one. Same check from the command line:
  `prism_tools.py library check-path --path <folder> [--recipes]`.
- **git-annex adjusted-unlocked branches are no longer reported as a backlog.** When symlinks are
  unavailable git-annex switches to an "adjusted unlocked" branch; this was misread as a stalled
  batch of unsaved files.
- **Dataset fixer renames retry through transient antivirus file locks** on Windows instead of
  failing on the first `PermissionError`.

## [1.20.0] - 2026-10-07

### Added
- **`--no-bids` and the `bids_validator` JSON key.** `--no-bids` (or `"runBids": false` in `.prismrc.json`)
  skips the BIDS part; `--bids` is still accepted. `--json` and `--format json` carry a `bids_validator`
  object (engine, version) when the BIDS check ran.
- **`PRISM902` hardening.** The BIDS check fails closed when it cannot run, produces nothing readable, exits
  unexpectedly, or takes longer than 30 minutes.

### Changed
- **The BIDS check is part of `prism-validator` and on by default.** One engine, `bids-validator-deno` (a new
  dependency that brings the Deno runtime as a pip wheel, about 80 MB installed). `valid` means valid PRISM
  and valid BIDS. BIDS validator 2.4.1 to 3.0.2 (check codes may differ). Projects created before 1.20 carry
  `"runBids": false` in `.prismrc.json` (a notice is printed on stderr): delete the line or pass `--bids`.
  New projects and the demo write `true`; the demo `examples/wellbeing_multi_demo` now reports its real BIDS
  findings.
- **`pip install prism-validator` fails on Alpine/musl and on glibc older than 2.27** (no engine wheel; use the
  Docker image). On other architectures (for example Windows ARM64) the install works and a run reports
  `PRISM902` with the `--no-bids` hint. Supported: macOS, Linux x86_64/aarch64, Windows x64.

### Removed
- **System Deno, the Node BIDS validator fallback and the deno.land installer steps.** No separate Deno is
  needed anywhere. Consumers (DataLad Desktop, the Austrian neurocloud) only pin `prism-validator`.

### Fixed
- **The PyPI page shows the logo and working links.** The README's relative image and link paths are made
  absolute (pinned to the release tag) in the wheel's long description; the README in the repo is unchanged.

## [1.19.2] - 2026-10-07

_Includes everything since 1.19.0 that was not listed under a 1.19.1 heading._

### Fixed
- **`prism-validator` on PyPI works on real projects (issue #162).** (1) It no longer crashes with
  `No module named 'procedure_validator'` on a dataset that has a `project.json`: the module was missing
  from the wheel, and a new test checks that every file the validator imports (lazy imports included) ships
  in it. (2) `--format json` now has a `valid` verdict like `--json`; the two JSON shapes and the exit codes
  (0 valid, 1 errors, 2 could not run) are documented in `docs/CLI_REFERENCE.md`. (3) `--bids` fails closed:
  when no BIDS validator can run it reports the new error `PRISM902` and the dataset is invalid, instead of
  a warning on a "valid" dataset. In `--json`/`--format` modes stdout is JSON only (progress and warnings go
  to stderr). The Studio Validate page and the pre-export check also keep `PRISM902` in BIDS-only mode.
- **Error counts in the JUnit, SARIF, markdown and CSV outputs.** Severities were compared across two copies
  of the issues module, so errors were counted as info (JUnit `errors="0"`, SARIF `warning`, empty markdown
  issue list). One shared comparison fixes all of them.
- **CITATION.cff is checked in the standalone validator.** The wheel reported a false
  `PRISM303 ... No module named 'project_manager'` for every dataset with a `CITATION.cff`. The check now
  lives in a small module (`app/src/citation_cff.py`) shared by the validator and Studio. An unquoted
  `date-released: 2026-01-01` (the usual form) is no longer reported as invalid.
- **`prism_tools.py library fill` works from any folder.** It failed with "Could not load schema" unless run
  from inside `app/`, because the schema directory defaulted to a path relative to the current folder. The
  same default also affected library validation and the LimeSurvey tools.

### Changed
- **`survey import-limesurvey` takes the questionnaire choice on the command line.** `--output` is now a
  directory (one `survey-<task>.json` per questionnaire; existing files are never overwritten) and `--task`
  is gone. Without `--select` it only lists what it finds. New: `--split group|question|survey`, `--list`,
  `--select KEY...|all`, `--project DIR`, `--use-library`. Old scripts using `--output file.json` now stop
  with a clear message.
- **Metadata-only projects validate.** A project with `dataset_description.json` but no `participants.*` and no `sub-*` folders no longer fails with "No subjects found" (so the save gate lets a fresh project be saved). A `participants.tsv`/`participants.json` without any subject data, or a folder without `dataset_description.json`, is still an error.

### Removed
- **The Survey Generator's "Individual questions" export** (one template per single question), its route
  mode (`mode=questions` now returns 400) and `parse_lss_xml_by_questions`. Use "By questionnaire group", or
  the Template Editor import with "Split by question" when several questionnaires share one LimeSurvey group.
- **`prism.py --build-environment`.** Its weather, pollen and air-quality "providers" never fetched
  data: they derived placeholder numbers from a hash of the coordinates and time, so any
  `*_environment.tsv` it wrote contains made-up values and should be regenerated. Use
  `prism_tools.py environment convert` (real Open-Meteo data, same as the Studio Environment tab).
- **Intel macOS build.** Homebrew no longer builds Intel macOS packages (the CI build compiled openssl
  and cmake from source and hung) and GitHub is dropping Intel runners in 2027. Intel Macs run PRISM
  Studio from source (`bash install.sh`).

### Added
- **Pick a questionnaire when importing a LimeSurvey file.** Template Editor > Import Template Source lists
  the questionnaires found in a `.lss`/`.lsa` (split by question group, by question, or the whole survey),
  marks helper groups, and loads one at a time; the terminal shows every step with `[PRISM]` lines. The same
  choices exist on the CLI (`survey import-limesurvey`). A PRISM template exported to LimeSurvey and
  imported again keeps its metadata (hidden `PRISMMETA` question).
- **Library match for imported questionnaires.** Each imported questionnaire is compared by question
  wording with the templates in the global and the project library. A match (exact / high / medium) shows an
  item-ID mapping and a card with "Use library template" (only when every item maps one-to-one) or "Import
  as new". Using a library template keeps the library's item IDs and stores your survey's codes in each
  item's `Aliases`, so response data still lines up. The global library is only ever read, never written.
  CLI: `survey import-limesurvey ... --project DIR --select KEY --use-library`.
- **DataLad server setup and CLI.** `prism_tools.py datalad doctor` checks Git, git-annex,
  DataLad, the SSH client, an SSH key and (with a server URL) a real key-based login, and
  says what to fix; the same check is the "Check this computer" button on the Share page and
  the project-creation form. `datalad sync` / `datalad finalize` give the Push to Server
  actions a command line. Failed pushes now explain SSH problems (key rejected, host key,
  unreachable server) in plain words, and the install hint is platform-aware (Windows:
  Git for Windows + `py -m pip install datalad git-annex`).
- **Session map for longitudinal projects.** New required study-metadata field
  `StudyDesign.Timepoints` (one or several). In a project with several timepoints,
  every session label of an import must be mapped by the user in
  `code/session_map.json` (`prism_tools.py session-map show|set`); nothing is
  guessed or filled in, and several source labels may share one session. Blank
  session cells, `duplicate_handling=sessions` and files without any session are
  refused instead of defaulting to `ses-1`. The Survey and Sociodemographics
  converter tabs show a "Session mapping" panel (empty inputs) and keep
  Preview/Convert disabled until the session name is saved.

### Removed
- **LimeSurvey 3.x / 4.x export.** The "LimeSurvey version" choice is gone from the
  Survey Generator and Customizer, and `--ls-version` from `survey export-lss` and
  `survey export-lss-customized`. Exports are always the 5.x/6.x format (the CLI
  previously defaulted to 3.x).

### Fixed
- **JSON editor: saving `participants.json` always warned "must have 'columns' key".**
  BIDS `participants.json` has no `columns` wrapper (one entry per column); the check
  now matches that and names any column without a `Description`.
- **JSON editor: `dataset_description.json` saved as fine while Validate flagged it.**
  The post-save check now also applies the PRISM schema (Authors, Keywords,
  DatasetType, ...), so both agree. Same check in `json-editor save` on the CLI.
- **Survey generator: Quick Export ignored which questions you had ticked.** Un-ticking
  a question (or changing a template's matrix setting) had no effect on the LimeSurvey
  file, and the Pavlovia export always contained every question. Both now export exactly
  the ticked questions; the toolbar's "Group into matrices" box is a master switch.
  New `--include CODE,CODE` option on `survey export-lss` and `survey export-pavlovia`.
- **Validate: filename errors (PRISM101-104) now say where to fix them**
  (File Management > Filename Renamer).
- **Validate: the "missing survey recipes" warning had the catch-all code PRISM999**
  ("General validation error - check the error message"). It is now `PRISM708` with a
  hint pointing at the Recipe builder.
- **Recipes: the anonymization key no longer sits in the folder you share.**
  `participants_mapping.json` (original ID -> pseudonym, plus the secret key) was
  written into the output folder (`derivatives/survey/<...>_anon/`) next to the
  anonymized scores. It now lives in `code/anonymization/` of the project, which
  Share exports never include. All recipe runs of a project reuse that one key, so
  a participant keeps the same pseudonym across recipes. A key left in an output
  folder by an older version is moved there on the next anonymized run.
- **File Management > Organizer: uploading a folder never worked in Chrome/Edge.**
  Browsers send folder-picked files under their relative path (`flat/sub-01_...`),
  which the server turned into `flat_sub-01_...` and rejected ("No valid files to
  convert"). Only the file name is used now (Organizer and the physio batch upload).
- **DataLad "Save DataLad Snapshot" now says what it did.** It always showed the
  generic "Current project is tracked by DataLad." (even for errors) and reported
  "saved" on a clean tree. It now shows the commit message used, "No DataLad changes
  were pending", or the real failure reason.
- **Renaming a task in File Management keeps the sidecar in step.** Renaming the
  `_task` part of filenames now also updates `TaskName` (and `Study.TaskName`) in the
  renamed sidecars, only where it equals the old label (a written description such as
  "Wellbeing check" is left alone). The preview lists the sidecars it will update.
- **Delete Files says how much it is about to delete.** The confirmation names the
  number of files, and warns explicitly when every subject is selected with no filter
  (which deletes every file in the project).
- **Recipe Builder: the "what happens when this recipe runs" panel now explains the
  optional IRV column** (sample standard deviation of the raw answers, reverse coding
  ignored, empty with fewer than 2 answered items) as soon as it is ticked. It used to
  describe everything except IRV.
- **A new project's `.prismrc.json` is written in its final form**, so a later
  settings save no longer shows up as a pending change in a fresh DataLad project.
- **Init PRISM on BIDS** no longer logs a 404 in the browser console on every run
  (the progress poll started before the server had registered the job).

### Changed
- **Setup scripts renamed to `install.cmd` / `install.sh`** at the repo root,
  so users aren't left picking between multiple similarly-named `setup.*`
  files. `setup.ps1`'s logic moved to `scripts/setup/windows.ps1` (invoked by
  `install.cmd`, not meant to be run directly). Removed
  `scripts/setup/setup.sh`, `scripts/setup/setup.bat`, and
  `scripts/setup/setup-windows.bat`, which had drifted into three
  overlapping, differently-behaved setup flows for end users, the build
  pipeline, and the workshop/CI path; all three now go through the one
  root installer.
- **CLI no longer reaches into the Flask layer for business logic.** The
  environment conversion engine (`src/environment_conversion.py` + helpers),
  Recipe Builder template discovery/save (`src/recipe_builder.py`),
  participant-column helpers (`src/participant_columns.py`) and the
  Neurobagel vocabulary module (`src/neurobagel.py`) moved out of
  `app/src/web/` into `src/`; Studio routes and `prism_tools.py` now import
  the same backend modules. `tests/test_cli_no_web_layer_imports.py` guards
  against the CLI importing `src.web.*` again.
- **Survey Customizer template loading moved to `src/survey_customizer.py`**
  and exposed as `prism_tools.py survey customizer-groups`, so the
  customization JSON for `survey export-lss-customized` can be produced
  without the GUI.

### Fixed
- Backend monitoring now shows the CLI command for the Participants
  "Convert" action; it was keyed to an unused synchronous endpoint instead
  of the live `/api/participants-convert-start`.

### Removed
- Dead code from the 2026-08-07 GUI/backend audit: the unused synchronous
  `/api/participants-convert` route, `/api/neurobagel/save-json` (which also
  built a path from an unchecked `session_id`), `/editor/api/status`, the
  never-loaded legacy JSON Editor frontend and its standalone Flask app, and
  stale `/neurobagel` / `/library-editor` page references.

## [1.19.0] - 2026-09-17

### Added
- **Zenodo archival**: `.zenodo.json` added and Zenodo↔GitHub integration
  enabled, so tagged releases from this point on mint a citable DOI
  automatically.

### Fixed
- **Two stale test assertions** in `test_tools_file_browser_handlers.py`
  that predated the file browser's `start_dir` query parameter.
- **All 27 mypy errors** the repo's static-analysis check was reporting
  across 12 files (missing variable annotations, unguarded `Optional`
  results, a couple of same-function variable-name collisions, and a
  `Dict` invariance issue against `pyreadstat`'s stubs) — CI's mypy gate
  is green again, matching what the JOSS paper already claimed about it.
- **`CITATION.cff` was missing two of the paper's three authors** (Bernhard
  Weber, David Matischek) and had a stale version/date — now lists all
  three authors and stays in sync with the current release.

### Changed
- **`paper/paper.md` trimmed to clear JOSS's 750-1750 word limit**
  (~1831 words → ~1740), added a figure comparing PRISM's native survey
  layout to the BIDS `phenotype/` compatibility export, and removed three
  other figure assets that had no corresponding prose. Release version
  references across `paper.md`, `paper.bib`, and `CITATION.cff` now match
  the current tag.

## [1.18.1] - 2026-09-16

### Added
- **CLI commands for the remaining Studio actions**: `dataset rename-sessions`,
  `dataset renumber-runs`, `dataset undo`, `survey import-lsq`,
  `participants fix-bids`, and `recipes save` call the same backend code as the
  matching Studio buttons, so every non-Projects Studio action now has a CLI
  equivalent. The participants.tsv BIDS fix and the Recipe Builder save logic
  moved out of their Flask handlers into shared functions for this.

### Changed
- **New name for the PRISM acronym**: PRISM now stands for *Principled
  Research Information & Sidecar Model* (previously *Psychological Research
  Information System Model*), reflecting that the data-file + JSON-sidecar
  model is not specific to psychology. Updated in the README, docs, Studio
  specifications page, and generated methods text. The README, "What is
  PRISM?" page, CLI help and package descriptions now describe PRISM by its
  data-and-sidecar model instead of as a psychology-only tool, and new
  projects get the default description "A PRISM-compatible research dataset
  of data files with JSON sidecars."
  (the old default is still recognized as a placeholder).
- **Validator schema loading follows the rules file**: `load_all_schemas` now
  reads modality names and aliases from `entities.schema.json` instead of a
  hardcoded list, so adding a modality needs only a rules entry and a schema
  file.

### Fixed
- **"Fix participants.tsv for BIDS" reported an error after succeeding**: when it
  converted numeric sex codes, the response included a mapping with mixed
  number/text keys that Flask could not serialize, so Studio showed an error even
  though the file had already been fixed.
- **Windows first launch could show a connection-refused page**: the packaged
  app's window opened before Waitress finished starting, since Defender's
  real-time scan and SmartScreen reputation check on a brand-new, freshly
  installed exe can outlast the previous ~10s wait cap. The wait is now up to
  45s, and later launches (once Defender's verdict is cached) are unaffected.
- **Packaged Linux/macOS builds crashed on every page**: a recent PyInstaller
  packaging change to skip bundling the unused `pandas.tests` suite
  incidentally stopped `cmath` (a compiled stdlib module numpy/pandas need at
  runtime) from being bundled on Linux/macOS, breaking several Flask
  blueprints and the home page in frozen builds. Windows was unaffected since
  `cmath` is built into `python3.dll` there. `cmath` is now an explicit
  hidden import.

## [1.18.0] - 2026-08-12

### Added
- **Global default for export defacing confirmation mode**: the "ask before
  defacing on export" behavior is now configurable as a global default
  (Settings, saved via `/api/settings/global-library`) instead of only being
  set per project.
- **MRI-Lab Graz study application import, gated behind a toggle**: the
  "Import from study application (survey.json)" button on Create Project /
  Init-on-BIDS now only appears when `enable_study_application_import` is
  turned on in Global Settings (off by default) -- the format is specific to
  that lab's Pavlovia intake survey and isn't meaningful for external users.
- **Survey import accepts both old and new study-application formats**:
  `mapSurveyResponseToFormFields` now reads either the legacy Pavlovia field
  names (`PI_Name`, `Ethics`, `study_design: 'item2'`, `timespan.text1/2`)
  or the newer internal format (`pi_contact.pi_name`, `ethics_approved`,
  `study_design: 'longitudinal'`, `study_period.start_date/end_date`,
  `recruitment_method`, structured `inclusion_criteria`/`exclusion_criteria`),
  so imports from either export version prefill the project metadata form.
- **`ruff-security` CI check**: fast AST-based security linting (curated
  flake8-bandit rules via `ruff`) added to `tests/verify_repo.py` -- catches
  classes of issues bandit's medium+ severity gate misses (notably
  predictable-PRNG-in-ID-generation), backed by a ratcheting baseline so new
  findings fail CI immediately instead of joining a silent backlog.
- **Git-history secret scanning**: `tests/verify_repo.py` now also runs
  `gitleaks git` over full history, not just the working tree.

### Fixed
- **Anonymization pseudonyms were brute-forceable in deterministic mode**:
  each pseudonym's PRNG seed was derived from an unsalted hash of the
  plaintext participant ID, so anyone with a published "anonymized" dataset
  and this source code could recover every real ID. Deterministic IDs are
  now seeded via HMAC-SHA256 with a per-mapping secret key, persisted
  alongside the (already sensitive, "KEEP THIS FILE SECURE") mapping file --
  reproducible only for holders of that key.
- **Study-application author names were parsed in the wrong order**: names
  from MRI-Lab Graz study-application imports (`"First, Last"`) were parsed
  as CFF's `"Family, Given"` order, silently swapping first/last names on
  import. Also fixed `studyDescription` writing to the wrong form field, and
  loosened "required for CORE badge" fields (`Overview.Main`, most
  `Recruitment` fields) that didn't reflect actual requirements.
- **`get_json_hash()` always hashed empty content, not the file**: a broken
  `usedforsecurity` conditional passed the JSON content as the
  `usedforsecurity` keyword instead of as the hash's data argument, so every
  JSON file collided on the MD5 of `b""` -- silently breaking sidecar
  deduplication. Also cleared 22 other `ruff-security` findings (mostly
  false-positive hardcoded-secret/PRNG/URL-scheme warnings, now suppressed
  inline with justification).
- **Dataset fixer's rename action could fail on Windows**: switched
  `os.rename()` to `os.replace()` in `DatasetFixer._rename_file`, since
  `os.rename()` raises `FileExistsError` on Windows (unlike POSIX, which
  overwrites atomically) if the destination filename is already occupied --
  which can happen when two independently broken filenames are corrected to
  the same fixed name.

### Security
- Bumped `postcss`/`nanoid` to resolve a high-severity `npm audit` finding
  in `postcss` (path traversal via source-map auto-loading,
  GHSA-r28c-9q8g-f849).
- Bumped `cryptography`, `bidsschematools`, and `semgrep` dependency floors.

## [1.17.0] - 2026-07-22

This release is anchored by a production incident: registering nested
DataLad subdatasets on a large (150-subject, 340GB) real-world dataset
surfaced a chain of DataLad/git-annex reliability bugs (index-lock
collisions, timeout-orphaned locks, an unlocked-annex backlog, and a
silent git scoped-commit failure), all fixed here along with proactive
health checks so the same failure mode is caught early next time. Also
included: a BIDS `phenotype/` compatibility bridge, a declarative
entity/filename rules system that replaces several independently
hardcoded copies of the same suffix grammar, and recipe provenance
tracking.

### Added
- **BIDS `phenotype/` compatibility bridge**: an opt-in export flag
  aggregates `survey/` data into a vanilla BIDS `phenotype/` directory
  alongside PRISM's own layout; import fires automatically (with a
  non-blocking summary banner) when initializing a project from an
  existing BIDS dataset that already has a `phenotype/` directory.
  Deliberately a lossy escape hatch, not a first-class conversion path --
  PRISM's per-subject/session survey layout can express acquisition
  variants that a flat phenotype table cannot.
- **Recipe-computed derivative provenance**: `dataset_description.json`
  now carries the real PRISM version and refreshes its provenance fields
  on every recipe run (preserving user-edited fields like `Name`/
  `License`); each recipe also gets a `<recipe_id>_provenance.json`
  sidecar recording its exact input files (sha256-hashed) plus recipe
  id/version and timestamp. DataLad-tracked projects get a scoped
  `datalad save` covering the derivative output after scoring.
- **Declarative entity/filename rules**: validator suffix/entity
  patterns, rewriter constants, fix-hint text, and (as a follow-up)
  filename construction in the survey/biometrics/physio converters now
  all derive from one `app/schemas/stable/entities.schema.json`
  (compiled via `src/entity_rules.py`), instead of several independently
  hardcoded copies that could silently drift from each other.
- **Instrument registry**: `generate_instrument_registry.py` builds an
  `index.json` over survey instrument templates; `instrument_registry.py`
  loads and queries it, wired into the schema-sync CI check.
- **DataLad health checks**: proactive detection of stale
  `.git/index.lock` files (age-based) and a backlog of "unlocked"
  (materialized-as-real-files) annexed files above a threshold. Both
  surface a clear warning and block further mutation attempts up front,
  instead of every remaining subject in a batch silently failing through.
- **DataLad concurrency control**: DataLad-mutating operations on a
  project are now serialized against the frontend's own status-polling
  reads via a per-project lock, closing a class of `.git/index.lock`
  collisions seen in production on large multi-subject datasets.
- **Emergency-save recovery**: if a subject/entity rewrite fails partway
  through (some files already renamed on disk before the error), the
  batch now attempts an emergency `datalad save` and clearly reports
  "renamed but not committed -- needs manual review" instead of silently
  treating it the same as a failure that touched nothing. The batch stops
  rather than piling more unsaved renames onto an already-dirty worktree.
- **Bulk `scans.tsv` deletion**: removes every `*_scans.tsv` file across a
  project's superdataset and nested subject/derivatives subdatasets in
  one operation, with per-root commits and a final submodule-pointer
  update in the superdataset; holds the DataLad lock for the whole
  operation.
- **Remote folder browsing**: a "Browse..." picker for the rsync and
  DataLad-server destination fields lists/creates directories on an
  SSH-accessible remote server.
- **Plain (non-RIA) DataLad siblings**: DataLad Server push now supports
  plain SSH/local siblings in addition to RIA siblings.
- **rsync exclude patterns**: rsync server config now accepts and saves
  exclude patterns, forwarded on sync (falling back to saved patterns
  when not explicitly provided).
- **Export defacing controls**: a dedicated button to run `pydeface` on
  export copies, with a time-cost note in the confirmation dialog;
  defacing warnings now trigger regardless of the `scrub_mri_json` flag
  and respect subject/session exclusion filters.
- Push-server toggle and reworked export-section UI for configuring
  DataLad/rsync push destinations.
- Survey import from JSON to prefill the new-project form.
- Download endpoint for recipe output files.

### Changed
- Participants-mapping now returns detailed per-subject results and
  short-circuits early when a project has no subjects; UI reflects
  mapping results directly.
- Export metadata exclusion is now derived from the repository mode
  instead of a separate flag.
- Projects page: Share & Archive functionality split out into its own
  page.
- Setup script: improved package-manager detection and virtual-environment
  creation.
- CLI documentation, error codes, and schema versioning paths updated.

### Fixed
- `fixer.py`'s eyetracking suffix inference no longer misses the `_gaze`
  suffix.
- `MODALITY_PATTERNS` restricted to modalities that actually have real
  suffix grammar defined (was previously silently over-broad).
- `git commit -- <path>` (pathspec-scoped) can silently report "nothing
  to commit" on git 2.54.0 even with real staged changes for that path
  when a dirty submodule exists elsewhere in the repo; DataLad mutation
  commits are now unscoped and independently verified via
  `git diff-index` before and after, rather than trusting git's own
  return code/message.
- `datalad push -r` on a large recursive multi-dataset push can report
  failure with a 100%-clean, error-free log; push success/failure is now
  always independently verified against actual content presence rather
  than trusted at face value.

### Removed
- Deprecated DataLad/rsync server template sections superseded by the new
  push-server UI.

## [1.16.0] - 2026-07-05

This release moves the desktop app to a native-feeling window on every
platform and closes out a round of localhost-server hardening surfaced by a
full repo security assessment.

### Added
- **Native app window on Windows/Linux**: packaged builds now open PRISM
  Studio in a Chromium app-mode window (`--app=`) instead of relying on
  pywebview's native backends, which do not survive PyInstaller freezing
  reliably on those platforms. macOS keeps the pywebview/Cocoa native window.
- **Bundled pythonnet/clr_loader shims** for Windows pywebview builds.

### Security
- Session secret key is now a random value generated per launch instead of
  falling back to a hardcoded development key.
- Added a Host-header validation guard to reject DNS-rebinding requests
  against the local server when not running with `--public`.
- Filesystem-browsing endpoints (`/api/fs/browse`, `/api/browse-file`,
  `/api/browse-folder`) are now restricted to loopback requests regardless
  of `--public`, so remote clients can no longer enumerate the host's
  directory tree.
- Fixed a path-prefix bug where `/editor*` (not just `/editor` and
  `/editor/...`) bypassed the project-selection guard.
- Uncaught exceptions now exit with a non-zero status instead of always
  being reported as a clean exit via the `atexit` shutdown handler.
- `--force-clean-start` now warns explicitly before killing a process on the
  target port that isn't identifiable as a PRISM Studio instance.

### Changed
- CI now runs lint/ruff/mypy checks on every push and pull request, not only
  on manual workflow dispatch.

## [1.15.3] - 2026-05-27

This release consolidates the frontend structural-assessment hardening work,
expands export privacy protections, and tightens release-readiness validation.

### Changed
- **Specifications UI Harmonization**: Migrated the Specifications page to shared page-header/help-panel primitives and retained project-bound derivative-link wiring behavior with focused regression assertions.
- **Analysis Outputs UI Harmonization**: Migrated the Analysis Outputs (Recipes) page to shared page-header/help-panel primitives and added focused wiring assertions while keeping project-bound API fallback behavior unchanged.
- **Validation Results UI Harmonization**: Migrated the Validation Results page to shared page-header/help-panel primitives and added focused validator wiring assertions.
- **Projects UI Harmonization**: Migrated the Projects page to shared page-header/help-panel primitives while preserving preliminary-state and beginner-help workflows.
- **Validator Landing UI Harmonization**: Migrated the Dataset Validation landing page to shared page-header/section-card/help-panel primitives while preserving validation target and progress wiring.
- **Converter UI Harmonization**: Migrated the Converter page to shared page-header/help-panel primitives and added focused converter template wiring assertions.
- **Survey Library UI Harmonization**: Migrated the Survey Library page to shared page-header/help-panel primitives and added focused library workflow wiring assertions.
- **Shared Help-Panel Coverage Guard**: Added a regression test that enforces shared help-panel macro imports across harmonized top-level templates.
- **Workflow Wiring Test Realignment**: Updated stale frontend wiring assertions to match the current module split (projects selection/open/bootstrap and converter log-renderer), restoring broad wiring-suite green status.
- **Library Action Wiring Consolidation**: Moved Survey Library action handlers from inline template JavaScript to `static/js/library.js` and wired requests through shared relative-path API fallback behavior.
- **Frontend Assessment Phase Pivot**: Marked UI harmonization tranche complete in roadmap tracking and started Projects page structural assessment checkpoint documentation (Phase 1.2).
- **Validator Assessment Kickoff**: Started Phase 1.3 validator structural assessment documentation, including backend command ownership mapping, stability findings, and remediation slice acceptance criteria.
- **Results Assessment Kickoff**: Started Phase 1.4 results structural assessment documentation, including re-validation progress lifecycle findings and result-action state hardening slices.
- **Template Editor Assessment Kickoff**: Started Phase 2.1 template editor structural assessment documentation, including project-context race guardrails and safe-save/import contract slices.
- **Recipe Builder Assessment Kickoff**: Started Phase 2.2 recipe builder structural assessment documentation, including async stale-load guardrails and recipe save/compatibility contract slices.
- **Survey Customizer Assessment Kickoff**: Started Phase 2.3 survey customizer structural assessment documentation, including session-state hydration safeguards and project-bound export-copy guardrails.
- **Survey Generator Assessment Kickoff**: Started Phase 2.4 survey generator structural assessment documentation, including merged-library reload guardrails and customizer handoff payload contract slices.
- **File Management Assessment Kickoff**: Started Phase 2.5 file management structural assessment documentation, including multi-tool state isolation guardrails and preview-then-apply contract slices.
- **JSON Editor Assessment Kickoff**: Started Phase 3.1 JSON editor structural assessment documentation, including project-root sync safeguards and local-vs-project persistence contract slices.
- **Neurobagel Workflow Assessment Kickoff**: Started Phase 3.2 neurobagel workflow structural assessment documentation, including duplicate fetch ownership guardrails and preview-vs-saved schema state precedence slices.
- **Library and Library Editor Assessment Kickoff**: Started Phase 3.3 library/editor structural assessment documentation, including inline-editor fetch ownership guardrails and advanced JSON runtime dependency slices.
- **Specifications Assessment Kickoff**: Started Phase 3.4 specifications structural assessment documentation, including derivative-link state guardrails and route ownership consolidation slices.
- **PRISM App Runner Assessment Kickoff**: Started Phase 3.5 PRISM App Runner structural assessment documentation, including disabled-state contract guardrails and runner-control drift remediation slices.
- **Home Page Assessment Kickoff**: Started Phase 3.6 home-page structural assessment documentation, including route-policy guardrails and include-composition integrity slices.
- **Shared Module Assessment Kickoff**: Started Phase 4.1 shared-module structural assessment documentation, including API fallback policy, project-state precedence, and bounded polling contract slices.
- **Phase-Boundary Smoke Sweep Complete**: Executed consolidated post-checkpoint smoke validation across completed assessment suites (54 passed) and recorded baseline continuity in roadmap/tracker artifacts.
- **Neurobagel Fetch Ownership Unification**: Updated Neurobagel widget participant loading to use shared API fallback wiring and prevented global helper overwrite collisions in mixed runtime loading paths.
- **Library Editor Module Extraction**: Replaced inline Library Editor runtime script with `app/static/js/library_editor.js` and routed draft-save requests through shared relative-path API fallback wiring.
- **Library Editor Advanced-Mode Graceful Degrade**: Added explicit fallback behavior when JSONEditor CDN assets are unavailable (visible warning + disabled Advanced JSON tab) while preserving simple-mode save flow.
- **PRISM App Runner Stale-Control Cleanup**: Removed stale/non-rendered image-scan control branches from app-runner frontend wiring and tightened browse-kind handling with dedicated regression assertions.
- **PRISM App Runner Disabled-State Frontend Guarding**: Added explicit frontend disabled-state guards (including startup profile-fetch suppression) so UI runtime behavior stays aligned with disabled HTML/API contracts.
- **Shared Module Contract Coverage Hardening**: Added focused shared-module wiring coverage for API fallback policy, project-state precedence, and job-polling retry/timeout/abort bounds.
- **Validator/Results Abortable Polling Hardening**: Added explicit abortable polling session contracts for validator and re-validation progress loops to prevent stale overlapping updates across reconnect/navigation edges.
- **Validator Target/Request Assembly Consolidation**: Added canonical validator request-option resolvers and shared form-data assembly helpers across current-project, server-folder, and upload validation starts.
- **Results Action-State Contract Hardening**: Added logic-level result-action lock guards (click/keyboard prevention) so interaction blocking is enforced independently of CSS pointer styling.
- **Recipe Export Regression Repair**: Fixed backend recipe export contracts for merge-all score prefixing, participant-column propagation in per-recipe/combined outputs, and SAV sociodemographic measure/type handling.
- **Phase-Boundary Coverage Closeout**: Restored full-suite green state after Priority 1.36 remediation tranche closeout (`./rtk coverage`: 2206 passed, 3 skipped).
- **Export Privacy Hardening (Priority 3 Slice A)**: Added export-time MRI sidecar sensitive-tag scrubbing plus `.nii.gz` GZIP header normalization (cleared `MTIME`/`FNAME`) and wired this behavior through the projects export scrub option.
- **Export Privacy Regression Coverage Expansion**: Added focused export tests for root-level `.nii.gz` header cleaning and explicit no-clean behavior to protect header-preservation defaults.
- **Defacing Confirmation Lifecycle Coverage**: Added an integration test that validates global default, project override, and reset-to-inherited behavior across the public export settings and project-preferences APIs.

## [1.15.2] - 2026-04-28

This release focuses on workflow reliability across project open/validate flows,
state continuity between pages, and clearer user feedback in everyday operations.
It also expands conversion/export capabilities and strengthens packaged runtime confidence.

### Added
- **Project-Open Safety Net**: Added validate-on-load routing for explicit and recent project open actions, plus clearer no-project guidance on tool pages.
- **Cleaner Data and Template Operations**: Added file-management delete support with preview/filtering controls and template-editor item deletion support.
- **Broader Export and Survey Coverage**: Added project export output-folder preferences, project-structure filtering controls, defacing/MRI JSON scrub reporting, and structured survey modality handling.
- **Interop and Runtime Confidence**: Added modality-aware BIDS entity rewriting support and expanded smoke/runtime capability checks for packaged flows.

### Changed
- **One Project Context Across Tools**: Standardized explicit project-path targeting and API fallback behavior across converter, survey export/customizer, JSON editor, specifications, file management, recipe builder, and related handlers.
- **More Predictable Project Lifecycle UX**: Projects page now preserves active project context by default, while open-project flows validate earlier and communicate status more clearly.
- **Stale-Asset Prevention**: Added static asset version tokens and no-store static response headers to prevent stale JS/CSS after updates.
- **Sharper Validation Readability**: Improved mode-specific validation wiring (BIDS/PRISM), issue grouping, modality handling, and runner warning clarity in result/reporting flows.

### Fixed
- **Resume Mismatch Guardrails**: Fixed stale validation resume state by enforcing target-context compatibility before auto-resume and clearing incompatible payloads.
- **Recent Project Robustness**: Fixed transient recent-project API failure handling to avoid over-pruning valid recent entries.
- **Session Registration Visibility**: Fixed silent converter session-registration failures by surfacing warnings to UI logs/events.
- **Handler Input Safety**: Fixed several null/invalid JSON payload and project-path edge cases across web handlers and action routes.
- **Windows Build UX Alignment**: Fixed local Windows build helper output guidance to reference `PrismStudio` paths/executable names.

## [1.15.1] - 2026-04-14

### Added
- **Project Runtime Capability Checks**: Added runtime capability endpoint coverage for project selection checks, including explicit pyreadstat support detection in packaged app smoke probes.
- **PRISMMETA Code Mapping in Import**: Added embedded PRISMMETA CodeMap support in the import pipeline for reversible LimeSurvey code sanitization and improved template matching.
- **Project Save UX and Search APIs**: Added top action buttons, project save/status updates, recruitment location search wiring, and improved folder browsing/file picker behavior.

### Changed
- **Metadata Save and Validation Flow**: Refined preliminary save behavior for incomplete metadata, participant validation rules, and project creation flow feedback.
- **Template and Conversion Wiring**: Improved template-version override persistence, shared participant-ID selection helpers, and recipe output labeling for analysis exports.
- **Release Artifact Naming**: Standardized internal release artifact naming and upload conventions across Windows, macOS, and Linux build jobs.

### Fixed
- **Projects Accessibility and Error Safety**: Escaped user-facing HTML in feedback surfaces and improved keyboard access on collapsible project UI controls.
- **Validation Initialization**: Restored required-field validation styling and explicit initialization paths in project validation front-end wiring.
- **Repository Hygiene**: Removed outdated example import Excel files and reorganized documentation for clearer release-facing structure.

## [1.15.0] - 2026-04-11

### Added
- **Survey Versioning Workflows**: Added multi-version survey detection, normalization, persistence, and selection across project registration, conversion, and template handling.
- **Run-Aware Survey Conversion**: Added run-entity support across survey conversion and wide-to-long workflows, including alphanumeric run handling and improved output naming.
- **Recipe Builder Expansion**: Added recipe builder coverage checks, global library inclusion, richer item metadata, export anonymization, and minimum-valid score handling.
- **LimeSurvey Tooling**: Added questionnaire preview improvements, Word export, separate system-variable outputs, and stronger multi-version import handling.
- **Release Smoke Coverage**: Added packaged app smoke tests and endpoint probes to tagged build workflows.

### Changed
- **Dedicated Terminal Behavior**: Refactored dedicated terminal relaunch logic into safer helpers and changed the dedicated startup terminal default to opt-in.
- **Participants and Metadata Handling**: Improved participant ID normalization, preview behavior, output shaping, and metadata handling across conversion flows.
- **Documentation Coverage**: Expanded beginner-help, import, and LimeSurvey workflow documentation with clearer step-by-step guidance and updated screenshots.

### Fixed
- **Startup and Port Reliability**: Fixed Windows packaged startup/relaunch edge cases, dedicated terminal recursion guards, and PRISM Studio port conflict handling.
- **LimeSurvey Compatibility**: Fixed LimeSurvey 6.x import parsing, system column detection, template fallback behavior, and run-suffix matching.
- **Conversion and Export Edge Cases**: Fixed SPSS export naming/sanitization, survey template encoding issues, and several survey/participants conversion edge cases.
- **UI and Release Robustness**: Fixed toolbar/search alignment issues and strengthened packaged web app endpoint availability checks.
- **Windows Packaged Startup Reliability**: Replaced fragile nested `cmd /c start ... cmd /k ...` relaunch with a safer `cmd.exe /k` command path and explicit environment handoff, preventing malformed command execution on paths with spaces/parentheses.
- **Windows Relaunch Guarding**: Enforced no-relaunch guard argument injection (`--no-dedicated-terminal`) in relaunch command generation to prevent terminal recursion.
- **Settings Surface for Terminal Launch**: Added dedicated terminal setting API and Projects -> Global Settings toggle so users can switch behavior without CLI flags.

## [1.14.0] - 2026-03-24

### Added
- **Wide-to-Long Conversion**: Added CLI-backed wide-to-long conversion with exact session indicator matching for longitudinal survey exports.
- **macOS First Launch Helpers**: Added `Prism Studio Installer.app` and `Open Prism Studio.command` to macOS release bundles to handle quarantine and first-launch friction more reliably.
- **Release Awareness in UI**: Added latest GitHub release detection and update availability display in the web interface.
- **Batch Conversion Cancellation**: Added cancellation support for environment and physio batch conversion jobs.
- **Homebrew Distribution Support**: Added Homebrew cask metadata and checksum update tooling for macOS distribution.
- **Dedicated App Launch Terminal**: Added dedicated terminal support for application launch flows.

### Changed
- **macOS Release Flow**: Clarified installer naming and first-launch documentation for distributed macOS bundles.
- **Project Path Normalization**: Improved canonical project path handling across app launch and project workflows.
- **CI Runtime Compatibility**: Updated GitHub Actions runtime settings and action versions used in release workflows.

### Fixed
- **Release Artifacts**: Corrected build workflow artifact names for generated release assets.
- **Neurobagel Annotation**: Preserved source level keys without auto-recoding during annotation export.

## [1.13.1] - 2026-03-23

### Added
- **Bundle Smoke Tests**: Added CI smoke tests for bundled imports to verify packaged application integrity after build.
- **Path Resolution Improvements**: Enhanced canonical path resolution and user settings handling for packaged app startup.

### Changed
- **Code Maintenance**: Refactored application structure for readability and maintainability in packaging-related paths.

### Fixed
- **Windows Packaged Startup**: Fixed startup import recursion in packaged Windows builds and restored the tools blueprint.
- **Participants Conversion**: Preserved participant source values by disabling unintended auto-recoding through value mappings.
- **Dependencies and Typing**: Bumped `pydicom` for security maintenance and resolved mypy issues in conversion handlers.

## [1.13.0] - 2026-03-20

### Changed
- **Dependency Structure**: Restructured requirements into three tiers (`requirements-runtime.txt`, `requirements-optional.txt`, `requirements-docs.txt`) for cleaner builds and reduced release artifact size. GitHub build workflow now uses runtime-only dependencies, cutting bundle size by ~30-50%.
- **Recipe Export Formats**: Removed R/feather export option (now supporting CSV, XLSX, and SPSS formats only).

### Added
- **PyInstaller Safeguards**: Added explicit exclude directives to prevent optional and documentation packages from being accidentally bundled in release builds.

### Fixed
- **Build Efficiency**: PyInstaller now consumes runtime-only dependencies, significantly reducing standalone application size on all platforms (Windows, macOS Intel/Apple Silicon, Linux).

## [1.12.8] - 2026-03-17

### Fixed
- **Release Packaging Names**: Updated GitHub Actions archive steps to package `PrismStudio` outputs (`PrismStudio.app`, `dist/PrismStudio`, `dist/PrismStudio.exe`) after the app rename from `PrismValidator`, restoring successful tagged builds across macOS/Windows/Linux.

## [1.12.7] - 2026-03-17

### Added
- **CSV/TSV Manual Separator Control**: Added selectable delimiter handling for participant and survey conversion flows in the web interface, including support for comma, semicolon, tab, and pipe.

### Changed
- **Tabular Import Robustness**: Improved shared delimiter normalization and parsing flow across conversion endpoints for more reliable CSV/TSV ingestion.

### Fixed
- **Intel macOS Release Builds**: Stabilized x86_64 builds on `macos-15` by adding Rosetta/x86 runtime preparation and explicit Intel execution paths in CI, restoring successful tagged multi-platform release runs.

## [1.12.6] - 2026-03-17

### Added
- **Participants Conversion**: Expanded participants preview and conversion workflow with support for user-defined columns and richer mapping control.
- **Survey Recipes**: Improved recipe handling by copying only matched survey recipes and auto-filling required missing fields.

### Changed
- **Participants Conversion Refactor**: Removed legacy value-rewrite mapping paths and aligned participants conversion/UI behavior with the updated mapping model.

## [1.12.5] - 2026-03-16

### Fixed
- **CI**: Restored Intel macOS release builds on `macos-15` by running the x86_64 job under Rosetta with x64 Python while keeping the native Apple Silicon build.

## [1.12.4] - 2026-03-16

### Changed
- **CI**: Dropped Intel macOS build. GitHub retired `macos-13` Intel runners and `universal2` is not feasible without fat-binary dependencies. macOS build now produces a native Apple Silicon (`arm64`) binary on `macos-15`.

## [1.12.3] - 2026-03-16

### Fixed
- **CI**: Replaced separate Intel/Apple Silicon macOS builds with a single `universal2` build on `macos-15`. Resolves dylib crash caused by Python 3.10.20 being compiled for macOS 15.7 while running on macOS 14 runners. The universal binary runs natively on both Intel and Apple Silicon.

## [1.12.2] - 2026-03-16

### Fixed
- **CI**: Fixed Intel macOS build runner (switched to `macos-14` with x64 Python under Rosetta 2); opted into Node.js 24 for all GitHub Actions steps.

## [1.12.1] - 2026-03-16

### Fixed
- **Release Verification Gate**: Adjusted test session key setup in project lifecycle handler tests to avoid false-positive secret detection during repository release checks.

## [1.12.0] - 2026-03-08

### Changed
- **Scripts Canonicalization**: Reorganized utility scripts into domain folders (`scripts/ci`, `scripts/data`, `scripts/dev`, `scripts/maintenance`, `scripts/release`, `scripts/setup`) and updated internal docs/examples to canonical paths.
- **Setup Test Script Placement**: Moved setup-related test utilities to `scripts/ci/` and retained setup-path compatibility wrappers for transition.
- **Procedure Validation Session Source**: Session existence checks now rely only on on-disk dataset structure (`sub-*/ses-*`). `PRISM702` is deprecated and retained only for backward compatibility in the issue catalog.

### Added
- **Wrapper Retirement Playbook**: Added `docs/WRAPPER_CLEANUP_CHECKLIST.md` with explicit exit criteria, removal sequence, validation commands, and rollback plan for controlled wrapper removal.
- **Scripts Inventory Guide**: Added `scripts/README.md` to classify active script domains (`build`, `ci`, `setup`) versus `future_feature` and `_archive` paths after cleanup.

### Removed
- **Legacy Root Script Wrappers**: Removed old root-level `scripts/*.py|*.sh|*.bat|*.ps1` wrappers and standardized execution on canonical script locations under `scripts/{ci,data,dev,maintenance,release,setup}`.

## [1.11.0] - 2026-02-26

### Added
- **Examples in Build Distribution**: Examples folder now included in PyInstaller bundles for Windows/macOS/Linux distributions. Users get sample datasets immediately upon extraction.
- **Decimal Separator Support**: Enhanced numeric parsing to better support different decimal separators in survey data and participant information across locales.

### Fixed
- **Settings Management**: Corrected last project path and name persistence in application settings.
- **AND Export Metadata**: Fixed date format handling in AND export for better compatibility with external tools.

## [1.10.1] - 2026-02-25

### Fixed
- **Logo Display in Executable**: Added PRISM logo to `app/static/img/` to ensure it displays correctly in bundled Windows executable. The logo now resolves from the bundled static assets rather than requiring parent directory traversal.

## [1.10.0] - 2026-02-25

### Added
- **Survey Customizer — LimeSurvey Survey Settings**: New collapsible accordion with three sections for LimeSurvey-specific survey configuration (closes #9):
  - **Text & Messages**: Welcome message, end message, end URL, and end URL description with template dropdowns (Standard, Academic, Brief for welcome; Standard, Academic, Brief, Redirect for end message).
  - **Data Policy / Ethics**: Enable data policy toggle, policy notice with 5 consent templates (Standard Ethics, GDPR Data Protection, Anonymous Survey, Longitudinal Study, Minimal), policy error message, and checkbox label.
  - **Presentation & Navigation**: 14 survey-level settings including progress bar, backward navigation, question index, group info display, question numbering, "no answer" option, on-screen keyboard, print answers, auto-redirect, and public statistics/graphs.
- **Survey Customizer — Text Templates**: Built-in HTML templates for welcome messages, end messages, and data policy consent text with `[BRACKET]` placeholders for easy customization.
- **Template Editor — Language Overview Bar**: Shows detected languages, primary language badge, and warning indicator when `Technical.Language` mismatches content. "Add Language" and "Remove Language" buttons batch-update all question Descriptions and Levels consistently.
- **Template Editor — Preview Tab**: New "Preview" tab renders questions as a mock survey form with language switcher. Missing translations highlighted with warning styling. Shows Reversed/Required badges and response options (radio buttons or text input).
- **Language Consistency Validation**: Backend `_validate_language_consistency()` detects fake translations (identical content across languages), inconsistent language keys across items, `Technical.Language` vs content key mismatches, and complementary/disjoint language sets. All warnings shown during template validation without blocking saves.

### Fixed
- **Template Editor — Global Template Access**: Fixed `initializeLibraryPath()` incorrectly setting the library path to project directory, which caused `refreshTemplateList()` to use the non-merged API and hide global templates. Now uses merged API when a project is active, showing both `[Global]` and `[Project]` templates.

## [1.9.2] - 2026-02-05

### Security
- **MD5 Hash Security**: Fixed all MD5 hash usage by adding `usedforsecurity=False` parameter (HIGH severity - Bandit B324). MD5 is only used for generating short identifier suffixes, not for cryptographic purposes.
- **XML Parsing Vulnerability**: Replaced insecure `xml.etree.ElementTree` with `defusedxml` to protect against XML bomb attacks (MEDIUM severity - Bandit B314, B405, B408, B318).
- **Code Injection Prevention**: Added explicit `# nosec B307` annotations to sandboxed `eval()` calls that use restricted SAFE_GLOBALS dictionary for formula evaluation in survey recipes.

### Changed
- **Security Documentation**: Added clarifying comments for temp directory usage patterns to document that they are read-only validation operations.

### Fixed
- **Import Safety**: Updated XML imports in pavlovia.py, limesurvey_exporter.py, and prism_to_limesurvey.py to use defusedxml with safe fallbacks.
- **Code Quality**: Applied Black formatting and Ruff linting fixes across codebase.

## [1.9.1] - 2026-01-21

### Fixed
- **Windows Stability**: Additional Windows-specific stability improvements and bug fixes.

## [1.9.0] - 2026-01-21

### Added
- **Cross-Platform**: Native folder picker for Windows and Linux using tkinter with graceful fallbacks.
- **Windows Support**: Platform-specific browser launching with Windows fallback (cmd /c start).
- **Logging**: Comprehensive logging system for compiled Windows builds (prism_studio.log in user home directory).
- **Windows UI**: Startup notification dialog showing application URL when browser doesn't auto-launch.
- **Code Signing**: Integrated free SignPath.io code signing for Windows executables in GitHub Actions.
- **Path Handling**: Added Windows-specific temp path recognition in error messages.
- **Error Feedback**: Enhanced error alerts for failed folder picker operations in all templates.
- **Documentation**: Added comprehensive cross-platform development guides (CROSS_PLATFORM.md, DEVELOPING_FOR_WINDOWS_ON_MACOS.md, CODE_SIGNING_SETUP.md).
- **Setup Scripts**: Added tkinter availability checks with installation instructions in setup.ps1 and setup.sh.

### Changed
- **Folder Picker**: Improved platform detection and error handling in /api/browse-folder endpoint.
- **Windows Compatibility**: All templates (projects.html, recipes.html, survey_generator.html, converter.html) now show error messages when folder picker fails.
- **Build Workflow**: GitHub Actions now automatically signs Windows executables when SignPath credentials are configured.

### Fixed
- **Windows Paths**: Removed all hardcoded Unix paths (/Users/karl/work/) from codebase.
- **Temp Paths**: Fixed Windows temp directory patterns in path_utils.py (\Temp\, \AppData\, C:\Users).
- **Browser Launch**: Fixed browser not opening on Windows compiled version.
- **Silent Errors**: Fixed folder picker failing silently without user feedback.
- **Console Output**: Fixed missing console output in Windows compiled builds using log redirection.

### Security
- **Code Signing**: Windows executables are now digitally signed by trusted CA (SignPath) for IT department compliance.

## [1.8.1] - 2026-01-15

### Fixed
- **Build**: Fixed PyInstaller `--add-data` syntax error on Unix-based systems.
- **Build**: Corrected `--target-architecture` flag for macOS Silicon builds.
- **Build**: Fixed missing icon source path in build script.

## [1.8.0] - 2026-01-15

### Added
- **Project Tab**: Enhanced participants.json management with required field highlighting and star indicators.
- **NeuroBagel Widget**: Improved error handling instructions when the widget cannot be loaded.
- **CI/CD**: Added multi-platform build support for macOS (Intel/Silicon), Linux, and Windows in GitHub Actions.
- **Conversion**: Added file head preview in terminal and logs for TSV/CSV debugging to help diagnose delimiter issues.

### Changed
- **UI**: Removed confusing red error styling for mandatory fields in Project Tab.
- **Workflow**: Updated build pipeline to generate specific artifacts for different architectures.

## [1.7.1] - 2026-01-12

### Added
- **Custom Recipes**: Added support for custom recipe folders in survey and biometrics commands.
- **Project UI**: Added dataset description API endpoints and metadata management.
- **Converter UI**: Option to save conversion outputs directly to the project.
- **Logging**: New logging helper for file previews and streamlined log processing in the converter UI.

### Changed
- **BIDS Compatibility**: Enhanced `.bidsignore` rules and integrated automatic updates during survey conversion.
- **Refactoring**: Updated imports in the web module for improved organization.

### Removed
- **Examples**: Removed outdated example files.

## [1.7.0] - 2026-01-12

### Added
- **Workshop Materials**: New PRISM workshop exercises and materials for data conversion, metadata creation, and SPSS export.
- **Alias Support**: Implemented `AliasOf` and `Aliases` resolution in sidecar data and schemas for better handling of redundant definitions.
- **UI Enhancements**: Added server shutdown functionality and quit button in the Web UI.
- **Project Management**: Enhanced project selection enforcement and project management workflows.

### Changed
- **Validation**: Enhanced validation logic and reporting for `eyetracking`, `physiological`, `func`, and `eeg` modalities.
- **Reporting**: Improved dataset statistics and task reporting in summaries.
- **Architecture**: Refactored survey recipes and core code structure for improved maintainability and readability.
- **Logic**: Updated `participants.json` resolution logic to be more robust across modules.

## [1.6.6] - 2026-01-02

### Changed
- **Documentation**: Updated ReadTheDocs specifications with new schema keys and features.
- **Consistency**: Synchronized version numbers across all project files (`codemeta.json`, `CITATION.cff`, etc.).

## [1.6.5] - 2025-12-25

### Added
- **Template Editor (Web UI)**: Create and edit Survey/Biometrics JSON templates with schema-derived field help.
- **Value-only editing**: Keys are fixed; users edit values via form controls (no raw JSON/brackets for typical fields).
- **Item workflows**: Add/select items (questions/metrics), edit per-item fields, validate, and download templates.

## [1.6.2] - 2025-12-24

### Added
- **Biometrics Support**: Enhanced biometrics conversion and validation UI.
- **Methods Boilerplate**: Added API endpoint and UI for generating methods boilerplate text.
- **Internationalization**: Enhanced metadata structure for internationalization support.
- **Build Tools**: Added macOS build script and enhanced Windows build version metadata.
- **Schemas**: Added new PRISM schemas and example templates for survey and biometrics.

### Changed
- **Refactoring**: Improved output directory handling and validation for survey and biometrics imports.
- **Demo Data**: Restructured demo dataset paths and related scripts.

## [1.6.1] - 2025-12-22

### Added
- **Survey Generator UI**: Added display of response scales (levels), units, and value ranges for items in the Survey Export tool.
- **Metadata Extraction**: Enhanced template info extraction to include item-level metadata (Scale, Units, Min/Max values).
- **Rebranding**: Renamed repository to `prism-studio` and updated all internal/external references.

### Fixed
- **Version Consistency**: Synchronized version numbers across `setup.py`, `src/__init__.py`, `prism.py`, and API endpoints.
- **Documentation**: Updated all documentation links and script names to reflect the new `prism-studio` branding.

## [1.6.0] - 2025-12-20

### Added

#### Survey Data Processing (PRISM Studio)
- **Survey import wizard** with TSV/CSV/Excel support
- **Library-based conversion** using template JSON schemas
- **Automatic participant detection** from data columns
- **Value validation** against library definitions (min/max/levels)
- **Missing value handling** with configurable strategies
- **Detailed import logs** with row-by-row feedback

#### Derivatives System
- **Survey scoring recipes** in JSON format (`derivatives/surveys/*.json`)
- **Reverse coding** support for inverted items
- **Subscale computation** (sum, mean methods)
- **Multi-format export**: CSV, Excel (with Codebook sheet), SPSS (.save), R/Feather
- **Rich metadata in exports**: Variable labels, value labels, score details
- **Codebook generation**: JSON and TSV codebooks with full documentation
- **Participant variables merge**: Age, sex, education included in derivatives

#### PRISM Naming Conventions
- **Strict suffix validation** for survey (`_survey`) and biometrics (`_biometrics`)
- **Physio and eyetrack suffixes** added to BIDS regex
- **Task-based sidecar naming** (`task-<name>_survey.json`)

#### Structured Issue System
- **PRISM error codes** (PRISM001-PRISM9xx) with severity levels and categories
- Error categories: dataset structure, file naming, sidecar/metadata, schema validation, content validation, BIDS compatibility, plugin errors
- Comprehensive `src/issues.py` module for consistent error reporting
- Updated `docs/ERROR_CODES.md` with complete error code reference

#### Output Formats
- **JSON output** (`--json`, `--json-pretty`) for CI/CD integration
- **SARIF format** (`--format sarif`) for GitHub Code Scanning
- **JUnit XML** (`--format junit`) for test runners
- **Markdown** (`--format markdown`) for documentation
- **CSV export** (`--format csv`) for spreadsheet analysis
- Output file redirection (`-o`, `--output`)

#### Auto-Fix System
- **Automatic fixing** of common issues (`--fix`)
- **Dry-run mode** (`--dry-run`) to preview fixes
- **Fixable issues**: missing dataset_description.json, missing sidecars, .bidsignore updates
- List all fixable issues (`--list-fixes`)

#### Plugin System
- **Custom validators** via Python plugins in `<dataset>/validators/`
- **Plugin template generator** (`--init-plugin <name>`)
- **Plugin discovery** and loading (`--list-plugins`)
- **Plugin disable flag** (`--no-plugins`)
- Context-aware API with access to files, subjects, modalities

#### REST API
- **Blueprint-based API** at `/api/v1/`
- Endpoints: `/health`, `/schemas`, `/schemas/<version>`, `/validate`
- JSON request/response format
- Async validation with progress tracking

#### New Schemas
- **Physiological (physio)** schema: ECG, EDA, respiration, PPG, EMG support
- **Eyetracking** schema: gaze tracking, fixations, saccades

#### Survey Library
- **Bilingual survey templates** (German + English in single JSON)
- **i18n system** for compile-time language selection
- Surveys: PHQ-9, GAD-7, PSS-10, WHO-5, Rosenberg, MAIA, PSQI, BDI, DANCEQ, HFerst, GoldDSI
- Migration tools: `prism_tools.py survey i18n-migrate` and `i18n-build`

#### Project Configuration
- **`.prismrc.json`** project config file support
- Settings: default schema version, output format, strict mode, ignored patterns
- Per-dataset configuration

#### Testing
- **pytest unit tests** covering core functionality
- Test coverage for issues, validators, config, formatters
- Demo folder used for integration testing

#### Web Interface Enhancements
- **Derivatives page** with terminal output log
- **Progress tracking** with percentage and current file
- **Navbar links** to Derivatives and ReadTheDocs
- Server-Sent Events for real-time updates
- API blueprint integration

### Changed
- Renamed entry script to `prism-studio.py`
- CLI now uses structured error codes instead of free-form messages
- Validation results include severity levels (error, warning, info)
- Improved error messages with fix hints

### Fixed
- Fixed `.gitignore` to properly track test files
- Fixed modality patterns to include JSON sidecars for physio/eyetrack
- Fixed BIDS regex to accept physio, eyetrack, events suffixes

---

## [1.0.0] - 2025-10-09

### Added - Major Release 🎉

This is the first major release of PRISM with comprehensive features for validating psychological research datasets.

#### Schema Versioning System
- **Docker-like schema versioning** (`stable`, `v0.1`, etc.)
- `--schema-version` CLI flag to specify validation schema version
- `--list-versions` command to display available schema versions
- Schema version selector in web interface (dropdown menu)
- Version information included in all validation results
- Automatic version normalization (supports both `0.1` and `v0.1` formats)
- Default to `stable` version when not specified
- Comprehensive documentation for schema versioning

#### Web Interface Improvements
- Schema version dropdown in upload form
- Schema version selector for local folder validation
- Updated results page to display schema version used
- Improved logo display with correct aspect ratio
- Enhanced user experience with clear version selection

#### Core Features
- Multi-modal validation support (image, movie, audio, EEG, eye-tracking, behavior, physiological)
- BIDS-inspired filename validation
- JSON schema validation for metadata files
- Cross-subject consistency checking
- Comprehensive validation reports
- Support for session-based and direct subject organization
- Local folder validation (no upload required)
- DataLad-style upload (metadata only, placeholders for large files)

#### Documentation
- Added `SCHEMA_VERSIONING_GUIDE.md` - Complete user guide
- Added `SCHEMA_VERSIONING_IMPLEMENTATION.md` - Technical details
- Added `SCHEMA_VERSIONING_QUICKREF.md` - Quick reference
- Added `SCHEMA_VERSIONING_COMPLETE.md` - Implementation summary
- Added `SCHEMA_VERSIONING_CHECKLIST.md` - Development checklist
- Added `SCHEMA_VERSIONING_VISUAL.md` - Visual documentation
- Updated README.md with versioning information

#### Infrastructure
- Created `schemas/stable/` directory for stable schema version
- Created `schemas/v0.1/` directory for version 0.1
- Enhanced `schema_manager.py` with version-aware loading
- Updated `runner.py` to support schema version parameter
- Improved web interface validation workflow

### Changed
- Updated main validator to accept `schema_version` parameter
- Modified web interface to pass schema version through validation pipeline
- Enhanced templates with schema version UI elements
- Updated README with new features and examples

### Technical Details
- Python 3.10+ compatible
- Flask-based web interface
- JSON Schema validation
- Cross-platform support (Windows, macOS, Linux)
- Zero-dependency validation core

### Migration Guide
For existing users:
- No breaking changes - all existing code continues to work
- Default behavior uses `stable` schema version
- Explicitly specify version only if needed for specific use cases
- See `docs/SCHEMA_VERSIONING_GUIDE.md` for detailed migration instructions

---

## Release Notes

### v1.0.0 Highlights

🎉 **First Major Release** - PRISM is now production-ready!

**Key Features:**
- ✅ Schema versioning system (Docker-like)
- ✅ Web interface with schema selection
- ✅ Command-line tools with version support
- ✅ Comprehensive validation for psychological datasets
- ✅ Complete documentation suite

**What's Next:**
- Schema diff utilities
- Auto-migration tools
- Enhanced modality support
- CI/CD integration examples

### Acknowledgments
- Developed at **MRI-Lab Graz**, University of Graz
- Maintained by **Karl Koschutnig**
- Built for the research community ❤️

### Links
- [GitHub Repository](https://github.com/MRI-Lab-Graz/prism)
- [Documentation](https://github.com/MRI-Lab-Graz/prism/tree/main/docs)
- [Schema Versioning Guide](https://github.com/MRI-Lab-Graz/prism/blob/main/docs/SCHEMA_VERSIONING_GUIDE.md)

---

[1.0.0]: https://github.com/MRI-Lab-Graz/prism/releases/tag/v1.0.0

## [1.3.0] - 2025-11-28

### Changed
- **Project Rename**: Renamed project from `prism-studio` to `prism`.
- **Repository Restructuring**: Moved helper scripts to `helpers/` directory.
- **Documentation**: Updated all documentation to reflect the new name.
