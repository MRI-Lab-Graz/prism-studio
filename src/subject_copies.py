"""Subjects whose data copies another subject's: the same participants row and survey answers, only the ID changed.

Read from the project's files (participants.tsv and every subject's survey TSVs), so it holds for data
from any source and any year. All fields of a subject are pooled: a short questionnaire and a few
demographics together can reach the minimum that one alone does not.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.survey_existing import NEAR_COPY_MIN_ITEMS, NEAR_COPY_SIMILARITY, normalize_answer

_NOT_ANSWERS = {"participant_id", "SurveyStartDate"}


def _read_row(path: Path) -> dict[str, str]:
    try:
        table = pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False, nrows=1)
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return {}
    return {c: normalize_answer(v) for c, v in table.iloc[0].items()} if len(table) else {}


def _subject_fields(root: Path) -> dict[str, dict[str, str]]:
    """{subject: {field key: normalized value}}; a survey field is keyed by its session/task/run and item."""
    fields: dict[str, dict[str, str]] = {}
    participants = root / "participants.tsv"
    if participants.is_file():
        try:
            table = pd.read_csv(participants, sep="\t", dtype=str, keep_default_na=False)
        except (OSError, ValueError, pd.errors.EmptyDataError):
            table = pd.DataFrame()
        for _, row in table.iterrows() if "participant_id" in table else ():
            fields.setdefault(row["participant_id"].strip(), {}).update(
                {f"participants/{c}": normalize_answer(v) for c, v in row.items() if c not in _NOT_ANSWERS}
            )
    for path in sorted(root.glob("sub-*/**/survey/*_survey.tsv")):
        if "_tool-" in path.name:
            continue
        sub, _, rest = path.name.removesuffix("_survey.tsv").partition("_")
        fields.setdefault(sub, {}).update(
            {f"{rest}/{c}": v for c, v in _read_row(path).items() if c not in _NOT_ANSWERS}
        )
    return fields


def describe_copy(pair: dict) -> str:
    """One line for a suspected copy, the same in the CLI and in Studio."""
    return (
        f"{pair['subject']} copies {pair['same_as']}: {pair['similarity']:.0%} of {pair['shared']} shared answers "
        f"agree ({', '.join(pair['compared'])}). A copy, or a coincidence: please check the source data."
    )


def find_subject_copies(project_root: str | Path) -> dict:
    """Pairs of subjects that agree on NEAR_COPY_SIMILARITY of at least NEAR_COPY_MIN_ITEMS shared answers.

    ``{"subjects": n, "pairs": [{"subject", "same_as", "similarity", "shared", "compared", "message"}]}``, ``compared`` being
    the sources (participants, session_task) in which the two agree. A person who appears in two sessions is one subject.
    ponytail: every pair is compared (numpy, fine for thousands of subjects).
    """
    fields = _subject_fields(Path(project_root))
    subjects = sorted(fields)
    keys = sorted({k for f in fields.values() for k in f})
    codes: dict[str, int] = {}
    matrix = np.full((len(subjects), len(keys)), -1, dtype=np.int64)
    for i, sub in enumerate(subjects):
        for j, key in enumerate(keys):
            value = fields[sub].get(key, "n/a")
            if value != "n/a":
                matrix[i, j] = codes.setdefault(value, len(codes))
    pairs = []
    for i in range(len(subjects)):
        both = (matrix[i] >= 0) & (matrix[i + 1 :] >= 0)
        same = both & (matrix[i] == matrix[i + 1 :])
        shared, equal = both.sum(axis=1), same.sum(axis=1)
        for k in np.nonzero((shared >= NEAR_COPY_MIN_ITEMS) & (equal >= NEAR_COPY_SIMILARITY * shared))[0]:
            j = i + 1 + int(k)
            agree = sorted({keys[c].split("/")[0] for c in np.nonzero(same[k])[0]}, key=lambda s: (s != "participants", s))
            pair = {"subject": subjects[j], "same_as": subjects[i], "similarity": round(float(equal[k] / shared[k]), 2),
                    "shared": int(shared[k]), "compared": agree}
            pairs.append({**pair, "message": describe_copy(pair)})
    return {"subjects": len(subjects), "pairs": pairs}
