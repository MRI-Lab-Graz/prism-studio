# Declared Dropouts Implementation Plan

**Spec:** docs/superpowers/specs/2026-12-16-declared-dropouts-design.md

1. `src/dropouts.py`: `Dropouts(rows, declared, data_sessions)` with `session_covered(subject, session)`,
   `modality_missing(subject, modality)`, `issues(sessions_by_subject)`; `load_dropouts(root, data_sessions)`.
2. `app/src/stats.py`: `check_consistency(dropouts=None)`; a session's denominator is the subjects expected in it.
3. `app/src/runner.py`: load, pass, add `dropouts.issues(...)`. Codes PRISM604/605 in `app/src/issues.py`.
4. `src/rawdata_state.py`: methods.md sample count uses `session_covered`.
5. Docs: ERROR_CODES.md, studio/projects.md, Missing Files tooltip, CHANGELOG.

Tests: `tests/test_dropouts.py` (through `validate_dataset`), one in `tests/test_rawdata_state.py`.
