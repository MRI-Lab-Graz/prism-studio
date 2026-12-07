# LimeSurvey Integration

PRISM Studio provides a complete, bidirectional integration with [LimeSurvey](https://www.limesurvey.org/) — from designing questionnaires and exporting them as ready-to-use LimeSurvey surveys, to importing response data and preserving all system metadata in a BIDS-compatible structure.

## Supported LimeSurvey Versions

PRISM Studio supports LimeSurvey **5.x** and **6.x**. Surveys are always exported in
that format (there is no version setting). LimeSurvey 3.x/4.x is no longer supported.

| Feature | LS 5.x | LS 6.x |
|---------|--------|--------|
| Basic import/export | Yes | Yes |
| Multi-language support | Yes (localization tables) | Yes (localization tables) |
| Question attributes | Yes | Yes |
| Timing data extraction | Yes | Yes |
| Per-question timing | Yes | Yes |
| Metadata preservation | Yes | Yes |

## End-to-End Workflow

The typical workflow for using LimeSurvey with PRISM looks like this:

```
1. Select templates in PRISM Studio
       ↓
2. Customize & configure survey settings
       ↓
3. Export as .lss file
       ↓
4. Import .lss into LimeSurvey
       ↓
5. Adjust settings in LimeSurvey (if needed)
       ↓
6. Activate survey & collect data
       ↓
7. Export responses from LimeSurvey (.lsa or .csv)
       ↓
8. Import responses into PRISM Studio
       ↓
9. PRISM creates BIDS-compatible dataset
```

Each step is described in detail below.

## Step 1: Selecting Templates

Navigate to **Derivatives > Survey Export** to select questionnaires from the PRISM template library.

*The Survey Export page has the target tool and language settings at the top, the list of templates below and the export buttons at the bottom.*

**Configure the export settings:**

- **Target Tool**: LimeSurvey (default)
- **Base Language**: The primary survey language (EN or DE)
- **Export Languages**: Check additional languages for multilingual surveys

**Select templates** by checking one or more questionnaires from the list. For each selected template, you can set the **Run** number (for repeated administrations, e.g., pre/post design):

*Each ticked questionnaire shows its Matrix and Global options and a run number field.*

Each template shows:
- Item count and available languages (DE/EN badges)
- Question type (Matrix, List, etc.)
- Source (Global library or Project library)

```{tip}
Use the search bar to filter templates by name, abbreviation, or description.
```

## Step 2: Customize & Export

You have two export options:

- **Quick Export (.lss)**: Downloads the `.lss` file immediately with default settings
- **Customize & Export**: Opens the Survey Customizer for detailed configuration

*Below the template list are the buttons Boilerplate, Quick Export (.lss) and Customize & Export.*

### The Survey Customizer

The Customizer is the recommended path for production surveys. It provides full control over the survey structure and LimeSurvey-specific settings:

*The Customizer shows the Groups panel on the left (one entry per loaded template, drag to reorder), the questions of the selected group with matrix grouping on the right, and the export settings below.*

#### Question Group Management
- **Reorder groups** via drag-and-drop on the left panel
- **Add/rename/remove** question groups (pencil and trash icons)
- **Reorder questions** within each group
- **Run numbers** are shown per group (e.g., "Run 1", "Run 2", "Run 3" for repeated measures)

#### Per-Question Settings
Click the **gear icon** (LS) on any question to expand the LimeSurvey tool settings panel:

*The settings panel of one question holds the question type override, CSS class, relevance equation, help text and display columns.*

For each question, you can configure LimeSurvey-specific properties:

| Setting | Description | When to use |
|---------|-------------|-------------|
| **Question Type** | Override auto-detected type (Radio, Dropdown, Matrix, Numerical, Text, etc.) | When you want a dropdown instead of radio buttons |
| **Mandatory** | Mark question as required | For questions that must be answered |
| **Relevance** | Conditional display logic (e.g., `Q02 == 'Y'`) | Show/hide questions based on previous answers |
| **Hidden** | Hide question from respondent | For calculated fields or metadata |
| **Input Width** | Control display width (1-12 grid units) | For numerical or text inputs |
| **Validation Min/Max** | Enforce numeric range | For age, rating scales, etc. |
| **CSS Class** | Custom styling | For visual emphasis or grouping |
| **Page Break** | Force a page break before this question | To control pagination |

#### Matrix Grouping
When **Matrix Mode** is enabled (default), questions with identical answer scales are automatically grouped into a matrix/array table in LimeSurvey. This creates a compact layout where respondents see all items with the same scale in one table.

- **Matrix Mode**: Toggle on/off for matrix grouping
- **Global Matrix**: Group all matching questions (not just consecutive ones)

#### Export Settings

At the bottom of the Customizer, configure the survey name, target tool, and language options:

![Export settings: survey name, target tool (LimeSurvey), version, languages](img/limesurvey/5d_customizer_export_settings.png)

#### Survey-Level Settings

The Customizer also provides survey-wide LimeSurvey settings in expandable accordion sections:

**Welcome & End Messages:**

![Welcome and end message configuration with template dropdowns](img/limesurvey/5e_customizer_text_messages.png)

- Welcome text with template dropdown (Standard, Academic, Brief)
- End/thank-you text with template dropdown
- End URL for redirect after completion

**Data Policy & Consent:**

![Data policy settings with GDPR-compliant consent templates](img/limesurvey/5f_customizer_data_policy.png)

- Data policy display mode (off, inline, popup)
- Consent text with templates (Standard, GDPR, Anonymous, Longitudinal, Minimal)
- Error message for declined consent
- Checkbox label text

**Navigation & Presentation:**

![LimeSurvey presentation options: question numbering, progress bar, navigation](img/limesurvey/5g_customizer_presentation.png)

- Navigation delay between pages
- Question index display (disabled, incremental, full)
- Group information display
- Question numbering style
- "No answer" option visibility
- Progress bar display
- Back button availability
- Keyboard navigation toggle

**Privacy & Statistics:**
- Print answers option
- Public statistics / graphs
- Auto-redirect after completion

```{important}
**Save timings** should be enabled if you want timing data in your PRISM dataset. This is configured in LimeSurvey itself (Notifications & Data settings), not in the Customizer.
```

### Preview Before Export

Click **Preview Questionnaire** in the Customizer to see a full preview of the assembled survey in a modal. This shows the questionnaire with matrix grouping and all enabled questions, helping you verify the layout before exporting:

*The preview shows each group as a matrix table with its items as rows and the response options as columns.*

### Exporting the .lss File

Use the action buttons at the bottom of the Customizer:

![Action buttons: Reset Changes, Preview Questionnaire, Export Word, Export Survey](img/limesurvey/5i_customizer_buttons.png)

Click **Export Survey** to generate and download the `.lss` file. If "Save to project library" is checked, the selected templates will also be saved to your project's local library.

## Step 3: Import into LimeSurvey

1. Log in to your LimeSurvey instance
2. Click **Create Survey** (or **+ Create new survey**)
3. Select **Import** and upload the `.lss` file
4. LimeSurvey will show a summary of imported questions and groups
5. Click **Import** to confirm

```{tip}
The imported survey will be in **inactive** state. Review all settings before activating.
```

## Step 4: Adjustments in LimeSurvey

After importing, you may want to configure settings that are not part of the `.lss` export:

### Recommended Settings to Check

| Setting | Location in LimeSurvey | Why |
|---------|----------------------|-----|
| **Date stamps** | Notifications & Data > Date stamp | Required for timing analysis |
| **Save timings** | Notifications & Data > Save timings | Required for response time analysis |
| **IP addresses** | Notifications & Data > Save IP address | Optional, privacy consideration |
| **Token-based access** | Survey Participants | For controlled access or longitudinal designs |
| **Email templates** | Email templates tab | For invitation/reminder emails |
| **Survey theme** | General settings > Theme | Visual appearance |
| **Response persistence** | Notification & Data | Allow participants to save and resume |

### Testing the Survey

Before activating:
1. Click **Preview** to test the survey as a respondent
2. Verify question order, matrix grouping, and conditional logic
3. Check all language versions if multilingual
4. Test on different devices (desktop, tablet, mobile)

## Step 5: Data Collection

1. **Activate** the survey in LimeSurvey
2. Distribute the survey URL to participants
3. Monitor responses via LimeSurvey's response panel

```{note}
Once a survey is activated, you cannot add or remove questions. Make all structural changes before activation.
```

## Step 6: Export from LimeSurvey

After data collection is complete:

### Recommended: Export as .lsa Archive

1. Go to **Display/Export** > **Survey archive (.lsa)**
2. Click **Export**
3. The `.lsa` file contains the survey structure, all responses, and timing data in a single archive

### Alternative: Export as CSV

1. Go to **Responses** > **Export** > **Export results**
2. **Format**: CSV
3. **Heading format**: **Question code** (important — do not use full question text)
4. **Response format**: **Answer codes** (recommended for analysis)
5. Include timing data if available

```{warning}
Always use **Question code** as the heading format. Using full question text will break the column-to-template mapping during PRISM import.
```

## Step 7: Import Responses into PRISM

Importing LimeSurvey data into PRISM is handled by the **Survey Converter** (under **Core > Converter > Survey**). The process has five sub-steps:

1. Place the data file in your project's `sourcedata/` folder
2. Ensure matching templates exist in the library
3. Upload the file and configure the conversion
4. Preview (dry-run) to verify template matching and data quality
5. Convert to generate the BIDS-compatible output

### 7a. Place Data in Sourcedata

Copy your exported `.lsa` archive (or `.csv`/`.xlsx`) into your project's `sourcedata/` folder:

```
my-project/
  sourcedata/
    survey_archive_484667.lsa    <-- place here
  sub-001/
  sub-002/
  ...
```

PRISM auto-detects files in `sourcedata/` and shows them in a dropdown at the top of the Survey Converter. This avoids manual file browsing and keeps data organized within the project.

### 7b. Ensure Templates are in the Library

When PRISM converts LimeSurvey data, it matches each **question group** in the survey against templates in the library. If a group has no matching template, the conversion will show a "Templates Required" warning.

**For surveys exported from PRISM Studio:** Templates are already in the global or project library — no action needed.

**For surveys created directly in LimeSurvey:** You need to import the templates first:

1. Navigate to **Core > Template Editor**
2. Click **+ Create** and select **Import from file**
3. Upload the `.lss` file (you can extract it from the `.lsa` archive, or export it separately from LimeSurvey)
4. Choose **Per Group** import mode — this creates one template per question group
5. Review each generated template and **Save to Project** library

```{tip}
The `.lsa` archive contains the `.lss` structure file inside it. PRISM can import directly from `.lsa` files in the Template Editor.
```

When a questionnaire's wording matches a template already in the library, the import shows a **match card**. Choose **Use library template** to adopt the library template, or **Import as new** to keep the imported one. With the library template, its item IDs stay authoritative and the survey's own codes are saved in the project item map (`code/item_maps/<task>.json`), so a project is required (`--project` on the command line) and the data files with those codes convert as they are. Partial matches are shown for information only. Nothing is ever written to the global library.

### 7c. Open the Survey Converter

Navigate to **Core > Converter** and select the **Survey** tab. The Converter supports six data modalities — Survey is the one used for LimeSurvey imports:

![PRISM Converter showing all six modality tabs with Survey tab active, and the Survey Data Conversion form below](img/limesurvey/7a_converter_overview.png)

The Survey Converter form has three sections:

1. **Survey File** — Upload or select a file from `sourcedata/`
2. **Participant ID Column** — Select which column identifies participants
3. **Session ID** — Assign the session label for BIDS filenames

### 7d. Upload and Configure

**Upload the data file** using one of two methods:

- **Sourcedata dropdown**: Select the `.lsa` file directly from the dropdown (recommended if you placed it in `sourcedata/`)
- **File browser**: Click "Datei auswählen" to browse for a file on disk

Supported formats: `.lsa` (LimeSurvey archive, recommended), `.xlsx`, `.csv`, `.tsv`

After uploading, PRISM reads the file and populates the configuration fields:

![Survey Converter after loading an .lsa file: 54 columns detected, Participant ID Column dropdown with all available columns, warning that no PRISM ID column was auto-detected](img/limesurvey/7b_file_loaded.png)

**Configure the required fields:**

| Field | Description | Example |
|-------|-------------|---------|
| **Participant ID Column** | Which column uniquely identifies each respondent. PRISM auto-detects `participantid` columns in PRISM-exported surveys (shown with a green check). For other surveys, select manually (e.g., `token`). Not `id`: see the note below. | `token` |
| **Session ID** | The session label without the `ses-` prefix. Select from existing sessions or type a custom value. | `1`, `baseline`, `post` |

```{important}
LimeSurvey's `id` column is **not** a participant ID: it numbers the responses of one survey and starts again in the
next one. PRISM refuses it. Choose the column that identifies the participant, or map the response numbers to
participant IDs with an **ID Mapping File** (command line: `--id-map`).
```

For PRISM-exported surveys, the ID column is auto-detected and shown with a green confirmation badge:

![Survey Converter with auto-detected PRISM ID column (participantid) and 140 columns from a multi-questionnaire survey](img/limesurvey/7c_sourcedata_selected.png)

**Advanced options** (toggle "Enable advanced"):

- **Dataset Name**: Override the auto-detected survey name
- **Separator**: Override CSV/TSV delimiter (auto-detect, comma, semicolon, tab, pipe)
- **Language**: Override the template language (default: auto from template)
- **ID Mapping File**: Upload a TSV/CSV that maps source IDs to participant IDs
- **Session/Run Column Override**: Use a column in the data to determine session or run labels automatically

After configuration, your form should look like this:

![Survey Converter fully configured: .lsa file loaded, ID column set to "id", Session set to "ses-1", Preview and Convert buttons ready](img/limesurvey/7b_file_configured.png)

### 7e. Preview (Dry-Run)

Click **Preview (Dry-Run)** to see what PRISM will create **without writing any files**. This is the recommended first step before converting:

*The preview shows the conversion log with a summary (participants, tasks detected, files to create), then the Conversion Summary and the start of the validation results.*

The preview output has four sections:

#### Conversion Log

A terminal-style log showing the full conversion process:

- **Summary**: Total participants, unique participants, detected tasks, files to create
- **Participant Preview**: First 10 participants with raw IDs and item completeness (e.g., "100% (11/11 items)")
- **Column Mapping**: Which data columns map to which template items, with missing-value percentages
- **Files to Create**: Full list of output file paths

#### Conversion Summary

A structured overview of how survey groups were matched to templates:

*The Conversion Summary lists the matched templates with a confidence level, the number of tool-specific columns and the validation results with error details.*

| Column | Description |
|--------|-------------|
| **Survey Group** | The question group name from the LimeSurvey survey |
| **Template** | The matched PRISM template from the library |
| **Confidence** | Match quality: **high** (exact match), **medium** (abbreviation/item overlap), **low** (partial) |

The summary also shows **Tool-Specific Columns** — the number of LimeSurvey system columns (timestamps, tokens, timing data) that are kept out of the survey files.

#### Validation Results

PRISM validates the output against the BIDS/PRISM schema. Common validation issues:

- **"'Technical' is a required property"**: The template needs `AdministrationMethod`, `SoftwarePlatform`, etc. — complete these in the Template Editor
- **"'Citation' is a required property"**: Add the questionnaire citation in the template's Study section
- **"Project templates need completion"**: Official templates were copied to your project library but still need project-specific metadata

#### Handling Unmatched Templates

If the preview shows **"Templates Required"**, some questionnaire groups have no matching template in the library:

*Unmatched groups are listed with a Save Template button for each and a Save All Templates button.*

To resolve:
1. Click **Save Template** for each unmatched group (or **Save All Templates**)
2. Click **Re-run Conversion** — the newly saved templates will be found
3. If templates still don't match, open the **Template Editor** and ensure the template's `Abbreviation` or `ShortName` matches the survey group name

```{tip}
PRISM matches templates using multiple strategies: exact name match, abbreviation match, normalized name comparison, and item-column overlap. If automatic matching fails, setting the correct `Abbreviation` in the Template Editor usually resolves it.
```

### 7f. Convert

Once the preview looks correct, click **Convert** to write the BIDS-compatible output files. PRISM generates three types of files:

**Survey response files** (one per participant, session, and questionnaire):
```
sub-001/ses-01/survey/
  sub-001_ses-01_task-dass21_survey.tsv        # Response data (items as columns)
  sub-001_ses-01_task-dass21_survey.json       # Metadata sidecar (from library template)
  sub-001_ses-01_task-demo_survey.tsv         # Second questionnaire
  sub-001_ses-01_task-demo_survey.json
```

**Run-numbered files** (when the same questionnaire is administered multiple times):
```
sub-001_ses-01_task-panas_run-01_survey.tsv  # First administration
sub-001_ses-01_task-panas_run-02_survey.tsv  # Second administration (e.g., post-test)
```

After conversion, PRISM shows:
- A success message with the number of files created
- Download buttons for individual files or a ZIP archive
- An option to save results directly to the project folder

```{note}
If validation errors remain (e.g., missing template metadata), PRISM will still convert the data but flag the issues. Fix the template metadata in the Template Editor and re-run the conversion for a clean validation.
```

### Alternative: CSV/Excel Import

If you exported responses as CSV instead of `.lsa`:

1. Upload the `.csv` or `.xlsx` file in the Survey Converter
2. PRISM will try to match columns against library templates
3. You may need to manually select which template(s) to use
4. The participant ID column must be explicitly selected (no auto-detection from survey structure)

```{warning}
CSV exports do **not** contain the survey structure. PRISM cannot auto-detect question groups or match templates as reliably as with `.lsa` archives. Always prefer `.lsa` when possible.
```

### Participant / Sociodemographic Data

If your LimeSurvey survey includes the **PRISM Sociodemographics Template** as a question group, PRISM handles it automatically:

- The sociodemographic group is detected as **participant data** (not survey data)
- Its columns are written to `participants.tsv` instead of the survey folder
- You do **not** need to run the Participants Converter separately
- The Survey Converter handles both survey and participant data in one step

```{note}
This only works when the sociodemographic group uses the PRISM Sociodemographics Template from the global library. Custom demographic questions without a matching participant template will be treated as regular survey items.
```

## System Variables

When converting LimeSurvey data, PRISM recognises LimeSurvey's own columns (response `id`, `startdate`, `submitdate`, `datestamp`, `seed`, `token`, `ipaddr`, timing columns such as `grouptime{N}` and `interviewtime`, ...) and keeps them **out of** the survey response TSV files, so those contain the questionnaire items plus three derived columns. Tokens and IP addresses are not stored anywhere in the dataset; they stay in your original `.lsa`/export. The derived columns are `SurveyDuration` (minutes), `SurveyStartTime` and `SurveyStartDate`; the date is used for session numbering and the Methods text, and is removed from every shared export (see [Share / Export](studio/export.md)).

The one thing PRISM remembers is each imported response's `startdate`/`seed`/`token` fingerprint, in `code/survey_imports.json` (outside the BIDS folders PRISM validates). "Skip surveys already in the project" uses it to recognise responses on the next import, whatever session number they got. Delete the file and the check falls back to file names and says so.

## Importing Existing LimeSurvey Surveys (.lss)

If you already have a survey running in LimeSurvey and want to bring it into PRISM:

### Export the Structure from LimeSurvey

1. In LimeSurvey, go to **Display/Export** > **Survey structure (.lss)**
2. Click **Export** and save the `.lss` file

### Import into PRISM Template Editor

1. Navigate to **Core > Template Editor**

*The Template Editor opens with the import options (from file, as a new template or merged into an existing one).*

2. Click **+ Create** and select **Import from file**
3. Upload the `.lss` file (or `.lsa` archive)
4. Choose import mode:
   - **Combined**: All questions merged into one template — useful for single-questionnaire surveys
   - **Per Group**: One template per question group — **recommended** for multi-questionnaire surveys
5. Review the generated template(s) in the Editor
6. Click **Save to Project** to add them to your project library

### Supported Question Types (Import)

| LimeSurvey Code | Type | PRISM Mapping |
|-----------------|------|---------------|
| L | List (Radio) | Radio with Levels |
| ! | List (Dropdown) | Dropdown with Levels |
| F | Array (Flexible) | Items with shared Levels |
| A, B, C, E | Array variants | Items with implicit Levels |
| 1 | Array Dual Scale | Dual-scale items |
| M | Multiple Choice | Checkbox |
| S | Short Free Text | Short text |
| T | Long Free Text | Long text |
| N | Numerical Input | Numerical |
| D | Date/Time | Date |
| R | Ranking | Ranking |
| G | Gender | Dropdown (M/F) |
| Y | Yes/No | Radio (Y/N) |
| X | Text Display | Boilerplate (display only) |
| * | Equation | Calculated field |

## Question Type Mapping (Export)

When exporting to LimeSurvey, PRISM automatically maps question types:

| PRISM Template | LimeSurvey Type | Notes |
|----------------|-----------------|-------|
| Items with Levels (2-10 options) | L - List (Radio) | Default for Likert scales |
| Items with Levels (>10 options) | ! - List (Dropdown) | Auto-converts |
| Items with identical Levels | F - Array (Matrix) | When matrix mode is enabled |
| InputType: numerical | N - Numerical Input | With min/max validation |
| InputType: text (single-line) | S - Short Free Text | |
| InputType: text (multiline) | T - Long Free Text | With configurable rows |
| InputType: slider | K - Multiple Numerical | With slider appearance |
| InputType: dropdown | ! - List (Dropdown) | Explicit dropdown |
| InputType: calculated | * - Equation | Hidden calculated field |

### Code Sanitization

LimeSurvey has strict limits on code lengths. PRISM Studio automatically sanitizes codes during export:

- **Question codes**: Max 15 characters (safe limit; LS allows 20)
- **Answer codes**: Max 5 characters
- **Subquestion codes**: Max 5 characters (matrix, array and checkbox rows); a regrouped multiple short text
  question keeps its own sub-question codes up to 15 characters

Codes are made alphanumeric (no special characters), with collision resolution via incremental suffixes.

### Conditions and Follow-up Questions

A LimeSurvey "show only if" condition is stored on the PRISM item as `Relevance`, in PRISM's own terms:
item IDs and answer codes, never LimeSurvey question IDs.

```json
"THQJ01": {"Relevance": "THQ01 == 1 and THQ02 != \"no\""}
```

- Only `==` and `!=` comparisons joined by `and` / `or` (LimeSurvey: `&&` / `||`) with parentheses are translated;
  text values are quoted.
- A multiple short text question (type Q) becomes one item per sub-question; all of them share the question's condition.
  The items are named by the sub-question code (`THQJ01`); the parent question's code is put in front only when that
  name is already taken (`THQ02J_THQJ01`).
- On export, these items become one multiple short text question again (`THQ01J`, the condition on the question),
  when at least two of them follow each other and all have the same condition; its sub-question codes stay as they
  were (`THQJ01`, up to 15 characters, otherwise shortened to 5), so a round trip keeps the item names. Otherwise they
  stay separate text questions: an item with a different condition from its neighbours, a lone item, or cells of a two-dimensional array.
- **Export** writes `Relevance` back with the codes actually used in the survey. Items are grouped into a matrix only
  when they share one condition. A condition on a question that was
  grouped into a matrix uses LimeSurvey's matrix-row variable (for example `MTHQ01_THQ01.NAOK`); this form has not
  been tested in a live LimeSurvey.
- **Not translated**: anything else (functions, comparisons other than `==`/`!=`, a source question in another group
  when importing split by group, an unknown item). On import the condition is dropped and noted
  (`<group> / <question>: condition <expression> was not imported`); on export the expression is written as it is
  (check it in LimeSurvey) and the CLI prints `Warning: Condition not translated, ...` lines; Studio shows the same lines in the page (quick export alert,
  customizer banner).
- A template imported before this existed may hold a raw reference such as `693582X59737X795583.NAOK`. It cannot be
  repaired in place: import the `.lsa`/`.lss` again.

## Best Practices

### Variable Naming

To ensure smooth conversion between PRISM and LimeSurvey:

- **Question codes**: Use short, alphanumeric codes matching the template item keys (e.g., `DASS2101`, `DASS2102`)
- **Subquestion codes**: Use simple suffixes (e.g., `SQ001`, `01`)
- **Answer codes**: Use numeric codes (e.g., `0`, `1`, `2`) rather than text codes
- **Avoid special characters** in all codes

### LimeSurvey Settings for PRISM Compatibility

Enable these settings in LimeSurvey **before activating** your survey:

| Setting | Recommended | Why |
|---------|-------------|-----|
| Date stamp | On | Enables start/submit timestamps |
| Save timings | On | Enables per-group and per-question timing |
| Anonymized responses | Off (or as required) | Token-based tracking for longitudinal studies |
| Question codes heading | Always use for export | Required for PRISM column mapping |

### Combining Multiple Questionnaires

To create a multi-questionnaire survey:

1. Use the **Survey Export** page to assemble multiple templates into one `.lss`
2. Or in LimeSurvey: export each questionnaire as a Question Group (`.lsg`) and import into a single survey
3. Each questionnaire should be its own question group for clean separation during re-import

## CLI Reference

### Import .lss to PRISM template

```bash
python app/prism.py convert survey --input survey.lss --library official/library \
    --output /path/to/dataset --session 1
```

### Export PRISM template to .lss

The `.lss` export is currently only available through the web interface (Survey Export page).

## Troubleshooting

### Common Issues

**Import shows "0 questions"**: The `.lss` file may use an unsupported question type or encoding. Try opening it in a text editor to verify it's valid XML.

**Special characters in exported questions**: PRISM Studio sanitizes question codes for LimeSurvey compatibility. Codes longer than 15 characters are truncated, and special characters are removed.

**Timing data not appearing**: Ensure "Save timings" was enabled in LimeSurvey **before** data collection started. Timing data is only available if the survey was configured to record it.

**System variables missing in output**: System variable separation only applies to LimeSurvey-sourced data (detected automatically). If your data was exported as plain CSV without system columns, there is nothing to separate.

**Matrix grouping not working as expected**: Matrix grouping requires questions with *identical* answer scales (same codes and labels). Even small differences in scale labels will prevent grouping.

**Column mapping errors during import**: Ensure LimeSurvey data was exported with **Question code** as the heading format, not full question text or question ID.
