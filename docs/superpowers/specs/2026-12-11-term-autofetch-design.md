# Schemas and terms update without a Studio release

## Intent

A new schema version or term in prism-specification must reach users without a new Studio version.
Studio fetches it automatically; a project keeps the versions it started with until the user switches.
**Auto-fetch, never auto-update.**

## Goals / non-goals

- Goal: schemas, terms and mappings are fetched and offered, in Studio and the CLI alike.
- Goal: schemas and terms behave the same way: pinned per project, switchable in the project.
- Not fetched: check scripts (no code from the network), spec pages, survey library, recipes.
- Failure would be: a validation result changing without a user action, or validation that blocks or crashes
  when offline or on a bad download.

## Approaches

1. Fetch terms and mappings only: rejected, schemas and terms must act the same way.
2. **Fetch schemas, terms and mappings, pinned per project (picked).** Pins remove the risk of results changing
   unnoticed.
3. Automate the sync into Studio: users still wait for a release.

## Design

- **One backend implementation** in `src/`; the CLI runs it, Studio only triggers it.
- **Fetch:** before a validation run, at most once a day, short timeout; `prism_tools.py spec update` forces it.
  Newest `vX.Y.Z` tag, into a per-user cache; the installation is never written to.
- **Pins:** `project.json` keeps its `SchemaVersions` per modality and gets one term version (a specification tag;
  terms are versioned together, mappings go with them). A project without a pin gets the newest available version
  once, and says so.
- **Switch:** any available version, older or newer, per modality and for terms. Same refusal as today when the
  project's templates do not fit the new schema. CLI: the `modality-version` commands, extended to terms.
- **Project page:** a "Versions" section built from theme parts: one row per modality in use plus "Terms", each a
  pull-down, with the newest version and a badge when there is one. A row appears when a modality is imported.
- **Notice:** that badge, and one line in the validation report, which also names the versions it used.
- **Validate page:** prints the project's versions; it does not change them. Its advanced section can override the
  schema version of each modality in use for one run (the CLI's `--modality-version`); `project.json` stays as it is.
- **A pinned version that is not in the cache** (shared project, new machine) is fetched; offline, the run warns
  and uses the versions shipped with Studio.
- **Needs a newer Studio** (proposed by Claude): a specification release states the oldest Studio it works with.
  An older Studio does not offer it and says that Studio must be updated.
- **Safety:** download, size and path limits as in `scripts/sync_specification.py`; every file must parse; the cache
  is swapped in only when complete.
- **Privacy:** a plain download from GitHub; nothing about the user or project is sent.
- **Off switch:** `PRISM_SPEC_AUTOFETCH=0`; the test suite sets it.
- **Tagging:** prism-specification tags the next patch version itself when a merge to `main` changes
  `schemas/`, `terms/` or `mappings/`.

## Later, with its own design

Updating the global and the project library when a new schema or term is released.

## Left to the builder

Cache location, timeout value, field name of the term pin, wording of messages.
