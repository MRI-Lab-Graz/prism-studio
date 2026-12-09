# PRISM as a neutral foundation for reasoning and ontologies: what changed, what is open

*Discussion starter, 17 November 2026. The idea of a machine-readable layer between data and diagnostic criteria is
Barbara's (AIDA-Path). This note says what PRISM does now, in plain terms, and lists what we would like to decide
together. Everything marked "open" is open.*

## 1. The idea in one paragraph

PRISM keeps **what was measured** (identity) apart from **what it means** (interpretation). Data, templates and
terms carry only stable, readable IDs. Meaning (this item is about fatigue; an answer of 2 or more counts as
"present") lives in separate, sourced mapping files that can disagree with each other and can be replaced without
touching any data. PRISM then stays neutral: it holds no disorders, no criteria and no symptom list, and a reasoner
such as AIDA-Path can sit on top of it.

## 2. What we changed

| Before | Now |
|---|---|
| The questionnaire library lived inside Studio and had no stable identity. | The **library, recipes and ID list moved into the specification repository** (prism-specification, release **v1.5.12**), versioned and hash-locked. Studio ships one release of it, offline; a later opt-in "library update" is designed, not built. |
| Items and scores had no global name. | Every item and score has a frozen ID: `prism:<task>.<item>` (an item, for example `prism:kse.kse04`) and `prism:<task>.score-<name>` (a score). The same rule exists for the other modalities where terms are defined (for example `prism:cortisol.saliva`). **2,249 survey IDs are released.** |
| `TermURL` pointed anywhere. | The PRISM ID is shown next to `TermURL` in the template editor. `TermURL` stays an external link; the PRISM ID is the internal name. |
| No way to say "this is the same as SNOMED / LOINC". | A **`mappings/` layer** with four fields (section 3) and a checker. External vocabularies (SNOMED, LOINC, ...) are registered as data (`mappings/vocabularies.json`), never hard-coded. |
| A language version was a separate template. | **A language is a property of the template**, never part of its name. The German DASS is now a language of `dass21` with the same IDs. Each language can carry its own licence (`Study.LicenseByLanguage`). |
| Third-party scales of unclear licence were in the library. | Only templates with a documented, redistributable licence ship. 19 German templates from the Open Test Archive (ZPID, CC BY-SA 4.0) were added, each with its licence evidence, authors, citation, quality criteria text and a scoring recipe where the authors state one. |

State today: 23 templates, 113 recipes, 2,249 survey IDs. **Mapped so far: only eight lab values** (SameAs to
SNOMED/LOINC). No questionnaire item is mapped to a concept yet; that is the first piece of curation work.

## 3. The four mapping fields

| Field | Says | Example |
|---|---|---|
| `SameAs` | this ID is the same thing as an entry in another vocabulary | `prism:testosterone` = a SNOMED / LOINC entry |
| `Measures` | this item or score is about a concept: how close (`exact`, `broader`, `narrower`, `related`) and whether a higher value means more or less of it | item 4 of a depression scale: about "fatigue", `related`, higher = more |
| `ValueRules` | a named, sourced rule that reads a value as a state (`present`, `absent`, ...); several rules may coexist and disagree | "answer of 2 or more counts as present (source: manual)" |
| `Levels` | the same for one answer value | answer 3 = "nearly every day" = state `present` |

A script checks every mapping file: the ID must exist, the vocabulary must be registered, the types must be right.
PRISM keeps no list of symptoms or disorders.

## 4. What PRISM deliberately does not contain

Disorders, diagnostic criteria, generators, the combination rules of criteria, similarity measures, the symptom
token list itself. Two tests for every new field: (1) it must be useful to a second user who does not use
AIDA-Path (harmonising two depression scales through their factors, cohort search, meta-analysis), and (2) the
specification names no disorder or symptom; only mapping files do, and only by pointing at external vocabularies.

## 5. Open questions to discuss

1. **Tokens.** Publish the AIDA-Path tokens as a vocabulary with stable URLs (fast, keeps AIDA-Path's meaning
   exact), or link each token to SNOMED / HPO or similar (useful beyond AIDA-Path)? Or both?
2. **Structure of an instrument (`Structures`, proposed, not built).** Which items belong to which scale or
   subscale, with several published structures side by side (three-factor vs bifactor), optional weights, and
   `Measures` on the scale as a whole. Recipes already know which items are summed, but a recipe is one way to
   compute a number, not the structure. Are `Parts`, `Members`, `Weights` and a three-value `Kind`
   (reflective / formative / grouping) what an ontology needs?
3. **Derived values.** A symptom like weight loss needs a change between two sessions. A new kind of ID, a recipe
   for non-survey data, or outside PRISM?
4. **Other modalities.** The same mechanism fits biosamples, environment, physio, biometrics and participants,
   but participants, biometrics and physio have **no IDs yet**; without an ID there is nothing a mapping can point
   at. Which first? (Participants: most studies have it.)
5. **From data to a reasoner.** A per-participant export giving each ID its value and its state under a chosen
   rule: present, absent or **missing** (missing is never absent). Does that match what AIDA-Path's recommender
   needs as input?
6. **Curation.** Who maps items to tokens and who reviews? Is `Status: reviewed` enough, or do we need named
   reviewers? A first small test case: the fatigue items of a few depression scales.
7. **Licence and credit.** A licence file in the AIDA-Path repository would let both projects reuse each other's
   parts. How should mapping files credit their authors (`Source`), and how is the joint work published?
8. **Where the line is.** If a grouping across instruments defines a clinical picture (a DSM criterion), we say it
   belongs to the reasoning model, not to PRISM. Is that the right split for AIDA-Path?

## 6. Not built yet (so nobody is surprised)

`Structures`; the per-participant state export; IDs for participants, biometrics and physio; the opt-in library
update; mapping any questionnaire item. Nothing here is a reasoner or a diagnosis, on purpose.

*Longer paper with the AIDA-Path walk-through, step by step:* `docs/handouts/prism-mappings-for-barbara.md`.
