# Updating the library between Studio releases: design (draft)

Date: 2026-11-15. Status: draft for the user's review. Decision already taken (user, 2026-11-15): Studio ships a specific
prism-specification release (hash-locked, offline); the library can be updated by an explicit, opt-in command; no
network access by default; no default pointing at GitHub.

## What ships and what moves

- Studio release N ships spec release S(N) in `official/` (library, recipes, mappings, ID list, schemas; `specification.lock.json`).
- The spec repository keeps releasing (new templates, corrected templates, new mappings). Studio does not follow automatically.

## Update paths

1. **New Studio release** (normal): `scripts/sync_specification.py --tag vX.Y.Z` in Studio vendors the newer release; users get it by
   updating Studio. Always possible, always tested by the Studio CI.
2. **Library update between releases** (opt-in): `prism_tools library update [--tag vX.Y.Z] [--dry-run]`:
   - Source: the GitHub release archive of prism-specification at that tag (default: the latest release whose major
     schema versions equal the ones Studio supports; never a different major).
   - Integrity: the release publishes `library-manifest.json` (path -> sha256 for `library/`, `recipes/`, `ids/`, `mappings/`) as a release
     asset; every downloaded file must match; any mismatch aborts the whole update, nothing is written.
   - Target: a separate **updated-library folder** in the user's settings directory (not the bundled `official/`, which stays
     untouched and signed by the lock). The resolver order becomes: project copy > personal library > updated library > bundled library.
   - Never overwrites a user's own files (personal library, project templates). Same-name template in the updated library
     replaces the bundled one only in the lookup order, never on disk.
   - `--dry-run` and the normal run print what is new / changed / removed and each changed template's licence and source line; a removed
     template stays available in the bundled copy (nothing disappears for a project in progress).
   - Keeps the previous updated-library snapshot for one rollback (`library update --rollback`).
   - Studio's settings page shows 'Library: prism-specification vX shipped / vY updated' with the repository link and an
     'Update library' button that runs exactly this command (THE RULE: the CLI executes, Studio triggers).

## Compatibility rules

- Same-major rule (already in the validator): a template of the same major schema version is accepted; an update to a different major is refused
  with a message to update Studio.
- Released IDs are frozen, so an update never changes the identity of data already collected; mappings and recipes may be corrected and are
  versioned by the spec tag.
- Existing projects keep their own copy of a template (frozen at the time of use); an update never changes a running project. A
  'newer version available' hint may be shown in the template editor, never applied silently.
- The validator, converters and recipes always run against the library resolved by the order above, and report which source a template came
  from (bundled / updated vX / personal / project).

## Spec-side work

- Release process: publish `library-manifest.json` with each tag (script in prism-specification, vendored checks, tested).
- Optional: release notes list new/changed/removed templates (generated from the manifest diff).

## Security and privacy

- One HTTPS request to github.com (release archive + manifest) only when the user runs the command; no telemetry, no automatic check on startup
  (a manual 'check for newer library' that only fetches the latest tag name is allowed and shows nothing else).
- Archives are untrusted: extract only the whitelisted folders, reject absolute paths, `..`, symlinks, files over a size cap, wrong extensions;
  validate each template with `check_library` rules before it enters the updated-library folder.

## Open points

1. Windows/macOS/Linux location of the updated-library folder: the existing per-user settings directory (`Application Support/PRISM Studio` etc.).
2. Whether the updated library should be a DataLad dataset for labs (later).
3. Frozen build: the same resolver; the updated folder is outside the app bundle.
