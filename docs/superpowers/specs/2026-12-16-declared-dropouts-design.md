# Declared dropouts silence "missing data" warnings

Approved 2026-12-16.

## Intent
A participant who is declared as dropped out must not be reported as missing data. Same pattern as the eligibility
criteria: what the researcher wrote down once in the project is used by the validator.

## Source
`MissingData.MissingFiles` (the project page's Missing Files table). No new field, no new widget.
`Session` is the first session the participant is missing. Labels are exact strings.

## Rules
- Withdrew, excluded (criteria), excluded (data quality), no modality: from that session on; no session: everything.
- Other reasons, no modality: only that session.
- A row with a modality silences only that missing modality (and its tasks), never a whole session.
- `participant_withdrew` with a session, and data in a covered session: warning PRISM604. Not for the two "excluded"
  reasons: their data stays in the rawdata by design.
- Session order: `Sessions[].id` of project.json; else numeric `ses-<n>` by number; else unknown: only the named
  session is silenced and PRISM605 says to declare the order. A session in the data that nobody declared (a typo)
  is in no order and does not cancel the declared one.
- methods.md: a participant counts as out of the sample if no session of their data is left uncovered, or if they
  are excluded from a session and the order is unknown (excluded data may be from later).

## Approaches
1. **Validator reads the Missing Files table (picked).** One place for the fact; works in CLI and Studio.
2. One row per missing session. No ordering needed; tedious, easy to forget.
3. A separate dropout field. The same fact stored twice.

## Non-goals
Modality checks per session, PRISM704 (dataset-wide), any GUI logic.
