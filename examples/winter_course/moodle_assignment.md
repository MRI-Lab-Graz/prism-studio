# Winter project: from raw survey export to an anonymized SPSS file

**Hand-in deadline:** Thursday, 7 January 2027, 23:59  
**Time needed:** about 6 hours. Spread it over the break. The tasks build on each other, so do them in order.

You will take a study through the whole PRISM workflow:

| Task | What you do | Points |
|---|---|---|
| 1 | Create the project and describe the study (metadata) | 15 |
| 2 | Import the raw data: sociodemographics | 10 |
| 3 | Make the questionnaire templates | 25 |
| 4 | Import the raw data: survey answers | 15 |
| 5 | VO2max test: reshape wide to long, import, validate | 15 |
| 6 | Make the scoring recipes | 10 |
| 7 | Export anonymized SPSS files | 10 |

Everyone works with the same invented study, so results can be compared. You work with your own data later in the class.

All files are in the folder [`examples/winter_course/raw_data/`](raw_data/), which is also in the source ZIP you download below:

- `winter_study.csv`: the raw survey export (200 students, 3 timepoints)
- `survey_import_template.xlsx`: the empty Excel template
- `vo2max_wide.csv`: the fitness test results of all 3 timepoints, from the lab
- `biometrics-vo2max.json`: the ready template for the fitness test

## Before you start

1. Install the newest PRISM Studio (**1.26.3 or newer**): download the source ZIP from the [repository](https://github.com/MRI-Lab-Graz/prism-studio) into a **new** folder, then run `install.cmd` (Windows) or `bash install.sh` (macOS/Linux). Check the version badge in the Studio window.
2. Create a free [GitHub account](https://github.com), so you can report problems.
3. Make one folder for this project and keep a copy of the untouched raw file there.

## The study

**StudyLife** follows 200 university students over one winter term. Question: how do exam stress, sleep, phone habits and fitness change when exams come?

| Timepoint | Label in the file | When |
|---|---|---|
| Start of term | `T1` | October 2025 |
| Exam period | `T2` | January 2026 |
| After the exams | `T3` | March 2026 |

At each timepoint the students fill in **three questionnaires**: Exam Stress Scale (`exs`), Sleep Quality Check (`slq`) and Digital Habits Questionnaire (`dhq`). They also run a **VO2max treadmill test** in the lab each time (Task 5). Some students drop out, so not everyone has three timepoints. That is normal.

### The columns of `winter_study.csv`

One row per participant and timepoint, like a real online survey export.

| Column | Meaning | Import it? |
|---|---|---|
| `participant_id` | P001 to P200 | as the ID |
| `session` | T1, T2, T3 | as the session |
| `startdate` | day of filling in | no |
| `ipaddr` | IP address | **no, identifying** |
| `email` | e-mail address | **no, identifying** |
| `age` | years (asked at T1 only) | sociodemographics |
| `sex` | 1 = Female, 2 = Male, 3 = Other | sociodemographics |
| `handedness` | 1 = Right, 2 = Left, 3 = Ambidextrous | sociodemographics |
| `education` | highest degree: 1 = High school, 2 = Bachelor, 3 = Master or higher | sociodemographics |
| `semester` | current semester of study, 1 to 12 | sociodemographics |
| `exs01` ... `exs10` | Exam Stress Scale | survey |
| `slq01` ... `slq08` | Sleep Quality Check | survey |
| `dhq01` ... `dhq12` | Digital Habits Questionnaire | survey |

---

## Task 1: Create the project and fill in the metadata

**Create or Open a Project > Create New Project.** Metadata is what lets another researcher understand your data without asking you. Fill in **every** section, also the collapsed ones. The middle column explains what each field means, the right column is what you enter. If something really does not apply, say so ("No funding"), do not leave it empty.

Project name: letters, numbers, `_` and `-` only (`studylife`). Leave **DataLad** unchecked.

### Basics

| Field | What it means | Value |
|---|---|---|
| Dataset Name (required) | Full, descriptive title | StudyLife: Stress, Sleep and Phone Habits Across a Winter Term |
| Keywords (required, 3 or more) | Words others would search for | exam stress, sleep quality, smartphone use, VO2max, students, longitudinal |
| Authors (required) | Everyone who made the dataset. Exactly one is corresponding and needs an e-mail. Use the ORCID lookup. | You (corresponding) and Karl Koschutnig (co-author) |
| Ethics approvals | Who allowed the study, with the reference number | Ethics Committee of the Fictive University of Examplestadt, EK-2026-0200 |
| Funding | Who paid | Fictive Science Fund, FSF-2026-20000 |
| Acknowledgements | Who helped but is not an author | We thank all students who took part. |

### Overview and study design

| Field | What it means | Value |
|---|---|---|
| Dataset Overview | 2 to 4 sentences: who, what, why | Longitudinal study of 200 university students, assessing exam stress, sleep quality, phone habits and cardiorespiratory fitness at three points of a winter term. |
| Independent variables | What you compare or manipulate | Timepoint (start of term, exam period, after exams) |
| Dependent variables | What you measure as outcome | Exam stress, sleep problems, VO2max |
| Control variables | What you keep an eye on | Age, sex, semester |
| Quality assessment | How you know the data is good | Range checks of all answers; treadmill test counts as maximal if the respiratory exchange ratio is 1.10 or more |
| Study design type | Kind of design | Cohort |
| **Timepoints (required)** | One measurement or several | **Several timepoints (longitudinal)** |
| Condition type, blinding, randomization, control | Only for experiments | N/A / none / not applicable |
| Type description | The design in your words | Observational study, three assessments (online survey and lab test), no intervention |

### Recruitment, eligibility, sample size

| Field | What it means | Value |
|---|---|---|
| Recruitment method | How people heard about it | University mailing lists |
| Location | Where (use **Find**, then **Add Selected Location**), or online only | Graz |
| Period start / end | First and last day of data collection | October 2025 / March 2026 |
| Compensation | Did participants get anything | Yes |
| Inclusion criteria | One row each | Enrolled student; Age 18 to 35 years |
| Exclusion criteria | One row each | Diagnosed sleep disorder; Shift work; Cardiovascular disease |
| **Checked criteria** | The machine-readable limit. The validator checks it. | Age: include, min 18, max 35, unit years |
| Target sample size | Planned number | 200 |
| Power analysis | Why that number | Fictive: 160 participants give 80% power to detect a small within-person change (dz = 0.22, alpha = .05); 200 allows for drop-out. |

### Procedure, preregistration, reporting

| Field | What it means | Value |
|---|---|---|
| Procedure overview | What participants did, with duration | Three times: online survey (about 15 minutes) and a graded treadmill test with spiroergometry (about 20 minutes) |
| Informed consent | How and when | Written consent before the first assessment |
| Quality control | Checks during the study | Range checks after each wave |
| Debriefing | What participants were told afterwards | Summary of the results by e-mail |
| Additional data / notes | Anything else | None |
| Data status (preregistration) | Had you seen the data | Data collected, not yet looked at |
| Hypotheses | What you expect | H1: Stress is higher in the exam period than at the start of term. H2: Sleep problems rise together with stress. |
| Primary / secondary outcomes | Main and side measures | Exam stress score / sleep problems, phone use, VO2max |
| Analysis plan and inference criteria | Planned test and threshold | Repeated-measures ANOVA over three timepoints, alpha = .05 |
| Exploratory analyses | Unplanned ideas | Does phone use moderate the change in sleep? |
| How to acknowledge | What users of the data should do | Please cite this dataset. |
| Missing data description | What is missing and why | Drop-out between timepoints; single implausible values set to missing |
| Known issues | Problems a user should know | Three typing errors in the raw export, set to missing |
| Background literature | DOIs of key papers | two DOIs on your topic (search them yourself) |

Click **Create Project** (not Preliminary Save). Check that `dataset_description.json` in your project folder holds your title and authors.

## Task 2: Sociodemographics

**Prepare Data > Converter > Sociodemographics.** Upload the raw file.

1. The file has several rows per person. Answer **Is this a longitudinal dataset?** with **Yes**, session column `session`, session `T1`. (Check: 200 participants.)
2. **Review Participant Fields.** Add `education` and `semester` if they are not selected (**Add More Columns**). Do **not** include `ipaddr`, `email` or `startdate`.
3. In **Participant Annotation**:
   - link `age`, `sex` and `handedness` to their **NeuroBagel** terms and label the coded values
   - give `age` the unit years
   - write a description for every other column and label the codes of `education`
   - link `age` to the **Age** eligibility criterion
4. **Create Participant Files.**

Do not change codes in the data: `1` stays `1`, its meaning lives in `participants.json`.

## Task 3: Questionnaire templates

A template describes a questionnaire: every item, its text and its allowed answers. Without it PRISM does not know that a 55 is wrong.

Make **three** templates, one Excel file each (`exs.xlsx`, `slq.xlsx`, `dhq.xlsx`).

### Fill in the Excel file

Sheet **Items**: delete the example rows, one row per item.

| Column | Enter |
|---|---|
| ItemID | as in the tables below, for example `exs01` |
| Group | `exs`, `slq` or `dhq` |
| Description_en | the statement |
| Scale_en | for example `1=strongly disagree;2=disagree;3=neutral;4=agree;5=strongly agree` |
| DataType | integer |
| Units | ordinal (`slq07`: hours) |
| AllowedValues | all codes, for example `1;2;3;4;5` (`slq07`: empty) |
| MinValue / MaxValue | lowest and highest code (`slq07`: 0 and 14) |

Sheet **General** (only the `Value` column):

| Field | Value |
|---|---|
| OriginalName_en | name of the questionnaire |
| ShortName | `exs`, `slq` or `dhq` |
| LicenseID | CC0-1.0 |
| Authors | your name |
| Instructions_en | see below |
| Respondent | self |
| AdministrationMethod | online |
| SoftwarePlatform | Other |
| SoftwareVersion | unspecified |
| I18nLanguages, I18nDefaultLanguage | en |

Empty all other `Value` cells and the **Variants** sheet.

### Exam Stress Scale (`exs`)

Instructions: *Think about the last two weeks. How much do you agree?*  
All items: 1 = strongly disagree, 2 = disagree, 3 = neutral, 4 = agree, 5 = strongly agree

| ItemID | Statement |
|---|---|
| exs01 | I feel tense when I think about my exams |
| exs02 | I worry that I will fail |
| exs03 | I find it hard to concentrate because of exam worries |
| exs04 | I feel well prepared for what is coming |
| exs05 | My heart beats faster when I think about deadlines |
| exs06 | I have too much to do in too little time |
| exs07 | I can relax easily in the evening |
| exs08 | I get irritated more quickly than usual |
| exs09 | I think about studying even in my free time |
| exs10 | I feel overwhelmed by my workload |

### Sleep Quality Check (`slq`)

Instructions: *Think about the last two weeks. How often did this happen?*  
Items 1 to 6: 0 = never, 1 = once or twice a week, 2 = three or four times a week, 3 = almost every night

| ItemID | Statement | Answer |
|---|---|---|
| slq01 | I needed more than 30 minutes to fall asleep | 0 to 3 |
| slq02 | I woke up during the night | 0 to 3 |
| slq03 | I woke up too early and could not sleep again | 0 to 3 |
| slq04 | I had bad dreams | 0 to 3 |
| slq05 | I felt tired during the day | 0 to 3 |
| slq06 | I fell asleep unintentionally during the day | 0 to 3 |
| slq07 | How many hours did you sleep on an average night? | whole number 0 to 14, no labels |
| slq08 | How would you rate your sleep overall? | 1 = very bad, 2 = bad, 3 = okay, 4 = good, 5 = very good |

### Digital Habits Questionnaire (`dhq`)

Instructions: *How much do you agree with each statement?*  
All items: 1 = strongly disagree, 2 = disagree, 3 = slightly disagree, 4 = neutral, 5 = slightly agree, 6 = agree, 7 = strongly agree

| ItemID | Statement |
|---|---|
| dhq01 | I check my phone right after waking up |
| dhq02 | I use my phone during meals |
| dhq03 | I scroll social media while studying |
| dhq04 | I use a screen in bed before sleeping |
| dhq05 | I reach for my phone whenever I am bored |
| dhq06 | I use two screens at the same time |
| dhq07 | I often use my phone longer than I planned |
| dhq08 | I feel nervous when my phone is not with me |
| dhq09 | I lose sleep because I cannot stop scrolling |
| dhq10 | I have tried to use my phone less and failed |
| dhq11 | Other people say I use my phone too much |
| dhq12 | I can easily put my phone away for a few hours |

### Import into PRISM Studio

For each file: **Template Editor > Create or import new > survey > Import Template Source**. Then:

1. Fill in what the editor marks as missing: **Citation** (`Made-up questionnaire for the PRISM class (2026).`), **Creator** (your name), **Construct** in English (what the questionnaire measures).
2. **Validate** until there are no errors.
3. **Save to Project.** You get `code/library/survey/survey-<name>.json`.

## Task 4: Import the survey answers

**Prepare Data > Converter > Survey.** Upload the same raw file. One import covers all three questionnaires.

1. Participant ID column `participant_id`, session column `session`.
2. In **Session mapping**, map `T1` to `1`, `T2` to `2` and `T3` to `3`. PRISM never guesses what your labels mean.
3. Run **Preview** and read it. Warnings about columns that are in no template (`email`, `semester`) are expected.
4. **The file contains 3 typing errors.** The conversion stops and names the participant, item and value. You cannot know the true answer, so make that cell **empty** in a copy of the file (`winter_study_clean.csv`). Do not guess a value and do not use the suggested "offset". Edit the copy in a text editor, or make sure your spreadsheet program saves it as CSV again without changing anything else. Write down each correction.
5. Convert.

Check: your project now has folders `sub-P001` ... with `ses-1`, `ses-2`, `ses-3` inside.

## Task 5: The VO2max test (wide to long)

The lab sent one row per person and one column per measurement **and** timepoint. This is **wide** format:

| participant_id | T1_vo2max | T1_hr_max | T1_rer_max | T2_vo2max | ... |
|---|---|---|---|---|---|

PRISM needs **long** format: one row per person and timepoint, one column per measurement. Empty cells mean the test was not done (drop-out).

| Column | Meaning | Unit |
|---|---|---|
| `vo2max` | maximal oxygen uptake | ml/kg/min |
| `hr_max` | highest heart rate | bpm |
| `rer_max` | highest respiratory exchange ratio | ratio |

1. **File Management > Wide to Long.** Upload `vo2max_wide.csv`, ID column `participant_id`. As **Session Indicators** enter `T1_:T1,T2_:T2,T3_:T3` (`indicator:label`, so the session is called `T1`, as in the survey file).
2. **Preview Output** and read it, then **Convert & Save to Project**. The new file is in `sourcedata/wide_to_long/`. Open it: 600 rows, columns `participant_id`, `vo2max`, `hr_max`, `rer_max`, `session`.
3. **Template Editor > Create or import new**, modality **biometrics**, import `biometrics-vo2max.json`, **Validate**, **Save to Project**. Read the template: what does it tell about each column?
4. **Prepare Data > Converter > Biometrics.** Select the long file, ID column `participant_id`, **all sessions**. The labels `T1` to `T3` are already mapped from Task 4. **Preview (Dry-Run)**, then convert.
5. Now run the **Validator** on the whole project. No errors are allowed. One optional note listing columns that are not official terms (among them `vo2max`, `hr_max` and `rer_max`) is expected. Read the other warnings and decide whether they are expected.

Timepoints without a test appear as `n/a`. That is correct: do not fill them in.

## Task 6: Recipes

A recipe is the written scoring rule. The raw answers stay untouched. In the **Recipe Builder**, make one recipe per questionnaire and save it.

| Recipe | Score | Method | Items | Reverse first | Range |
|---|---|---|---|---|---|
| `exs` | Stress | sum | exs01 to exs10 | exs04, exs07 (scale 1 to 5) | 10 to 50 |
| `slq` | SleepProblems | sum | slq01 to slq06 | none | 0 to 18 |
| `dhq` | Use | mean | dhq01 to dhq06 | none | 1 to 7 |
| `dhq` | LossOfControl | mean | dhq07 to dhq12 | dhq12 (scale 1 to 7) | 1 to 7 |

For the two mean scores set **Min valid** to 5. `slq07` and `slq08` are in no score.

**VO2max:** to get the fitness values into SPSS they need a recipe too. In the Recipe Builder choose modality **biometrics**, template `vo2max`, one score **AerobicCapacity**, method sum, the single item `vo2max`, range 15 to 80. (A score cannot have the same name as an item.)

**Check by hand:** pick one participant, compute the `exs` Stress score from the converted file (reversed item = 6 minus the answer) and compare it with the export in Task 7. Hand in your calculation.

## Task 7: Export for SPSS

**Analysis Output**:

| Setting | Choose |
|---|---|
| Sessions | All sessions |
| Output scope | Single combined export |
| Layout | Long first, then run again with Wide |
| Format | SPSS (.sav) |
| Anonymize participant IDs | **checked** |

Do this for modality **survey** and again for modality **biometrics** (long and wide each, four files in total). Click **Create Output**. The files are in `derivatives/<modality>/long_en_anon/` and `.../wide_en_anon/`.

Open both in SPSS (or jamovi, free) and check:

- long: one row per participant **and** timepoint (557 rows for the survey, 600 for VO2max, where drop-outs are empty)
- wide: one row per participant (200 rows), one column per score and timepoint
- IDs are pseudonyms, no `P001`, no e-mail, no IP address
- In two or three sentences: what is the difference between long and wide, and which one do you need for a repeated-measures ANOVA?

**Bonus (up to 10 points):** run that ANOVA on the Stress score **or** on VO2max and report the result in APA style with one figure.

---

## What to hand in

One ZIP file called `lastname_winterproject.zip`:

1. `dataset_description.json` and `project.json`
2. `participants.tsv` and `participants.json`
3. your three Excel templates and all `code/library/survey/survey-*.json`
4. all `code/recipes/*/recipe-*.json` and `code/session_map.json`
5. your list of corrections to the data: participant, timepoint, item, old value, what you did
6. the four `.sav` files, and the long VO2max CSV from Task 5
7. screenshots: Participant Annotation panel, final Validator result
8. a short report (max. 1 page): your hand calculation, long versus wide, what was difficult
9. your GitHub issue link, or "I found no PRISM Studio problem"

**Do not hand in** `code/anonymization/`: it links pseudonyms back to participants. With real data this file must never leave the study team.

## How it is checked

| Task | We look for |
|---|---|
| 1 | every metadata section filled with something meaningful; one corresponding author with e-mail; correct Timepoints; age limits as a checked criterion |
| 2 | one row per participant; no identifying columns; every column described; age with unit; coded values labelled; NeuroBagel terms |
| 3 | all items present with the right scale and range; no validator errors |
| 4 | all errors found and documented, no invented values; correct session folders |
| 5 | long file has one row per person and timepoint; no invented values; no validator errors |
| 6 | right items, method and reversed items; hand calculation matches |
| 7 | anonymized; long and wide both present and explained |

## Tips

- Empty cell means missing. Do not type `n/a` or `null` in Excel.
- Scale, AllowedValues, MinValue and MaxValue must agree.
- A 6 is wrong for a 1 to 5 item but fine for a 1 to 7 item.
- Session labels are free text: `1`, `01` and `T1` are three different labels.
- IDs get the prefix `sub-` (P001 becomes sub-P001). This is expected.
- Stuck? See the Getting Started tutorial (chapters 1 to 5) and "Excel Survey Template: Basics".
- Back up your project folder after each task.

## Report problems on GitHub

If something does not work and you are sure it is not your mistake, search the [issues](https://github.com/MRI-Lab-Graz/prism-studio/issues) first, then open a new one: what you did, what you expected, what happened (error text and screenshot), operating system and version. The course data is fine to share; never put real participant data into an issue.
