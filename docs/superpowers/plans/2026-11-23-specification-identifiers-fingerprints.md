# Specification identifiers, one fingerprint, SSSOM: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One prism-specification pull request (tag after merge) that gives every survey ID an IRI and a lifecycle, defines ONE item fingerprint, renames `SameAs` to `exactMatch`, and exports mappings as SSSOM.

**Architecture:** All logic is stdlib scripts under `scripts/` of `prism-specification` (worktree `../prism-specification-structure`, branch `feat/identifiers-fingerprints`, based on tag v1.5.24). Studio changes nothing in this PR; its PR follows the tag (see "After this PR").

**Tech Stack:** Python 3 stdlib, pytest, JSON.

**Spec:** `docs/superpowers/specs/2026-11-17-specification-structure-design.md`. **Where this plan disagrees with it, the plan wins** (see "Corrections after reading v1.5.24").

## Corrections after reading v1.5.24 (the design was written against v1.5.12)

1. **A fingerprint already exists in the spec**: `scripts/fingerprint.py` (`normalise`, `fingerprint(text)` -> `"sha256:<hex>"`, `template_fingerprints`), used by `scripts/make_stub.py`, documented in `specs/instrument-ids.md` ("Item fingerprints"). Studio's `src/survey_fingerprints.py` has a second, different hash (NFKC, punctuation to space, answer labels inside the wording hash, bare hex). **There will be ONE: the spec's.** The design's new `scripts/fingerprint.py` and `specs/fingerprints.md` are NOT created; the existing script and the existing "Item fingerprints" section grow instead. No stub or fingerprint is published yet (no library file has `ItemTextsIncluded` or `Fingerprint`), so nothing breaks, but `normalise()` and `fingerprint()` stay byte-for-byte unchanged (the script's own rule).
2. **Decision (flag for review): the wording fingerprint is the Description text only**, exactly what stubs carry. Studio's answer-label hashing is dropped (stubs hide level labels, so a label hash can never match a stub; one hash per item and language is what "one fingerprint" means). The response scale stays checked by a separate language-independent `scale_fingerprint`. *If you want labels kept, say so before Task 2.*
3. **`SameAs` is renamed to `exactMatch`** (your decision, 2026-11-23). The `Measures` closeness values (`exact`, `broader`, `narrower`, `related`) are NOT renamed here (not asked; the SSSOM export maps them).
4. **The w3id redirect is live** (`specs/instrument-ids.md`, checked 2026-11-19): the design's open question 2 is closed; registration is not part of this PR.

## Global Constraints

- stdlib only for every script; tests run with `python -m pytest tests -q` from the repo root.
- `scripts/` files import each other as siblings (`from check_library import NON_ITEMS`); the Studio wheel and frozen build copy the whole `scripts/` folder.
- Never change `normalise()` or `fingerprint()` output; a change needs a new `Version` and new vectors.
- No item text in any new file, ever (fingerprints, vectors, fixtures use invented wording).
- Task labels are letters and digits only (schema 2.1.6); survey ID local part is `<task>.<item>`.
- `ids/survey-ids.txt` is frozen: lines are only ever added.
- Do not tag, merge or push a tag: the user/maintainers do.
- TDD: each task's test is written and seen failing before its code.

## Review Focus

- A sidecar whose `Description` is a plain string, an object `{lang: text}`, or absent: the fingerprint must not crash and must say "no text" for absent.
- Typing variants of one text (curly vs straight quotes, case, trailing full stop, non-breaking space) must give the same hash; two different texts must not.
- `Levels` keys as `"1"` vs `1.0` vs `1`, and `MinValue`/`MaxValue` as integer-valued floats: same scale hash.
- A fingerprint file that a hostile contributor made (huge, deeply nested, wrong types, path in `Task`): the check must report, never crash or write outside `fingerprints/`.
- `expand()` for an ID that is in no list (typo, `local:` ID): clear error, never a made-up IRI.

---

### Task 1: Rename `SameAs` to `exactMatch`

**Files:**
- Modify: `scripts/check_mappings.py`, `specs/mappings.md`, `specs/instrument-ids.md`, `tests/test_check_mappings.py`, `tests/test_term_proposal_mappings.py`, `scripts/term_proposal.py` (if it writes the key; grep `SameAs` in `scripts/`)
- Modify (data): the 8 files in `mappings/biosample/` (`SameAs` key -> `exactMatch`, content otherwise identical)

**Interfaces:**
- Produces: mapping entry key `exactMatch` (`{vocabulary: URL}`, same value rules as `SameAs` had). `SameAs` becomes an error in `check_mappings.py` with a message naming `exactMatch`.

- [ ] **Step 1: Failing tests** in `tests/test_check_mappings.py`: `test_exactMatch_is_accepted_like_sameas_was`; `test_sameas_is_rejected_and_names_exactMatch` (assert the error text contains `exactMatch`); update existing `SameAs` fixtures to `exactMatch`.
- [ ] **Step 2:** `python -m pytest tests/test_check_mappings.py tests/test_term_proposal_mappings.py -q` -> the new tests fail.
- [ ] **Step 3:** One checker constant renamed in `scripts/check_mappings.py`; rename the key in the 8 data files with a one-off `python` rewrite (keep indentation, key order and trailing newline); update both spec pages (`specs/mappings.md` states: "`exactMatch` is SKOS `skos:exactMatch`, not `owl:sameAs`").
- [ ] **Step 4:** `python -m pytest tests -q` -> all pass; `python scripts/check_mappings.py` -> exit 0.
- [ ] **Step 5:** Commit `feat(mappings)!: SameAs is exactMatch (SKOS), not owl:sameAs`.

### Task 2: ONE fingerprint: scale, sidecar, match

**Files:**
- Modify: `scripts/fingerprint.py`, `tests/test_fingerprint.py`, `specs/instrument-ids.md` ("Item fingerprints")
- Create: `tests/fingerprint-vectors.json`

**Interfaces:**
- Consumes (unchanged): `normalise(text) -> str`, `fingerprint(text) -> "sha256:<hex>"`.
- Produces:
  - `scale_fingerprint(item: dict) -> str`: `"sha256:"` + SHA-256 of canonical JSON (`sort_keys`, separators `(",", ":")`, `ensure_ascii=False`) of `{"Levels": sorted(str(code)) or None, "MinValue": n, "MaxValue": n}`; integer-valued floats become ints; codes come from `Levels` keys only.
  - `sidecar_fingerprints(sidecar: dict, language: str | None = None) -> dict` = `{"Version": 1, "Task": <slug of Study.TaskName>, "Items": {key: {"Wording": {lang: fingerprint(Description)}, "Scales": [scale_fingerprint(item), ... one per distinct VariantScales entry]}}}`; skips `NON_ITEMS` and items with `AliasOf`; a plain-string Description belongs to `Technical.Language` (default `"en"`); `language` keeps only that language and raises `ValueError` if no item has it.
  - `item_matches(entry: dict, column: dict, language: str) -> str`: `""` when it is the fingerprinted item, else one of `"alias"`, `"changed scale"`, `"language not registered"`, `"changed wording"` (same order of checks as Studio's current `item_matches`).
- `template_fingerprints` keeps its output; reimplement it on top of `sidecar_fingerprints` only if the existing tests stay green byte-for-byte, otherwise leave it.

- [ ] **Step 1: Generate the vectors** (once, by hand-written invented wording, expected hashes computed by the existing `fingerprint()`): `tests/fingerprint-vectors.json` with groups `text` (typing variants that must agree; texts that must differ), `scale` (`"1"`/`1.0`/`1` agree; reversed scale differs; Min/Max floats), `shapes` (string / object / absent Description).
- [ ] **Step 2: Failing tests** in `tests/test_fingerprint.py` reading the vectors: `test_vectors_text`, `test_vectors_scale`, `test_sidecar_shapes_do_not_crash`, `test_language_filter_and_error`, `test_item_matches_reasons` (one assertion per reason string), `test_existing_stub_fingerprints_unchanged` (pin one literal hash from the current script).
- [ ] **Step 3:** Run them -> fail (functions missing).
- [ ] **Step 4:** Implement the three functions in `scripts/fingerprint.py` (port the logic of Studio `src/survey_fingerprints.py::scale_hash/fingerprint_sidecar/item_matches`, but wording = `fingerprint(Description)` only). Task slug: lower-case, letters and digits only, same rule as the task-label schema.
- [ ] **Step 5:** Extend the "Item fingerprints" section of `specs/instrument-ids.md`: the local fingerprint file format (`Version`, `Task`, `Items`), the hash definitions, the match reasons, the sentence "a hash only confirms text someone already has".
- [ ] **Step 6:** `python -m pytest tests -q` passes; commit `feat(fingerprint): scale fingerprint, sidecar fingerprints and item matching in the one script`.

### Task 3: Records of accepted applications and their check

**Files:**
- Create: `scripts/check_fingerprints.py`, `tests/test_check_fingerprints.py`, `fingerprints/README.md` (the empty directory carries only a README: format pointer, "applications are added by pull request after review")
- Modify: the CI workflow if one lists the check scripts (`grep -rn check_mappings .github CONTRIBUTING.md`), `CONTRIBUTING.md` (one line)

**Interfaces:**
- Consumes: `fingerprint.py` file format from Task 2; `check_terms` slug/ID rules; `ids/survey-ids.txt`; `survey_ids` library task list.
- Produces: `check(repo: Path) -> list[str]` (problems, empty = ok) and `main()` exit 0/1 in `scripts/check_fingerprints.py`. Rules: file name equals `Task`; `Task` is a letters-and-digits slug and not a library task; `Version == 1`; every hash is `sha256:` + 64 lowercase hex; every item key yields a valid ID `prism:<task>.<slug(key)>`; no empty `Wording` language; no ID of the file already in `survey-ids.txt` under a different task; file size limit 1 MB and nesting depth limit (report, do not crash).

- [ ] **Step 1: Failing tests**, one per rule (a bad file in `tmp_path` repo copy for each), plus `test_hostile_file_is_reported_not_crash` (deeply nested JSON, `Task` containing `../`, huge file).
- [ ] **Step 2:** Run -> fail. **Step 3:** Implement. **Step 4:** Run -> pass; `python scripts/check_fingerprints.py` exit 0 on the empty directory.
- [ ] **Step 5:** Commit `feat: check_fingerprints and the fingerprints/ directory for accepted applications`.

### Task 4: IRIs for survey IDs

**Files:**
- Modify: `scripts/check_terms.py` (`expand`), `tests/test_check_terms.py`, `specs/instrument-ids.md` (one sentence: the rule is the same for every modality)

**Interfaces:**
- Consumes: `NAMESPACE`, existing `expand(term_id, repo=...) -> str`; `ids/survey-ids.txt`; accepted `fingerprints/*.json` IDs.
- Produces: `expand("prism:ads.ads01")` -> `https://w3id.org/prism-specification/terms/survey/ads.ads01`; unknown ID still raises the existing error type with a message naming the ID; a `local:` ID raises.

- [ ] **Step 1:** Failing tests: `test_expand_survey_id`, `test_expand_accepted_fingerprint_id` (fixture repo with a `fingerprints/` file), `test_expand_unknown_and_local_raise`. **Step 2:** run, fail. **Step 3:** implement (look in `survey-ids.txt` and fingerprint files after the term lookup fails). **Step 4:** run, pass. **Step 5:** commit `feat(ids): expand() gives survey IDs their IRI`.

### Task 5: Lifecycle for survey IDs

**Files:**
- Create: `ids/survey-deprecated.json` (`{}`), `tests/test_survey_deprecated.py`
- Modify: `scripts/check_mappings.py` (warning), `scripts/check_library.py` (verification), `specs/instrument-ids.md`

**Interfaces:**
- Produces: `ids/survey-deprecated.json` = `{"prism:old.id": {"ReplacedBy": "prism:new.id"}}`. `check_mappings`: a mapping to a deprecated ID is a **warning** naming `ReplacedBy`. `check_library`: `ReplacedBy` must be a released ID; every line of `survey-ids.txt` is still present (compare with `git show <last tag>:ids/survey-ids.txt` when a tag is available, otherwise skip with a note).

- [ ] Steps as Task 4 (test first: `test_mapping_to_deprecated_id_warns_with_replacement`, `test_replacedby_must_be_released`, `test_empty_file_is_fine`); commit `feat(ids): deprecated survey IDs with ReplacedBy`.

### Task 6: SSSOM export

**Files:**
- Create: `scripts/export_sssom.py`, `tests/test_export_sssom.py`
- Modify: `specs/mappings.md` (one section: the export and the predicate table)

**Interfaces:**
- Consumes: `mappings/**/*.json` (after Task 1: `exactMatch`, `Measures`).
- Produces: `export(repo: Path) -> str` (SSSOM TSV text) and `main(argv)` writing to stdout or `--output`. Columns: `subject_id`, `predicate_id`, `object_id`, `mapping_justification` (`semapv:ManualMappingCuration`), `confidence` (`reviewed` -> 1.0, `unreviewed` -> 0.5), `author_label` (`Source`), `mapping_date` (`Checked`). `exactMatch` -> `skos:exactMatch`; `Measures[].Match` `exact|broader|narrower|related` -> `skos:exactMatch|broadMatch|narrowMatch|relatedMatch`. Header (YAML comment block) declares prefixes `prism`, `skos`, `semapv` and each vocabulary from `vocabularies.json`. `ValueRules` and `Levels` are not exported.

- [ ] **Step 1: Failing tests:** `test_export_of_the_8_real_files_has_rows_and_header`, `test_predicate_translation`, `test_unreviewed_gets_lower_confidence`, `test_subject_is_the_full_iri_curie_prism` (decide curie `prism:...`, prefix declared). **Step 2-4** as before. **Step 5:** commit `feat(mappings): SSSOM export`.

### Task 7: `TermURL` becomes legacy, with a proposal helper

**Files:**
- Modify: `scripts/check_library.py` or a new small `scripts/propose_termurl.py` (prefer extending `check_library.py` only if it already has a `--` option style; otherwise the new file), schema description of `TermURL` in the survey schema (patch release; run the repo's schema-version checks), `tests/`

**Interfaces:**
- Produces: `--propose` option listing each shipped template `TermURL` as a `relatedMatch` proposal file under `mappings/proposals/` only when run explicitly; default run changes nothing. Schema description says "legacy: use mappings".

- [ ] Test first (`test_default_run_writes_nothing`, `test_propose_writes_relatedMatch_proposals`), implement, run `python scripts/check_schema_versions.py` and the full tests, commit `feat: TermURL is legacy; --propose writes mapping proposals`.

### Task 8: Release preparation (no tag)

- [ ] Run `python -m pytest tests -q` and all `scripts/check_*.py`; update the changelog/README release note if the repo has one (`ls`, `grep -rn "v1.5.24" README.md`); open the PR (`gh pr create`, ends with the standard Claude Code line); STOP. The tag and `sync_specification.py --tag` in Studio are the maintainers' step.

---

## After this PR (Studio PR, not built here, one line each)

Studio `scripts/specification/` gets the new files by sync; `src/survey_fingerprints.py` shrinks to a thin wrapper around the vendored `fingerprint.py` (or is deleted if its callers import the script directly), its tests become the vector tests; local fingerprint files written with the old bare-hex hashes are reported as invalid and re-added (nothing was released); `SameAs` -> `exactMatch` in Studio's term-link code (`--link`, `code/specification/mappings/`, its tests, the CLI reference) with a read of old project files that still say `SameAs`; `terms resolve` gets the `official` source; `mappings export --sssom` (parity-tested); parity test for every new command.

## Self-review

- Spec coverage: IRI (T4), one fingerprint (T2), stored records + check (T3), lifecycle (T5), SSSOM (T6), TermURL (T7), rename (T1). The design's separate `specs/fingerprints.md` is intentionally replaced by growing `specs/instrument-ids.md` (correction 1).
- Type consistency: `sidecar_fingerprints`, `scale_fingerprint`, `item_matches` named identically in T2, T3 and "After this PR".
- Proportion: plan is shorter than the design it implements; each task states signatures, rules and test names, not bodies.
