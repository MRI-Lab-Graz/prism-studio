# Hostile assessment 2026-12-25: roadmap

Every main function was attacked through a real Studio server and the CLI on identical projects. This is the fix list.
Order: data that leaves the lab first, then wrong data, then Studio/CLI differences.

| # | Problem | Fix (one place) |
|---|---|---|
| 1 | Folder and Git LFS export ignore "Randomize Participant IDs", masking and validation | the ZIP export's rewriting, applied to the exported folder |
| 2 | A trailing delimiter shifts every column (answers become IDs) | `src/converters/file_reader.py::read_csv_unshifted` |
| 3 | `survey convert` keeps only the first session | import all, as Studio does |
| 4 | `anonymize` copies the import ledger, code maps and its own key | the export's rewriting and exclusions; key stays in the project |
| 5 | Anonymised exports keep IDs in README/CHANGES, JSON keys, scripts | same rewriting for root files, keys and more text types; the rest is reported |
| 6 | Reverse-scored answers outside the recipe scale vanish silently | warning in `recipe_data_warnings` |
| 7 | Biometrics import takes out-of-range and non-numeric values silently | warning on import |
| 8 | Validator misses a column that appears twice | error |
| 9 | Preview tells the user to pick a session that need not (or cannot) be picked | correct text |
| 10 | `rename-subjects` has no add-text | same flags as `rename-sessions` |
| 11 | ZIP default: Studio leaves out `code/` and `derivatives/`, the CLI adds them | the CLI follows Studio (share less by default) |
| 12 | `recipes` overwrites results silently, Studio asks | the CLI stops without `--force` |
| 13 | `participants.json` descriptions differ | one shared function |
| 14 | Same finding is PRISM901 in the CLI, PRISM999 in Studio | PRISM999 in both |
| 15 | ANC export contains the pseudonym key, ledger and logs; template export the ledger and logs (found while fixing 1) | the same exclusion rule for every export |

Not covered by the assessment: physio, environment and biosample import, real LimeSurvey archives, DataLad, rsync, ANC,
openMINDS, Windows.
