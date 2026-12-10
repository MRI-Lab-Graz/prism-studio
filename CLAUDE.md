# Repo Notes for Claude

## THE RULE: THE CLI EXECUTES. STUDIO ONLY TRIGGERS.

**Every Studio action is a CLI command that Studio triggers** - converting, validating, saving templates, recipes, file
management, export, DataLad, settings, everything. **The ONE exception is project setup: creating a project and entering
its metadata.** Not the settings, not export, not DataLad or server sync, not the sessions or participants pages: those are
commands too. The logic exists once, in the backend (`src/`), and `prism_tools.py` / `prism.py` run it. A Studio route
(`app/src/web/**`) and the JavaScript do nothing but collect input, call that same function with the same arguments and
show the result. (What stays in the GUI is UI state only: which card is open, which button is blocked.)

- **A difference between Studio and the CLI is a BUG, never a feature.** Same input must give the same files and the same
  messages in both. Fix it by deleting the second implementation, not by documenting the difference.
- **No logic in Studio**: no fallbacks, retries, defaults, template or library choices, language handling, copying or
  rewriting data in a route or in JavaScript. If a route needs it, it belongs in `src/` and in a CLI command.
- **Same options, same defaults**: a Studio option without a CLI flag (or the other way round) is a gap; a different
  default is a bug.
- **A feature is not done** until the CLI does it, Studio only triggers it, and a parity test proves they write the same
  files (`tests/test_cli_studio_parity.py` runs both on identical copies of a project and compares).
- Before you edit anything in `app/src/web/**` ask: "is this the CLI's job?" It almost always is.
- Known open differences are tracked in `docs/CLI_STUDIO_DIVERGENCES.md`. Remove entries; never add one on purpose.

## Be agnostic: no feature for one example

Never build a field, flag or code path for one example (LOINC, biosample). It works for every vocabulary in
`mappings/vocabularies.json` and every modality, or it does not exist. Start from the example, write the general
mechanism, and treat all data equally. (A sidecar `LOINC` field on biosample columns was exactly this mistake: the
general form is a link, `vocabulary=URL`, on any term of any modality, in `mappings/`.)

## Structured GUI behaviour: the project page is the reference

Every Studio page behaves like the project page (`app/templates/projects.html`,
`app/static/js/modules/projects/`). The same kind of field gets the same widget everywhere: a list
of choices is a pull-down, and what the user picks moves out of the list into a green chip below it
(click the chip to remove it); free-text lists use the chip input; required/complete state uses the
same badges. Before you build or change a field in another page (template editor, converters,
recipes, ...) look at how the project page does it and reuse its helpers (`chip-list.js`) instead
of writing a second widget. A page that deviates is a bug, like a CLI/Studio difference.

## One theme for every page (corporate identity)

Studio has one look, defined once in the theme (`app/static/css/studio-theme.css`, the macros in
`app/templates/includes/ui/macros.html`, and the JS builder `app/static/js/studio-theme.js`). The project page is the
reference; its field headings (tier badge + label + ⓘ tooltip), section headers (title, copy, Required/Core/FAIR
tally), readiness display and flat field bodies are theme parts, not page code. A page supplies content only and uses
the macro (server-rendered) or the JS builder (built in JavaScript); both emit the same markup. **A page that styles or
builds its own copy of a themed part is a bug**, the same as a CLI/Studio difference: change the theme part, not the
page. A new kind of field or section is added to the theme first, then used. Design and plan:
`docs/superpowers/specs/2026-11-01-studio-theme-design.md` (removed after v1.24.0; in git history, `git log --all -- docs/superpowers`), which lists the pages still to move.

## Mandatory skills for every chat in this repo

At the start of every conversation in this repository, invoke both of the
following skills before doing any other work:

- `ponytail` (ponytail:ponytail) — lazy-senior-dev mode: prefer the
  minimal, boring solution (YAGNI, reuse existing code, stdlib/native
  features before new dependencies) for any coding task.
- `superpowers` (superpowers:using-superpowers) — establishes which other
  superpowers skills (brainstorming, systematic-debugging,
  test-driven-development, etc.) apply to the task at hand, and requires
  invoking them before responding.

This applies regardless of how trivial the request looks.

### Before merging: always run `ponytail:ponytail-audit`

Before merging **any** branch or pull request into `main` (features, small
fixes, validator/release changes, release-prep PRs - no exceptions), run
`/ponytail:ponytail-audit` on the branch, apply the findings that are worth it
(or say why not), re-run the tests, and only then merge. This is a standing
rule for every merge, not something to be asked for each time; the audit is
part of finishing a branch, right before the "merge / open a PR / keep" step.

## Always use TDD

For every feature or bug fix, invoke `superpowers:test-driven-development`
and follow it: write a failing test that reproduces the problem first,
watch it fail, then write the fix. For bugs, also invoke
`superpowers:systematic-debugging` before proposing a fix. Don't write the
test after the fix; a test that never failed proves nothing.

**Keep the suite small** (this narrows the skill):

- One test per bug fix or feature, added to the existing test file of that module. A new file only for a new module.
- No tests that search JS, HTML or CSS source for strings: they break on renames and do not show that the page works.
  Test behaviour (backend function, CLI, route, browser). Repo-wide guards (theme lint, symlinks) are the exception.
- Text, style and pure wiring changes need no new test.
- When you replace or remove a feature, delete its tests in the same change.

## More process skills

- `superpowers:verification-before-completion`: before saying work is done, fixed or mergeable, run the checks for
  what was touched and quote the result. Say which checks were not run (the full suite is the nightly job's).
- `superpowers:using-git-worktrees`: feature work happens on a branch in a worktree, never `git stash` on a clean tree.
- `superpowers:writing-plans` / `superpowers:subagent-driven-development`: for multi-task rollouts (e.g. an importer
  rollout), plan first, then execute task by task.
- `superpowers:requesting-code-review` and `/code-review`: correctness review before merge, next to
  `ponytail:ponytail-audit` (which only hunts over-engineering).
- `superpowers:finishing-a-development-branch`: the merge / PR / keep step; the ponytail audit runs right before it.
- `/security-review` for any change to `src/share_publish.py`, DataLad/annex code, or code that reads project data
  (`code/specification/`, uploads).

## Models: Sonnet 5.5 for every subagent and every check, no switching without approval

Every subagent (implementers, task reviews, scoped re-reviews, final whole-branch reviews, builder checks) runs on
**Sonnet 5.5** (`claude-sonnet-5-5`), and the model is always set explicitly when a subagent is dispatched (an omitted
model inherits the session's). **Never use another model** (Opus, Fable, Haiku, ...) for a subagent, for a review or for
a check, and never switch models in the middle of a task, unless the user has approved that specific use first. This
overrides the model-selection advice of the superpowers skills (they suggest cheaper or more capable tiers). If a task
seems to need a different model, ask the user and wait for the answer.

## Token budget: work cheaper

The model is not what burns the usage limit; context size and the number of agent runs are (one long session used a
5-hour limit in about an hour: every tool call re-reads the whole conversation, and each subagent starts with its own
100k-token context). So:

- **One stream per chat.** Start a fresh chat for each stream (a batch PR, a Studio PR) and carry state in a handoff file
  (`docs/handouts/`), not in a long conversation. Do not let one session run for hours across streams.
- **Fewer, bigger agent runs.** One review per batch or PR, not one per template or per task. No new review round when
  the last one was clean. A defect found by a review is fixed directly, or by resuming the agent that built it
  (`SendMessage`), not by a new agent with a fresh context.
- **Audits once per PR.** `ponytail:ponytail-audit` and `/code-review` run once on the finished branch, not per task.
  (This narrows the per-task review of `superpowers:subagent-driven-development`; the user has asked for it.)
- **No parallel fan-out** of many agents unless the user asks for it; no duplicate or polling agents (stop a duplicate
  with `TaskStop`).
- **Hand files, not text.** Give agents a file path to read and let them write their report to a file; keep pasted
  output and reports short in the main chat.
- **Short main context.** Read only the part of a file you need; redirect long command output to a file and read its
  tail. Say once what was done; do not repeat summaries.
- **Tell the user early** when a plan will be expensive (many agent runs) and offer the cheaper variant.

## One implementation: every command lives in the backend/CLI, the GUI only calls it

(This is THE RULE above; the details follow.)

Every Studio feature (converters, validator, recipes, file management, ...)
**except project setup** (creating a project and its study metadata) is a
command: its logic is implemented once in the backend (`src/`) and exposed
through the command line (`prism_tools.py` / `src/cli`). The GUI (Flask routes,
JavaScript) is a thin adapter that runs that same command/function - it must
never carry its own copy of the logic ("double code"). A feature is not done
until it works from the command line, with the same options the GUI offers
(see also the GUI/CLI parity rule). GUI-only state (which card is shown, which
button is blocked) stays in the GUI; anything that decides what the data
becomes belongs in the backend.

## `src/` vs `app/src/`: dual-tree drift is a live, recurring bug source

**Intended architecture** (per `docs/PROJECT_OVERVIEW.md`): `src/` is the one
canonical backend logic tree. `app/src/` is supposed to be Flask routes and
adapter code that wires the Studio GUI to that backend — UI glue, not a second
copy of business logic. In practice this boundary has been violated in
several places, and it has already caused the exact same production bug more
than once (see `docs/_archive/MODULARIZATION_ROADMAP.md`, which diagnosed
this same failure mode on `excel_base.py` previously and recommended — but
never carried out — eliminating the mirrors).

**Why it bites silently**: `src.converters` (and sibling packages like
`src.web`) are *implicit namespace packages* whose search path is the
concatenation of `src/converters/` and `app/src/converters/` (wired in
`src/__init__.py`). When CLI code does `from src.converters.excel_to_survey
import ...` and no physical file exists at `src/converters/excel_to_survey.py`,
Python loads `app/src/converters/excel_to_survey.py` instead — but under the
`src.converters` package identity. That module's own relative imports (e.g.
`from .excel_base import ...`) then resolve against the *merged* namespace,
and a real, independently-maintained file at `src/converters/excel_base.py`
wins over the physically-adjacent file sitting right next to it in
`app/src/converters/`. Editing only the `app/src/` copy of a shared helper is
silently ineffective for anything reached through the CLI (`prism.py`,
`prism_tools.py`, `python -m src.cli.entrypoint`) — it will keep running the
stale `src/` version and you won't get an import error, just wrong behavior.

**Mandatory check — every time you touch a function in `app/src/` that isn't
pure Flask route/adapter code** (converters, validators, shared utils —
anything that looks like business logic), and every time you **add** a new
function to such a module: run `find src -name '<filename>.py'` for a
same-named file at the mirrored path under top-level `src/`. If one exists,
don't assume your edit is live — confirm which physical file actually answers
for the import path you care about:

```bash
python3 -c "import src.converters.<module> as m; print(m.__file__)"
```

**Which side wins is not uniform across the tree** — it depends on whether
either side has a real `__init__.py`. `src.converters` has no `__init__.py`
on either side, so it's a pure namespace-package merge and the physical file
under top-level `src/` wins (this is what bit `excel_base.py`/
`survey_base.py`). `src.web`, by contrast, resolves to
`app/src/web/__init__.py` — a real package — because a regular package
always wins over a namespace-package portion, so for anything under
`src.web.*` it's the physically-adjacent file in `app/src/web/` that's live,
and a same-named file directly under top-level `src/web/` is the dead one
instead (this is what happened to `web/utils.py`, see below). Always check
with the one-liner below rather than assuming a direction.

If that resolves to a *different* file than the one you edited, your change
is not in effect for anything importing through `src.*` (the CLI: `prism.py`,
`prism_tools.py`, `python -m src.cli.entrypoint`). Do not just duplicate the
edit into both files as a workaround — that only adds more surface for the
next person to drift. Collapse the pair into one real file and **delete**
the other side — never a symlink. Git for Windows (no Developer Mode) and
GitHub ZIP downloads check symlinks out as text files holding the target
path, so `import src.converters.excel_base` became a `SyntaxError` and
install.cmd produced a Studio that would not start on fresh Windows machines
(2026-10-06; the `converters/excel_base.py`, `survey.py`, `survey_base.py` and
`web/utils.py` symlinks were deleted, `tests/test_repo_symlinks.py` now fails
on any tracked symlink). Deleting is enough because the `src.converters`
namespace merge falls through to `app/src/converters/`, and `src.web` is
`app/src/web/` anyway. Likewise, when the module lives only in top-level
`src/`: keep no `app/src/` copy at all. In the app runtime `src` is `app/src`, whose
`__path__` falls through to the repo `src/` (and `backend_bundle/src` when
frozen), so `import src.<name>` finds it — import it as `src.<name>`, never
as a bare top-level name. (The `load_canonical_module`/`_compat.py` shims
that used to sit in `app/src/` were removed on 2026-10-04 for this reason;
`tests/test_no_compat_shims.py`.) If a hand-rolled `spec_from_file_location`
bridge exists instead (like `src/converters/csv.py` uses to load
`app/src/converters/csv.py`), editing the implementation side is enough —
just confirm which side that is before assuming.

This problem is not fully mapped — treat every file as unverified until you've
run the check above yourself. Status as of 2026-08-04: `converters/
excel_base.py` and `converters/survey_base.py` were genuinely drifting and
are now fixed (see below); `converters/csv.py` was spot-checked and found
already safe (explicit file-path-loading shim, verified live) — no change
needed there. `converters/survey_base.py` had a genuine three-way divergence:
`app/src/converters/survey_base.py` delegated to `app/src/converters/
survey_core.py::get_allowed_values`, while the physically-independent
`src/converters/survey_base.py` carried its own from-scratch
reimplementation, and `app/src/validator.py` carried a *third*, more
complete one (`_get_allowed_values_list` — the only one honoring explicit
`MinValue`/`MaxValue`, and the only one that never silently returned `None`
for a `Levels` column with non-numeric keys, which made
`_check_allowed_values` skip validation for that column entirely). Fixed by
making `survey_core.get_allowed_values` the one canonical implementation
(merging in the validator's stronger behavior), having `validator.py` import
it instead of keeping a private copy, and deleting `src/converters/
survey_base.py`. Regression tests:
`tests/test_survey_base.py` (function-level) and
`tests/test_validator_allowed_values.py` (validator integration).

`web/utils.py` (also 2026-08-04) turned out to be the opposite failure mode:
`src/web/utils.py` was a fully independent file, but — per the `__init__.py`
rule above — completely *unreachable*, dead code; `app/src/web/utils.py` was
already the live copy everywhere (the Flask app, the CLI, and the test
suite all resolve `src.web.utils` there). Confirmed by checking
`src.web.__path__` directly and by grepping every place in this repo that
imports `src.web.utils`/`endpoint_exists` for how each one sets up `sys.path`.
Still worth reconciling before deleting: the dead file's fallback bodies
(only reached if `src.web.path_utils` itself fails to import — a real, if
rare, concern for the PyInstaller-frozen build) had two correctness fixes
the live file was missing — `os.sep` instead of a hardcoded `/`, and an
empty-path guard on `get_filename_from_path`. Ported those into
`app/src/web/utils.py`, then deleted `src/web/utils.py`.
Regression tests: `tests/test_web_utils_fallback.py` (forces the dormant
fallback branches directly via monkeypatch, since normal test runs never
reach them — the only way to give a safety net real coverage).

Don't treat the absence of a file
from this note as proof it's safe; the check above is the source of truth,
this paragraph is not a checklist.

An automated `dual-tree-drift` check now runs in CI
(`python tests/verify_repo.py --check dual-tree-drift --no-fix`) and catches
any *new* same-relative-path file that exists on both sides without being
resolved via a `spec_from_file_location`
shim — but it only catches same-relative-path duplicates, not cross-name shadowing or the "dead file with
a different name" pattern documented in the `web/utils.py` paragraph above,
so the manual check above is still the source of truth for anything the
automated one can't see.

## The specification is vendored: edit it in prism-specification, never here

The community modality schemas (`app/schemas/stable|archive|v0.1|v0.2`, except `project`,
`recipe.survey`, `tool-limesurvey`, `instrument-registry` and `citation_cff/`), the term
registry (`official/library/terms/`) and the spec pages (`docs/specs/`, except `project.md`)
are a hash-locked copy of a tagged release of
https://github.com/MRI-Lab-Graz/prism-specification (`specification.lock.json`). Do not edit
those files here (the CI job `Vendored specification` fails): change them in that repository,
tag a release, then run `python scripts/sync_specification.py --tag <tag>`. A change that also
needs validator code is two pull requests (specification first, then Studio with the new tag).
The vendored check scripts are in `scripts/specification/`.

## Validation reads one current specification, never frozen modality lists

What the validator knows (modality rules, schemas, terms) is one `Specification`
(`src/specification.py`), built per validation run and made current for it; outside a run the
official specification is current. Validation-path code asks `current_specification()`
(`.rules`, `.prism_modalities`, `.bids_modalities`, `.modality_patterns`, `.terms`) and never reads
the module constants `PRISM_MODALITIES` / `BIDS_MODALITIES` / `MODALITY_PATTERNS` / `_ENTITY_RULES`
(they remain only as the official defaults for code without a project) and never calls
`load_entity_rules()` itself; `tests/test_specification_boundaries.py` enforces this for the files it lists (add a
file to its list when it starts to need the rules). A hand-written
list of modality names is replaced by a derived set when it means "all modalities of a kind" (that is
how `biosample` was once forgotten in the BIDS folder list); a deliberate subset stays, with a comment
saying what it is. Reason: a project's local additions (see
`docs/superpowers/specs/2026-10-23-specification-contributions-design.md`, removed after v1.24.0, in git history) must apply to that
project's run only and never leak into the next project validated in the same process.

## A project's own specification lives in `code/specification/`

Local, not yet official terms are files in the project (`code/specification/terms/<modality>/<local-id>.json`,
exactly a proposal term, no `Status`), read by `src/spec_overlay.py` and merged into the run's `Specification`
by `load_specification(project_root=...)`; the official registry always wins. Treat those files as untrusted
project data (they travel with shared projects): skipped and reported when invalid, never a crash, and every
file name comes from a validated `prism:<slug>[.<specimen>]` ID (`re.fullmatch`). The `spec` commands and the
Contribute page (`app/src/web/blueprints/specification_contribute.py`) are thin adapters over the same
functions; the page writes project data with `textContent` only. Additions to an existing schema are the same
kind of project data: `code/specification/patches/<modality>.json`, validated by the vendored `schema_patch.py`
(the only code that decides what a patch may add) and applied to a copy of the run's schemas
(`Specification.schemas`), never to the files on disk. The wheel, the Docker image and the frozen build carry the
whole `scripts/specification/` folder, because those scripts load each other by path.

## Git-annex / DataLad text-file policy

Text-format and small-codebook files must **never** be tracked by git-annex
(DataLad) in any PRISM project — this includes `sourcedata/`, not just the
BIDS dataset proper, and derivatives (e.g. auto-generated `.R` helper
scripts). Affected extensions: `.csv`, `.tsv`, `.json`, `.jsonl`,
`.ndjson`, `.txt`, `.xml`, `.yaml`/`.yml`, `.toml`, `.cfg`, `.ini`, `.md`,
`.xlsx`, `.xls`, `.ods`, `.R`, plus key root files (`.gitattributes`,
`.bidsignore`, `.prismrc.json`, `dataset_description.json`, `project.json`,
`README.md`, `CHANGES`, `CITATION.cff`).

This is implemented via `annex.largefiles=nothing` rules written into each
project's `.gitattributes` by `DATALAD_TEXT_POLICY_REQUIRED_LINES` in
`app/src/project_manager.py`. Only genuinely large/bulk binary formats (`.pdf`,
`.sav`, MRI data, EEG/physio recordings, etc.) should end up annexed as
symlinks into `.git/annex/objects/`.

When writing or touching any code that creates `.gitattributes`, adds files to
a DataLad/git-annex dataset, or otherwise affects what gets annexed
(`src/datalad_execution.py`, `src/repo_rewrite_datalad_runner.py`,
`app/src/project_manager.py`, file-management/entity-rewrite commands, etc.),
preserve this invariant. If you ever find a text-format file that ended up as
an annex symlink, that's a bug to flag/fix, not expected behavior — for any
extension, anywhere in the project, including `sourcedata/`.

Consequence to keep in mind: because `sourcedata/` (raw, possibly identifiable
participant data) is plain git, it travels with every push and stays in history.
It is for the **internal lab server only**. Studio and the CLI have **no push path** (sending, syncing, publishing and
getting data are Worldline Desktop's job, since 2026-11-21); the public-host guard lives there
(`src/datalad/sourcedata-guard.js` in Worldline-desktop). Do not add a push or publish path to this repo; if one is
ever needed, port that guard first.

## Session IDs are free-form strings — never normalize them

BIDS session labels (`ses-<label>`) are arbitrary strings, not numbers.
`"pre"`, `"1"`, and `"01"` are three different, equally valid, independent
labels — never coerce one into another (e.g. zero-padding `"1"` to `"01"`,
or treating `"1"` and `"01"` as "the same session"). Doing so silently
mismatches/duplicates a user's actual session naming.

A prior version of `app/src/web/blueprints/conversion_physio_handlers.py`
had a `_normalize_session_label()` helper that zero-padded bare numeric
session labels to two digits. This was wrong and was deleted; session label
extraction there now uses the same plain `_sanitize_bids_label()` used for
subject labels (alphanumeric-only, no padding/coercion). Do not reintroduce
numeric session normalization anywhere in this codebase — any session
matching/comparison logic must be an exact string comparison.

One deliberate exception (project-level rule, 2026-10-15): in a project that
declares `StudyDesign.Timepoints = single`, the one session is always `ses-1`
whatever label the data carries. It is reported ("session label 'pre' was
written as ses-1"), implemented once in `src/session_map.py`
(`session_target` / `resolve_import_session`), and is not label normalization.
In `multiple` projects labels stay exact strings, mapped by the user; the
defaults 1, 2, 3 (`suggest_session_map`) are only pre-filled, never applied
unasked. Every importer that writes `ses-` names must go through that rule or be
listed with a reason in `tests/test_importers_use_session_policy.py`.

## Prefer extracting functions out of monolithic scripts

When touching a large monolithic script (e.g. `app/prism-studio.py`), prefer
slicing out the logic you're changing into a small, focused, testable
function rather than growing the monolith in place. After extracting a
function, add a dedicated test for it. This is about keeping the repo
maintainable over time — don't do large opportunistic refactors unrelated to
the task at hand, but when you're already editing a function, leave it (and
its neighborhood) more separable than you found it.
