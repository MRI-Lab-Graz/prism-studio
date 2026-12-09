# From data to symptom space: AIDA-Path on PRISM mappings

*Draft for discussion, 14 November 2026. The idea of a machine-readable layer between data and diagnostic criteria
is Barbara's; she leads this work. This note puts the idea next to what PRISM now has, so that we have something
concrete to talk about. Everything in it is open.*

The walkthrough describes AIDA-Path as we read it in the public code (github.com/raoul-k/AIDA-Path). Where we got it
wrong, the correction is the most useful outcome of the discussion.

---

## 1. What PRISM has now

PRISM separates **identity** from **meaning**.

- **Identity** (in the data, the sidecars and the templates): every measured thing has a stable, readable ID, for
  example `prism:phq9.phq904` (an item), `prism:phq9.score-total` (a score), `prism:cortisol.saliva` (a lab value).
  IDs are frozen once released.
- **Meaning** (in a separate folder, `mappings/`, released with the specification): plain files keyed by those IDs.
  Four fields exist today:

| Field | Says |
|---|---|
| `SameAs` | this ID is the same thing as an entry in another vocabulary (SNOMED, LOINC, ...) |
| `Measures` | this item or score is about a concept: how close (`exact`, `broader`, `narrower`, `related`), and whether a higher value means more or less of it |
| `ValueRules` | named, sourced rules that read a value as a state (`present`, `absent`, ...); several may exist and disagree |
| `Levels` | the same for one answer value |

A script checks every mapping: the ID must exist, the vocabulary must be known, the types must be right. PRISM keeps
no list of symptoms or disorders of its own.

## 2. What is missing: the structure of an instrument (Barbara's point)

Today nothing says which items belong to which scale or subscale. The recipes know which items are summed into a
score, but a recipe is one way to compute a number; it is not the structure of the instrument:

- several published structures can exist for one instrument (a three-factor and a bifactor solution, say);
- a scale in a paper may have no score in any recipe;
- an item can load on two scales, and loadings matter for an ontology;
- for an ontology the relation itself is the point: this item is part of that scale, that scale measures this
  construct.

### Proposal: `Structures`, a fifth mapping field

A structure is a named, sourced grouping of IDs into parts of a whole. Like `ValueRules`, several can exist side by
side and none is the truth.

```json
"prism:dass21": {
  "Structures": [
    {"Name": "three-factor", "Source": "<paper>", "Kind": "reflective",
     "Parts": [
       {"Name": "depression", "Score": "prism:dass21.score-depression",
        "Members": ["prism:dass21.dass2103", "prism:dass21.dass2105"],
        "Weights": {"prism:dass21.dass2103": 0.71},
        "Measures": [{"URL": "https://<vocabulary>/<entry>", "Match": "broader"}]}
     ]}
  ]
}
```

- `Parts` may contain `Parts` (subscales inside a scale).
- `Members` are IDs of the same family (the instrument, the panel, the variable group).
- `Score` is optional; when given, a check compares the members with the recipe of that score and reports where they
  differ.
- `Weights` are optional numbers (loadings, coefficients).
- `Kind` is optional: `reflective` (the parts reflect a latent construct: a questionnaire factor), `formative` (the
  parts make up an index: socioeconomic status), `grouping` (a plain grouping: a lab panel).
- `Measures` on a part says what the scale is about; the items keep their own `Measures`.
- A default structure could be derived from the recipes, so every instrument has one without hand work.

### It is not survey-only

The same field fits every modality, because "parts of a whole" is not a questionnaire idea:

| Modality | Example structure |
|---|---|
| survey | scales, subscales, factor models with loadings |
| biometrics | the subtests of a test battery and their composite |
| biosample | a panel (lipids, thyroid), the analytes of a ratio |
| environment | the components of a composite index |
| participants | an index such as socioeconomic status (education, income, occupation) |
| physio | the metrics derived from one recording (heart rate variability measures from an ECG) |

Prerequisite: an ID. Survey, biosample and environment have released IDs today. **Participants, biometrics and
physio need their IDs first** (identity only, the same way as the biosample terms); without an ID there is nothing a
mapping can point at. That is a step of its own and is the main work behind "for all modalities".

## 3. Walkthrough: AIDA-Path with PRISM data

### AIDA-Path today (as we read the code)

1. **Criteria to generators.** Each DSM disorder is written as nested sets of symptom and context tokens with
   counting rules (for major depression: at least one of the core symptoms, at least five in total, distress or
   impairment, exclusions). About 136 snake_case tokens (`depressed_mood`, `fatigue`, `insomnia`, ...).
2. **Generators to profiles.** The generators are expanded into every binary symptom profile that satisfies the
   criteria (for major depression more than a billion; a sample is stored).
3. **Symptom space.** Disorders are compared by the maximum pairwise cosine similarity of their profiles, then
   clustered and mapped (Sammon).
4. **Recommender.** Given the symptoms a person has (and, with `!`, does not have), it lists the disorders still
   possible and the symptoms that would separate them.

Steps 1 to 3 work on definitions only. Step 4 needs a person's symptoms, entered by hand.

### With PRISM, position by position

| Step | Stays the same | Changes or becomes possible |
|---|---|---|
| 0. Vocabulary (new) | | The tokens need a home that mappings can point to: either AIDA-Path publishes them with stable URLs (then they are one more known vocabulary, like SNOMED), or each token is linked to an existing vocabulary entry. PRISM does not copy the token list. |
| 0. Curation (new) | | Someone maps instrument items to tokens: `Measures` from `prism:phq9.phq904` to the token for fatigue or loss of energy, `Higher: more`. Each link carries its source and whether it was reviewed. |
| 0. Value reading (new) | | A `ValueRule` says when an answer counts as the symptom being present ("item at or above 2, source: <manual>"). Several rules can coexist; the analysis picks one by name and can compare them. |
| 1. Generators | unchanged: disorder definitions stay in AIDA-Path | |
| 2. Profiles | unchanged | |
| 3. Symptom space | unchanged for disorders | New: instruments can be placed in the same space. Through `Measures` and `Structures`, each instrument (and each subscale) covers a set of tokens, so one can ask which instruments cover which part of the symptom space and which tokens no instrument covers. |
| 4. Recommender, input | the query logic | A person's present and absent symptoms come from data, not by hand: PRISM exports, per participant, each ID with its value and the state given by the chosen rules: **present, absent or missing**. Missing stays missing (not absent), so a token without data is left out of the query instead of being entered as `!token`. |
| 4. Recommender, output | the list of symptoms to check | New: "check `insomnia`" can be answered with "these instruments, items or recordings measure it", by reading `Measures` backwards. |

### Tokens from other modalities

The same mechanism lets a token be fed by data that is not a questionnaire, which is where the "all modalities" part
pays off. Examples, all as `Measures` plus a sourced `ValueRule`, none of them decided:

- `insomnia`, `hypersomnia`: a sleep questionnaire item, or a sleep measure from actigraphy.
- `weight_loss`, `weight_gain`: body weight at two sessions. This needs a derived value (the change between
  sessions), which PRISM does not have as an ID yet: an open point.
- `not_attributable_to_the_physiological_effects_of_a_substance`: a participants column on substance use, or a
  biosample drug screen read as negative.
- `significant_impairment_occupational_area`: a functional impairment scale, or employment status from the
  participants file.

## 4. Keeping PRISM agnostic

PRISM describes measurements. It must not become the place where one model of psychopathology lives. The line we
propose:

**In PRISM:** IDs; what an ID is the same as; what it measures and in which direction; sourced rules that read a
value as a state; how an instrument (or panel, or index) is built from its parts.

**Not in PRISM:** disorders, diagnostic criteria, generators, the combination rules of criteria, similarity
measures, the symptom token list itself.

Two tests for every field we add:

1. **A second user.** The field must be useful to someone who does not use AIDA-Path. `Structures`: psychometric
   harmonisation (linking two depression scales through their factors), cohort search across studies, meta-analysis,
   lab panel checks. `ValueRules`: any study that dichotomises a scale.
2. **No disorder words in the specification.** The specification and its checks name no disorder or symptom; only the
   mapping files do, and only by pointing at external vocabularies.

A structure is therefore limited to the IDs of one instrument, panel or index. A grouping across instruments that
defines a clinical picture (DSM criterion A, say) belongs to the reasoning model, which is AIDA-Path's side.

## 5. Questions to settle together

1. **Tokens:** publish the AIDA-Path tokens as a vocabulary with stable URLs, or link each token to SNOMED, HPO or
   similar? (The first is faster and keeps AIDA-Path's meaning exact; the second makes the links useful beyond
   AIDA-Path.)
2. **`Structures`:** do `Parts`, `Members`, `Weights` and `Kind` cover what an ontology needs? Is a `Kind` vocabulary
   of three values right, or should it be left out at first?
3. **Derived values** across sessions (weight change): a new kind of ID, a recipe for non-survey data, or outside
   PRISM?
4. **Order of work:** participants first (most studies have it), or the modalities that already have IDs?
5. **Curation:** who maps and who reviews; is `Status: reviewed` enough, or do we need named reviewers?
6. **Licence:** a licence file in the AIDA-Path repository would let both projects reuse each other's parts openly.
7. **Authorship and credit:** how the mapping files credit their authors (`Source`), and how the joint work is
   published.

## Where things stand

- In the specification (release 1.5.8): the four mapping fields and their check, the survey item and score IDs, the
  recipes, two DASS templates (English, public domain), a demonstration questionnaire of our own. Mapped today: only
  eight lab values.
- Not built: `Structures`, the per-participant export, IDs for participants, biometrics and physio.
- Nothing of this is a reasoner or a diagnosis, on purpose.
