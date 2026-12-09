# Open Test Archive import: plan

> Execution: subagent-driven, every subagent and check on Sonnet 5.5, TDD, small PRs, patch versions.
> Decision basis: `docs/superpowers/specs/2026-11-14-template-licensing-decision.md` (Addendum: Open Test Archive).

**Goal:** every test of the Open Test Archive (ZPID, https://www.testarchiv.eu) whose own licence is CC BY, CC BY-SA
or CC0 becomes a PRISM survey template with ALL information the archive gives (authors, citation, DOI, construct,
quality criteria, times, age range, references, licence evidence), sorted into the right PRISM category, with its
PRISM IDs released, and a recipe for its scores. Tests with other licences are catalogued only.

## Global constraints

- Polite access (user's rule): one request at a time, **15 seconds between any two requests**, an honest client name
  (`PRISM-research-client/0.1 (+https://github.com/MRI-Lab-Graz/prism-specification)`), a local cache (never fetch a
  page twice), stop on HTTP 403/429, one retry after 60 s on 5xx, then skip and log. No header tricks.
- Raw data stays outside every repository: `/Volumes/Evo/work/prism-local-library/testarchiv/`
  (`pages/<id>.html`, `raw/<id>.json`, `files/<id>/<name>.pdf`, `log.tsv`).
- Lossless first: the harvester writes every field of a test page into `raw/<id>.json` (no interpretation); mapping to
  a template is a separate, tested step with an explicit field table; unmapped fields are reported, never dropped
  silently.
- Wording is never retyped: items come from the questionnaire PDF by extraction and are compared with the PDF by a
  reviewer for every template.
- Only CC BY, CC BY-SA, CC0 ship; NC/ND are held (user decides later). The licence is read per test.
- Existing survey schema fields first (Study already has Description, Construct, Reliability, Validity, Norming,
  AgeRange, AdministrationTime, ScoringTime, Keywords, CopyrightHolder, References, Translation, LicenseURL, Access);
  a schema change only for what has no field (patch version).
- Released IDs are frozen; a new test gets `prism:<task>` from a slug of its short name; a slug that collides with a
  released instrument is a stop for a decision (e.g. the German DASS vs. our English `dass`).
- Tooling lives in prism-specification `tools/testarchiv/` (CLI, stdlib only). Ruling: not under `scripts/`, because
  `scripts/` is vendored into Studio's wheel, Docker image and frozen build, and a crawler does not belong there.

## Tasks

1. **Harvester** (`tools/testarchiv/harvest.py`): catalogue from the navigation of a cached page (IDs, every archive
   category of each test), polite fetch of every test page into the cache (resumable), lossless parse of a test page
   into `raw/<id>.json` (title, Kurzinformationen fields, every section text, citation, DOIs, Literatur entries,
   download links with labels, contact block, archive categories). Tests on small synthetic fixtures plus an optional
   test on the real cached pages of 9900176 and 9010007. Then the controller runs the crawl (about 300 pages, ~75 min).
2. **Catalogue report**: one table of all tests (ID, short name, licence, languages, item count, categories,
   eligible yes/no, slug, slug collision); reviewed with the user before anything ships.
3. **Mapping** (`tools/testarchiv/to_template.py`): raw JSON + extracted items -> survey template with all fields;
   explicit category table (archive category -> PRISM enum, precedence when a test has several; all archive
   categories into Keywords); licence evidence block; LicenseLanguages from the questionnaire's language.
4. **Item extraction** from the questionnaire PDF (Ghostscript text; layout heuristics; per-test review against the
   PDF). Pilot: SBI-d (already shipped, must reproduce it) and AppRoVE.
5. **Recipes** from "Auswertungsmodus" (subscale item lists, reversed items, sum/mean, ranges), checked against the
   recipe schema; the recipe boilerplate rule gets a reviewed exception for recipes of licensed templates.
6. **Batches**: PRs of about 10 templates each, IDs appended, reviews comparing wording with the PDFs, release with
   the user's go-ahead, Studio sync.
7. **Quality criteria (structured)**: after the text fields are filled, the structured `QualityCriteria` design is
   revisited with the real data.

## Decisions after the crawl (2026-11-14, user)

- Crawl done: 265 pages, 263 requests, all HTTP 200, 15 s apart. Licences: 148 CC BY-SA 4.0 (eligible), 105 CC BY-NC-ND 3.0,
  10 CC BY-NC-ND 4.0, 2 CC BY-NC-SA 4.0 (held). **User: go with CC BY-SA only.** Languages: 232 of 265 are German only.
- Category: the coarse table in `2026-11-14-open-test-archive-categories.md` is final; every archive path is also kept in
  `Study.Keywords` (ontology work can refine later).
- Questionnaire PDFs only (plus DOCX if no PDF) for the 148; procedure documents optional later.
- Naming: `TaskName` = slug of `Kurzname` (`[a-z0-9-]`); duplicate slugs (sea, b5t, ies-2) get `-<archive id>`; a slug equal to a
  released instrument (dass, sbi-d) gets `-de` (the German DASS 9008223 -> `dass-de`; SBI-d 9900176 is already shipped).

## Field mapping (page -> survey template), for Tasks 3 to 5

One template per German questionnaire. Languages other than German in `Sprachversionen` are listed in `Study.Notes` (not
converted in this round). `Technical.Language` `de`, `I18n.Languages ["de"]`, `Study.LicenseLanguages ["de"]` (as for SBI-d).

| Page | Template |
|---|---|
| Kurzname | `Study.ShortName`; `TaskName` per the naming rule |
| h2 long name | `Study.OriginalName` |
| Engl. Name | `Study.Keywords` entry `Engl. Name: ...` (no field exists) |
| Autoren | `Study.Authors` (split on `;`) |
| Erscheinungsjahr im Testarchiv | `Study.Year` |
| DOI of the Zitierung | `Study.DOI` and `Study.Source` (https://doi.org/...) |
| Zitierung | `Study.Citation` |
| Copyright/Lizenz | `Study.License` (quoted statements as for SBI-d: the page's `Copyright Autor(-Innen); CC-BY-SA 4.0` line, the archive terms statement, the questionnaire form's own statement if the PDF has one), `LicenseID CC-BY-SA-4.0`, `LicenseURL`, `CopyrightHolder` (the authors), `LicenseChecked` = crawl date, `LicenseTerms` as for SBI-d (ShareAlike, feedback request, validity holds for the published version only) |
| Konstrukt | `Study.Construct` |
| Kurzabstract (without the page-citation card text) | `Study.Description` |
| Durchführungszeit / Auswertungsdauer | `Study.AdministrationTime` / `Study.ScoringTime` ({min,max} when numbers parse, else the text) |
| Altersbereich / Anwendungsbereich | `Study.AgeRange` (string or {min,max}) / `Study.Description` addition |
| Reliabilität / Validität / Normierung (Kurzinformationen and the Gütekriterien sub-sections) | `Study.Reliability` / `Study.Validity` / `Study.Norming` (text, German) |
| Itemzahl | a check only (extracted items must equal it); never stored (`ItemCount` is not allowed) |
| Subskalen, Auswertungsmodus | the recipe (Task 5); the subscale names are not stored in the template |
| Literatur | `Study.References` (Type primary/translation/validation from context where clear, else other) |
| Rückmeldung, Kontaktdaten | `LicenseTerms` notice (feedback request); contacts are not copied (personal data) |
| everything else (all other fields and sections, in German, verbatim) | `Study.ArchiveMetadata` {fields, sections}: lossless; nothing from the page is dropped |
| all archive category paths | `Study.Keywords` (plus `Category` from the table) |

Items: the German questionnaire PDF, extracted (Ghostscript text), numbered as printed; `SBID`-style keys `<SLUG><NN>`;
`Levels` only for labels printed on the form; DataType/Min/Max from the printed scale; an extraction is accepted automatically
only when its item count equals `Itemzahl` and the numbering is 1..N without gaps; everything else is queued for assisted
extraction with a mandatory reviewer comparison against the PDF.
Risks to report to the user: (1) the page text of the Testkonzept/Verfahrensdokumentation sections is authored by the test
authors and ZPID; it is copied under the same CC BY-SA with attribution, but the licence of the page text itself is not stated
separately; (2) contact data (names, e-mails) are personal data and are not copied.

## Language rule for the metadata (user, 2026-11-15)

**All descriptive metadata of a template is English.** Only the instrument's own text may be in another language: items,
`Levels`, `Instructions`, `OriginalName` (and the bibliographic data: authors, citation, reference titles; the verbatim
licence quotes in `Study.License` are evidence and stay in the original language, followed by an English rendering).

Consequences (decided here, to be built):
1. The German page text (Kurzabstract, Konstrukt, Reliabilität, Validität, Normierung, Diagnostische Zielsetzung,
   Testkonzept sections, Testkonstruktion, Bewertung, Gütekriterien, Durchführung, ...) is translated into English
   (about 2.5 million characters for the 148 tests, without Literatur, item lists and contacts). `Study.ArchiveMetadata` then
   holds the ENGLISH sections; the German originals stay in the local raw data and are linked through `Study.Source`/the archive URL.
2. Translation is done by Sonnet 5.5 agents in batches of about 15 tests, stored outside the template in
   `<cache>/translations/<id>.json` ({field/section: english}); `to_template.py` reads them; a test without translation is marked
   incomplete and cannot ship. A reviewer spot-checks every batch against the German source.
3. Disclosure in every template: `Study.Notes` says the English descriptions are machine translations (Claude) of the archive's
   German text and have not been verified by the authors; the German original is at the archive URL.
4. Keywords: archive category paths are kept as English renderings (fixed table of the 32 paths; the German names stay in the
   local data) so no German leaks into the metadata.
5. `check_library.py` gets a guard: Study descriptive fields (Description, Construct, Reliability, Validity, Norming, Notes,
   PermissionsNote, ArchiveMetadata, LicenseTerms, Keywords) must be English: an object form may only have the key `en`; a
   cheap German-text heuristic (function words and umlaut density) refuses German text there. Items, Levels, Instructions,
   OriginalName, Authors, Citation, References and the quoted statements in License are exempt.
   `Study.LicenseLanguages` keeps its meaning: the languages of the instrument's own text.
