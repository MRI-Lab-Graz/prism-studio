# Official terms only grow; schemas stay pinned

Follows `2026-12-11-term-autofetch-design.md`, which pinned schemas and terms the same way. This note changes
the terms half.

## Intent

The schemas are the template a project is validated against: they change rarely, deliberately, and a project
switches when the user decides. Terms are different. Users propose them, so they will change often, and nearly
every change is an addition. A project should get new terms without a pin, a "newer version" note or a decision.

That is only safe when a term change can never change an existing validation result. Today it can: a column
with `Term` inherits `Units`, `DataType`, `MinValue`, `MaxValue`, `WarnMinValue`, `WarnMaxValue` and `Levels`
from the term (`TERM_INHERITED_FIELDS`, `app/src/validator.py:85`) unless the column sets them itself. So the
rule comes first, enforced in prism-specification, and the term pin is dropped only because of it.

## The rule: an official term only grows

What a change to a term does to data that already exists:

| Change to an official term | Effect on existing data | Allowed |
|---|---|---|
| New term (also a new `.left` / `.right` child) | none; a column opts in with `Term` | yes |
| `Label`, `Description`, `Aliases`, ontology links, `AlternativeUnits` | text and hints only | yes |
| Deprecation (`Status: deprecated` + `ReplacedBy`) | one warning; data stays valid | yes |
| Any of the seven inherited fields added, changed or removed | validation results can change | **no** |
| Term file deleted, or `TermID` changed | `Term` no longer resolves | **no** |

A definition that is wrong is fixed by deprecating the term (`ReplacedBy`) and adding a new one. Projects on the
old term get one warning and keep validating as before until someone moves the column.

Proposal terms (`Status: proposal`) are not covered: nothing official depends on them yet. The rule starts the
moment a term becomes `official`.

Mappings (`mappings/`) are outside the rule: they feed coverage and link export (`src/mappings_coverage.py`),
never a pass or fail.

## Design

### prism-specification (first PR, released before Studio changes)

- **Check:** `scripts/check_terms.py --against <base_ref>` (or a sibling of `check_schema_versions.py`, which
  already compares base and head the same way for schemas). For every term that is `official` in the base:
  the file still exists, `TermID` is unchanged, and the seven inherited fields are equal. A change from
  `official` to `deprecated` must carry `ReplacedBy` pointing at an existing term.
- **CI:** runs on every pull request against `main`, and in `tag.yml` before a tag (so a tag never ships a
  break).
- **CONTRIBUTING.md / CLAUDE.md:** the rule and the table above, and "fix a wrong term by replacing it".
- The seven field names are listed once in the check with a comment naming Studio's `TERM_INHERITED_FIELDS`.
  When Studio inherits a new field, both lists change together (a Studio test reads the spec check's list).

### Studio (second PR, on the new tag)

- **No term pin by default.** `new_project_pins()` and `pin_unpinned_in_use()` stop writing `TermsVersion`.
  Without a pin a project already reads the newest release (`pinned_release`: `TermsVersion` absent -> newest),
  so validation needs no change.
- **No "newer terms" note.** `pending_updates()` drops the terms entry; `TermsVersionAcknowledged` is no longer
  written or read (removed from `project.schema.json`).
- **Pinning stays possible**, for a frozen snapshot (a publication, a preregistration):
  `modality-version set <project> terms <tag>`. A pinned project gets no note either: the user chose to freeze.
- **Unpinning:** `modality-version set <project> terms latest` removes `TermsVersion`. Same command in Studio.
- **Project page, Versions section:** the Terms row reads "newest (follows the specification)" by default; its
  pull-down offers "newest" plus the tags; choosing a tag pins, choosing "newest" unpins.
- **Validation report** keeps naming the term release it used, so a result is still traceable.
- Schemas: unchanged. Pinned per modality, a note when a newer one exists, switched by the user.

### Projects already pinned by v1.27.0

v1.27.0 wrote `TermsVersion` into every project it opened (one day in the field). Those pins cannot be told
apart from a deliberate one. **Open question:** leave them (the user unpins with `set ... terms latest`) or
remove a pin whose project has no `TermsVersionAcknowledged` and whose tag is older than the newest. Leaning
towards leaving them and naming the unpin command once in the validation report for a pinned project.

## Failure would be

- A validation result that changes without a change to the project or its schema pins.
- A term edit merged in prism-specification that changes one of the seven fields of an official term.
- A project that cannot be frozen any more for a publication.

## Not covered

- Survey library items and recipes: their own versioning, unchanged.
- A new inherited field in Studio: needs both lists updated (see the check above); the Studio test catches a
  mismatch.
- A new INFO suggestion when a new term happens to match a column name: harmless, accepted.

## Order of work

1. prism-specification: check + CI + docs; tag.
2. Studio: sync to that tag; drop the default pin and the terms note; `set terms latest`; Versions row; docs
   (`docs/SCHEMA_VERSIONING.md`, `docs/specs/project.md`); one parity test (CLI and Studio unpin the same way).
