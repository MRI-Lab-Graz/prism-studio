"""Coded participants columns need value labels (Levels) in participants.json.

A column is only *guessed* to be coded (few distinct integer-like values and no
``Unit``), so an unlabeled one is a warning. A column that declares ``Levels``
has said it is categorical, so a value without a label is a certain error.
"""

from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

from src.limesurvey_codes import ls_answer_codes

MAX_CODES = 10  # more distinct values than this: not a code list
_MISSING = {"", "n/a", "na"}

# Codes Studio once wrote that mean something else, or are not in the vocabulary
# (checked 2026-11-26: NCI Thesaurus; SNOMED CT International via tx.fhir.org).
_ABSENT = "not in the current SNOMED CT International Edition"
WRONG_TERM_CODES = {
    "ncit:C17781": "it is GTP-Binding Protein RAD, not an education level",
    "ncit:C17782": "it is CDKN1A Gene, not an education level",
    "ncit:C17783": "it is Cyclin-Dependent Kinase Inhibitor 1, not an education level",
    "ncit:C17784": "it is Cyclin-Dependent Kinase 4 Inhibitor B, not an education level",
    "ncit:C17785": "it is Cyclin-Dependent Kinase 5, not an education level",
    "ncit:C20432": "it is Betacellulin, not an education level",
    "ncit:C41185": "it is Concentration, not a study group",
    "snomed:14421000": _ABSENT,
    "snomed:14647231000119105": _ABSENT,
    "snomed:16022009": _ABSENT,
    "snomed:20863000": _ABSENT,
    "snomed:224530016": _ABSENT,
    "snomed:447964000": _ABSENT,
    "snomed:78791000": _ABSENT,
    "snomed:87622008": _ABSENT,
    "snomed:408856003": "it is retired in SNOMED CT",
}


def _term_codes(value) -> set[str]:
    """Every string anywhere inside a sidecar entry."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return set().union(*map(_term_codes, value))
    return {value} if isinstance(value, str) else set()


def _wrong_code_issues(sidecar, path: Path) -> list[tuple[str, str, str]]:
    if not isinstance(sidecar, dict):
        return []
    return [
        (
            "WARNING",
            f"participants.json column '{column}' uses the term code {code}: "
            f"{WRONG_TERM_CODES[code]}. Remove the TermURL or replace it with a "
            "code you have checked.",
            str(path),
        )
        for column, spec in sidecar.items()
        for code in sorted(_term_codes(spec) & WRONG_TERM_CODES.keys())
    ]


def _is_integer_like(value: str) -> bool:
    try:
        return float(value).is_integer()
    except ValueError:
        return True  # text such as "M"/"F" can be a code too


def add_missing_levels(schema: dict, df) -> None:
    """Add every data value a column's ``Levels`` lacks, labelled with the code itself.

    Codes can be any string (``-oth-``, ``AO02``), whatever tool produced them; a
    real label can be filled in later. Columns without ``Levels`` are left alone.
    """
    for column, spec in schema.items():
        levels = spec.get("Levels") if isinstance(spec, dict) else None
        if not isinstance(levels, dict) or column not in df.columns:
            continue
        values = {str(v).strip() for v in df[column].dropna()} - _MISSING
        for code in sorted(values - set(levels)):
            levels[code] = code


def _column_key(name) -> str:
    """The question code LimeSurvey gets for a column, so both names match."""
    from src.limesurvey_exporter import _sanitize_question_code

    return _sanitize_question_code(str(name)).lower()


def _templates(project_root=None) -> list[dict]:
    """The project's participants.json (if any), then the official one."""
    paths = [Path(project_root) / "participants.json"] if project_root else []
    paths += [
        parent / "official" / "participants.json"
        for parent in Path(__file__).resolve().parents
    ]
    found = []
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            found.append(data)
    return found


def _template_columns(project_root) -> list[dict]:
    """{column key: definition} of the template columns that have ``Levels``."""
    return [
        {
            _column_key(name): spec
            for name, spec in template.items()
            if isinstance(spec, dict)
            and isinstance(spec.get("Levels"), dict)
            # code=code only is a placeholder an import wrote, not a template
            and any(label != code for code, label in spec["Levels"].items())
        }
        for template in _templates(project_root)
    ]


def restore_limesurvey_names(df, project_root=None) -> list[str]:
    """Give template columns of a LimeSurvey export their names back (in place).

    LimeSurvey codes have no "_" and long ones are cut, so ``education_level``
    comes back as ``educationlevel``. The ID column keeps its name: the import
    maps it to participant_id anyway.
    """
    names = {}
    for template in _templates(project_root):
        for name, spec in template.items():
            if name == "participant_id" or not isinstance(spec, dict):
                continue
            if "Description" in spec and _column_key(name) != name.lower():
                names[_column_key(name)] = name
    renames = {
        column: names[column.lower()]
        for column in df.columns
        if column.lower() in names and names[column.lower()] not in df.columns
    }
    if not renames:
        return []
    df.rename(columns=renames, inplace=True)
    pairs = ", ".join(f"{old} → {new}" for old, new in renames.items())
    return [f"LimeSurvey column names restored ({pairs})"]


def restored_name(name, columns):
    """``name``, or the column it is now called after LimeSurvey names were restored."""
    if not name or name in columns:
        return name
    return next((c for c in columns if _column_key(c) == _column_key(name)), name)


def resolve_limesurvey_sources(mapping: dict, columns) -> dict:
    """A mapping naming a LimeSurvey short name still finds the restored column."""
    resolved = {}
    for target, spec in (mapping.get("mappings") or {}).items():
        if isinstance(spec, dict) and spec.get("source_column"):
            spec = {**spec, "source_column": restored_name(spec["source_column"], columns)}
        resolved[target] = spec
    return {**mapping, "mappings": resolved}


def add_template_terms(schema: dict) -> None:
    """The shared term ID of every column named as in the official template."""
    official = _templates()
    for column, spec in schema.items():
        entry = official[0].get(column) if official else None
        if isinstance(spec, dict) and isinstance(entry, dict) and entry.get("Term"):
            spec.setdefault("Term", entry["Term"])


def complete_from_template(
    schema: dict, source_path, project_root=None, df=None, limesurvey: bool = False
) -> None:
    """What the template knows about imported columns: term IDs and all options."""
    add_template_terms(schema)
    add_template_levels(
        schema, limesurvey_template_levels(source_path, project_root, df, limesurvey)
    )


def _texts(level) -> set[str]:
    """A template label in every language it has."""
    values = level.values() if isinstance(level, dict) else [level]
    return {str(v).strip().casefold() for v in values}


def _english(level) -> str:
    if isinstance(level, dict):
        level = level.get("en") or next(iter(level.values()), "")
    return str(level)


def _archive_answers(source_path: Path) -> dict[str, dict]:
    """{column key: {answer code: label}} of the questions in a .lsa archive."""
    import defusedxml.ElementTree as ET  # the archive is an upload

    from src.converters.limesurvey import (
        _parse_answers_into_questions,
        _parse_lss_structure,
    )
    from src.text_sanitizer import html_to_text

    def get_text(element, tag):
        child = element.find(tag)
        return (child.text or "").strip() if child is not None else ""

    try:
        with zipfile.ZipFile(source_path) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".lss"))
            root = ET.fromstring(archive.read(name))
    except (OSError, StopIteration, zipfile.BadZipFile, SyntaxError, ValueError):
        # SyntaxError: unreadable XML; ValueError: what defusedxml refuses
        return {}
    questions, _ = _parse_lss_structure(root, get_text)
    _parse_answers_into_questions(root, questions, get_text)
    return {
        _column_key(q["title"]): {
            code: {html_to_text(str(t)).strip().casefold() for t in _texts(label)}
            for code, label in q["levels"].items()
        }
        for q in questions.values()
        if q["levels"]
    }


def from_limesurvey(source_path, declared: bool = False) -> bool:
    """A .lsa says it itself; other files only when the user says so (--limesurvey)."""
    return declared or Path(source_path).suffix.lower() == ".lsa"


def _levels_by_values(df, templates: list[dict]) -> dict[str, dict]:
    """Without an answer list: a column counts if all its values are template codes.

    Numbers say nothing about their meaning, so numeric code sets and empty
    columns never count: a study's own 1, 2, 3 must not get template labels.
    """
    found = {}
    for column in df.columns:
        key = _column_key(column)
        values = {str(v).strip() for v in df[column].dropna()} - _MISSING
        if not values:
            continue
        for columns in templates:
            levels = columns.get(key, {}).get("Levels")
            if (
                levels
                and not all(c.isdigit() for c in levels if c.casefold() not in _MISSING)
                and values <= set(levels) | set(ls_answer_codes(levels).values())
            ):
                found[key] = levels
                break
    return found


def limesurvey_template_levels(
    source_path, project_root=None, df=None, declared: bool = False
) -> dict[str, dict]:
    """{column key: template Levels} for the columns of a LimeSurvey export of a template.

    In a .lsa every answer code and label must be one the export writes for that
    template column. A CSV/Excel file (``declared``) has no answer list, so the
    values in ``df`` decide. Either way a study's own coding is never touched.
    """
    source_path = Path(source_path)
    if source_path.suffix.lower() != ".lsa":
        if declared and df is not None:
            return _levels_by_values(df, _template_columns(project_root))
        return {}
    templates = _template_columns(project_root)
    found = {}
    for key, answers in _archive_answers(source_path).items():
        for columns in templates:
            levels = columns.get(key, {}).get("Levels")
            if not levels:
                continue
            exported = {ls: code for code, ls in ls_answer_codes(levels).items()}
            if all(
                ls in exported and labels & _texts(levels[exported[ls]])
                for ls, labels in answers.items()
            ):
                found[key] = levels
                break
    return found


def restore_limesurvey_codes(df, template_levels: dict) -> list[str]:
    """Put the template's codes back into ``df`` (in place); returns what was changed."""
    messages = []
    for column in df.columns:
        levels = template_levels.get(_column_key(column))
        if not levels:
            continue
        back = {ls: code for code, ls in ls_answer_codes(levels).items() if ls != code}
        changed = sorted(set(df[column].dropna()) & set(back))
        if changed:
            df[column] = df[column].replace(back)
            pairs = ", ".join(f"{ls} → {back[ls]}" for ls in changed)
            messages.append(f"Column '{column}': LimeSurvey codes restored ({pairs})")
    return messages


def add_template_levels(schema: dict, template_levels: dict) -> None:
    """List every option of a template column, keeping real labels already there."""
    for column, spec in schema.items():
        levels = template_levels.get(_column_key(column))
        if not levels or not isinstance(spec, dict):
            continue
        current = spec.get("Levels")
        current = current if isinstance(current, dict) else {}
        merged = {
            code: current[code]
            if current.get(code, code) != code
            else _english(label)
            for code, label in levels.items()
        }
        merged.update({k: v for k, v in current.items() if k not in merged})
        spec["Levels"] = merged


def _label(level) -> str:
    """A level's label; BIDS allows a string or an object."""
    if isinstance(level, dict):
        level = level.get("Label") or level.get("Description") or ""
    return str(level).strip().casefold()


def swapped_codes(levels: dict, annotations) -> list[str]:
    """Codes whose annotation label is the Levels label of a *different* code.

    Not reported: other wording (translations, standard term names), and a code
    that shares its term with the code of that label (many codes, one term).
    """
    annotated = annotations.get("Levels") if isinstance(annotations, dict) else None
    if not isinstance(annotated, dict):
        return []
    labels = {code: _label(level) for code, level in levels.items()}
    terms = {code: _label(term) for code, term in annotated.items()}
    return sorted(
        code
        for code, term in terms.items()
        if term
        and term != labels.get(code)
        and any(
            label == term and terms.get(other) != term
            for other, label in labels.items()
        )
    )


def check_participants_levels(root_dir: str) -> list[tuple[str, str, str]]:
    root = Path(root_dir)
    tsv, sidecar_path = root / "participants.tsv", root / "participants.json"
    if not tsv.is_file():
        return []
    try:
        sidecar = (
            json.loads(sidecar_path.read_text(encoding="utf-8"))
            if sidecar_path.is_file()
            else {}
        )
        with tsv.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
    except (OSError, ValueError):
        return []  # unreadable files are reported elsewhere

    issues = _wrong_code_issues(sidecar, sidecar_path)
    for column in rows[0].keys() if rows else []:
        if column == "participant_id":
            continue
        values = {(row.get(column) or "").strip() for row in rows} - _MISSING
        spec = sidecar.get(column) if isinstance(sidecar, dict) else None
        spec = spec if isinstance(spec, dict) else {}
        levels = spec.get("Levels")
        if isinstance(levels, dict):
            swapped = swapped_codes(levels, spec.get("Annotations"))
            if swapped:
                issues.append(
                    (
                        "ERROR",
                        (
                            f"participants.json column '{column}': Levels and "
                            f"Annotations.Levels contradict each other for codes "
                            f"{', '.join(swapped)}. Check the codebook and correct "
                            "the wrong block."
                        ),
                        str(sidecar_path),
                    )
                )
            missing = sorted(values - set(levels))
            if missing:
                issues.append(
                    (
                        "ERROR",
                        (
                            f"participants.json value labels for column '{column}' "
                            f"miss {', '.join(missing)}: add each value to Levels."
                        ),
                        str(sidecar_path),
                    )
                )
        elif (
            values
            and len(values) <= MAX_CODES
            and "Unit" not in spec
            and all(_is_integer_like(v) for v in values)
        ):
            issues.append(
                (
                    "WARNING",
                    (
                        f"participants.json has no value labels for column '{column}' "
                        f"(values: {', '.join(sorted(values))}). If these are codes, "
                        "add Levels; if it is a measurement, add a Unit."
                    ),
                    str(sidecar_path),
                )
            )
    return issues
