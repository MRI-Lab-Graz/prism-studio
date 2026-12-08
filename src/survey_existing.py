"""Tell new LimeSurvey responses from ones the project already holds.

A response's identity in the project is the fingerprint recorded for it in
``code/survey_imports.json`` (outside the PRISM-checked BIDS folders):
``{"version": 1, "responses": {"sub-1": {"ses-1": ["<startdate>", "<seed>", "<token>"]}},
"seen": {"<survey id>": {"<response id>": ["<submitdate>", "<lastpage>"]}}}``.
``seen`` remembers every response of an imported file, finished or not, in the state it was reviewed in.
Session labels are compared as exact strings (never normalized).
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

FINGERPRINT_COLUMNS = ("startdate", "seed", "token")
LEDGER = Path("code") / "survey_imports.json"


def _clean(value) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return "n/a"
    return str(value)


def row_fingerprint(row, columns=FINGERPRINT_COLUMNS) -> tuple[str, ...]:
    """Fingerprint of one response row, as the ledger stores it."""
    return tuple(_clean(row.get(c)) for c in columns)


CONTENT_PREFIX = "sha256:"


def normalize_answer(value) -> str:
    """One answer as typed in any source: 3, 3.0 and " 3 " agree, empty is n/a."""
    value = _clean(value)
    if isinstance(value, str):
        value = value.strip()
    try:
        number = float(value)
        return str(int(number)) if number.is_integer() else str(number)
    except ValueError:
        return value or "n/a"


def content_fingerprint(row, columns) -> tuple[str, ...]:
    """Fingerprint of a response by its answers (no ID, date or token): for tables without LimeSurvey columns.

    ponytail: any change in the set of item columns gives a new fingerprint (near-copies: ``similarity``).
    """
    payload = json.dumps([[c, normalize_answer(row.get(c))] for c in sorted(columns)], ensure_ascii=False)
    return (CONTENT_PREFIX + hashlib.sha256(payload.encode("utf-8")).hexdigest(),)


NEAR_COPY_SIMILARITY = 0.9  # share of equal answers from which two responses look copied
NEAR_COPY_MIN_ITEMS = 10  # fewer shared answers: chance alone makes matches too likely to call them copies


def answers_of(row, columns) -> dict[str, str]:
    return {c: normalize_answer(row.get(c)) for c in columns}


def similarity(a: dict[str, str], b: dict[str, str]) -> tuple[int, float]:
    """(items both answered, share of them with the same answer) of two responses."""
    shared = [c for c in a.keys() & b.keys() if "n/a" not in (a[c], b[c])]
    return len(shared), (sum(a[c] == b[c] for c in shared) / len(shared) if shared else 0.0)


def fingerprint_of(row, available_columns, content_columns=()) -> tuple[str, ...]:
    """LimeSurvey fingerprint when the table has those columns, else the fingerprint of the answers."""
    available = set(available_columns)
    columns = tuple(c for c in FINGERPRINT_COLUMNS if c in available)
    if columns:
        return row_fingerprint(row, columns)
    content = tuple(c for c in content_columns if c in available)
    return content_fingerprint(row, content) if content else ()


def _read_ledger(root: str | Path) -> dict:
    try:
        data = json.loads((Path(root) / LEDGER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _stored_answers(data: dict) -> dict:
    """{columns key: {"columns": [...], "rows": {sub: {ses: [answers]}}}}"""
    answers = data.get("answers")
    return answers if isinstance(answers, dict) else {}


def _load_ledger(root: str | Path) -> dict[str, dict[str, list[str]]]:
    responses = _read_ledger(root).get("responses")
    return responses if isinstance(responses, dict) else {}


def seen_entry(row) -> tuple[str, list[str]]:
    """(key, state) of a response for the "seen" memory: its id and (submitdate, lastpage)."""
    from src.participants_sessions import session_label

    key = session_label(row.get("id")) or "|".join(row_fingerprint(row))
    return key, [session_label(row.get("submitdate")), session_label(row.get("lastpage"))]


def record_imports(
    project_root: str | Path,
    output_root: str | Path,
    entries,
    *,
    seen: dict[str, list[str]] | None = None,
    survey_id: str = "default",
    answers: tuple[list[str], dict] | None = None,
) -> None:
    """Add ``(sub, ses, fingerprint)`` entries and ``seen`` responses to the project's ledger, written under ``output_root``.

    The GUI converts into a scratch ``output_root`` and copies it into the project,
    so the project's ledger is merged in here and the copy carries the full result.
    ``answers`` is ``(item columns, {(sub, ses): [answer, ...]})``: kept to find copies by similarity.
    """
    data = _read_ledger(project_root)
    responses = _load_ledger(project_root)
    for sub, ses, fp in entries:
        responses.setdefault(sub, {})[ses] = list(fp)
    all_seen = data.get("seen")
    if not isinstance(all_seen, dict):
        all_seen = {}
    if seen:
        all_seen.setdefault(survey_id, {}).update(seen)
    all_answers = _stored_answers(data)
    if answers and answers[1]:
        columns, rows = answers
        key = hashlib.sha256("\0".join(columns).encode("utf-8")).hexdigest()[:12]
        group = all_answers.setdefault(key, {"columns": list(columns), "rows": {}})
        for (sub, ses), values in rows.items():
            for other in all_answers.values():  # one stored answer set per response, the newest
                (other["rows"].get(sub) or {}).pop(ses, None)
            group["rows"].setdefault(sub, {})[ses] = list(values)
    path = Path(output_root) / LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"version": 1, "responses": responses, "seen": all_seen, "answers": all_answers}, indent=2) + "\n",
        encoding="utf-8",
    )


def forget_imports(
    project_root: str | Path,
    *,
    subject: str | None = None,
    session: str | None = None,
    survey_id: str = "default",
    responses=(),
) -> dict:
    """Take imports out of the ledger so a re-import treats them as new: the (subject[, session])
    slots, and the ``seen`` responses (by response id, in ``survey_id``). Files are not touched."""
    data = _read_ledger(project_root)
    slots = _load_ledger(project_root)
    forgotten: dict = {"slots": [], "seen": []}
    answers = _stored_answers(data)
    for sub in [subject] if subject in slots else []:
        for ses in [session] if session else list(slots[sub]):
            if slots[sub].pop(ses, None) is not None:
                forgotten["slots"].append((sub, ses))
                for group in answers.values():
                    (group.get("rows", {}).get(sub) or {}).pop(ses, None)
        if not slots[sub]:
            del slots[sub]
    seen = data.get("seen") if isinstance(data.get("seen"), dict) else {}
    for response_id in responses:
        if (seen.get(survey_id) or {}).pop(str(response_id), None) is not None:
            forgotten["seen"].append(str(response_id))
    if not (forgotten["slots"] or forgotten["seen"]):
        return forgotten
    path = Path(project_root) / LEDGER
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"version": 1, "responses": slots, "seen": seen, "answers": answers}, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return forgotten


class ImportIndex:
    """Fingerprints of the responses already imported below ``root``."""

    def __init__(self, root: str | Path):
        seen = _read_ledger(root).get("seen")
        self._seen: dict[str, dict[str, list[str]]] = seen if isinstance(seen, dict) else {}
        self._answers = [
            (sub, ses, dict(zip(group.get("columns", []), values)))
            for group in _stored_answers(_read_ledger(root)).values()
            for sub, slots in group.get("rows", {}).items()
            for ses, values in slots.items()
        ]
        self._by_slot: dict[tuple[str, str], tuple[str, ...]] = {
            (sub, ses): tuple(fp) for sub, slots in _load_ledger(root).items() for ses, fp in slots.items()
        }

    def where_imported(self, sub: str, fingerprint) -> str | None:
        """Session under which this response is already stored for ``sub``."""
        return next(
            (s for (u, s), fp in self._by_slot.items() if u == sub and fp == fingerprint),
            None,
        )

    def most_similar(self, sub: str, answers: dict[str, str]) -> tuple[str, str, float] | None:
        """(subject, session, similarity) of the stored response of another subject that ``answers`` copies best.

        A copy needs NEAR_COPY_MIN_ITEMS shared answers and NEAR_COPY_SIMILARITY (1.0 is an identical response).
        ponytail: compares against every stored response, fine for thousands.
        """
        best = None
        for other, ses, stored in self._answers:
            if other == sub:
                continue
            shared, score = similarity(answers, stored)
            if shared >= NEAR_COPY_MIN_ITEMS and score >= NEAR_COPY_SIMILARITY and (best is None or score > best[2]):
                best = (other, ses, round(score, 2))
        return best

    def remember(self, sub: str, ses: str, answers: dict[str, str]) -> None:
        self._answers.append((sub, ses, answers))

    def is_seen(self, survey_id: str, key: str, state) -> bool:
        """True when this response was reviewed before and has not changed since."""
        stored = (self._seen.get(survey_id) or {}).get(key)
        return stored is not None and list(stored) == list(state)

    def is_imported(self, fingerprint) -> bool:
        """True when this response is recorded anywhere in the project (whatever its session)."""
        return fingerprint in self._by_slot.values()

    def classify(self, sub: str, ses: str, fingerprint, *, target_exists: bool) -> str:
        """skip_imported | skip_unverified | conflict | moved | import

        A recorded response is skipped as a whole: a questionnaire file the project
        never had (a sociodemographic one, say) does not make it new again.
        """
        stored = self._by_slot.get((sub, ses))
        if stored == fingerprint:
            return "skip_imported"
        if target_exists:
            return "skip_unverified" if stored is None else "conflict"
        # A fingerprint of the answers alone does not say which session: the same answers later are new data.
        if fingerprint[:1] and fingerprint[0].startswith(CONTENT_PREFIX):
            return "import"
        return "moved" if self.where_imported(sub, fingerprint) else "import"


class ExistingPolicy:
    """Per-conversion decisions: one ``decide`` call per (response row, target file)."""

    def __init__(
        self, root: str | Path, available_columns, output_root: str | Path | None = None, content_columns=()
    ):
        # Files are written under output_root (a scratch folder in the GUI) but
        # "already there" means: under root (the project).
        self._root = Path(root)
        self._output_root = Path(output_root) if output_root is not None else self._root
        self.available = tuple(available_columns)
        self.content_columns = tuple(content_columns)
        self._index = ImportIndex(root)
        self._verdicts: dict[tuple, set[str]] = {}
        self._copies: dict[tuple[str, str], tuple[str, str, float]] = {}
        self._run_answers: set[tuple[str, str]] = set()

    def decide(self, row, sub: str, ses: str, target: str | Path) -> str:
        fp = self.fingerprint(row)
        existing = self._root / Path(target).relative_to(self._output_root)
        verdict = self._index.classify(sub, ses, fp, target_exists=existing.exists())
        self._verdicts.setdefault((sub, ses, fp), set()).add(verdict)
        if verdict == "import" and (sub, ses) not in self._run_answers:
            answers = answers_of(row, self.content_columns)
            if match := self._index.most_similar(sub, answers):
                self._copies[(sub, ses)] = match
            self._index.remember(sub, ses, answers)  # later rows of this file are compared with it too
            self._run_answers.add((sub, ses))
        return verdict

    def fingerprint(self, row) -> tuple[str, ...]:
        return fingerprint_of(row, self.available, self.content_columns)

    def row_imported(self, row, sub: str, ses: str) -> bool:
        """True when at least one file of this response is being written."""
        return "import" in self._verdicts.get((sub, ses, self.fingerprint(row)), ())

    def summary(self) -> dict:
        """Responses by outcome: new, already_imported, conflict, moved (+ unverified)."""
        out: dict = dict.fromkeys(("new", "already_imported", "conflict", "moved", "unverified"), 0)
        out["suspected_copies"] = [
            {"subject": sub, "session": ses, "same_as": o_sub, "same_as_session": o_ses, "similarity": score}
            for (sub, ses), (o_sub, o_ses, score) in self._copies.items()
        ]
        details: list[dict] = []
        for (sub, ses, fp), verdicts in self._verdicts.items():
            if "conflict" in verdicts:
                kind = "conflict"
            elif "moved" in verdicts:
                kind = "moved"
            elif "import" in verdicts:
                kind = "new"
            else:
                kind = "already_imported"
            out[kind] += 1
            if "skip_unverified" in verdicts and kind == "already_imported":
                out["unverified"] += 1
            if kind in ("conflict", "moved"):
                details.append(
                    {"kind": kind, "subject": sub, "session": ses, "stored_session": self._index.where_imported(sub, fp)}
                )
        out["details"] = details
        return out
