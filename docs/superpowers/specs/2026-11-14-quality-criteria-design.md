# Quality criteria (Gütekriterien) as survey template metadata

Date: 2026-11-14. Status: draft for the user's review. Decision by the user: quality criteria are part of the metadata
of a survey template, not of the recipe.

## Why

The Open Test Archive (ZPID) describes every test with its quality criteria (objectivity, reliability, validity, norms) in
structured form. Reliability and validity are facts about an instrument as published, with a source, like its citation and
licence. Today the recipe schema has a `Psychometrics` block (CronbachAlpha, notes) that holds boilerplate only; it is the
wrong home (a recipe computes a score; it is not the description of the instrument).

## Design

An optional list `Study.QualityCriteria` in the survey template (schema 2.1.1 -> 2.1.2, additive, patch release).

```json
"Study": {
  "QualityCriteria": [
    {"Criterion": "reliability", "Statistic": "omega", "Value": 0.94,
     "Scope": "prism:sbi-d.score-total", "Population": "<sample description>", "N": 0,
     "Language": "de", "Mode": "paper", "Source": "<DOI>", "Checked": "2026-11-14"}
  ]
}
```

- `Criterion`: `objectivity`, `reliability`, `validity`, `norms` (the four ZPID headings). `Statistic` is free text from a short
  recommended list (alpha, omega, retest, ...); `Value` a number or a range `{"Min","Max"}`; `Detail` a short text for what has
  no number (e.g. validity evidence: "correlates with life satisfaction"), `Measures` an optional link (URL) to the external concept
  of a validity correlate.
- `Scope`: the score or instrument the value is about: a released ID (`prism:sbi-d`, `prism:sbi-d.score-total`) or empty for the whole
  instrument. The scores themselves live in recipes; the template points at their IDs without carrying their logic.
- `Language` and `Mode` (paper, online, interview): values hold for the published version only (the archive says so); an entry
  for another language or mode is a separate entry.
- `Source` is required (a DOI or URL); `Population` and `N` where known.
- The shipped-library check requires `QualityCriteria` entries to carry `Source`; nothing is required to exist (not every test has them).
- The recipe `Psychometrics` block: left in place and ignored by the boilerplate rule until a deprecation step; the migration
  moves any real values to the template (none exist today in shipped recipes).

## Open points

1. Does Studio show them? Not in this step (data first); the template editor gains a read-only list later.
2. Norm tables are big and population-specific: this version records a pointer (Source, Detail) and not the table.
3. Relation to the mappings layer: a validity correlate may carry a `Measures` URL; the structure of an instrument (which items load
   on which scale) stays a mapping `Structures` proposal (Barbara's note), not a quality criterion.
