"""Wide-to-long table conversion helpers for session-coded columns.

This utility is intentionally generic so it can be used by Web File Management
and future converter pre-processing workflows.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from src.participants_id_selection import resolve_participants_id_selection

_PREFIX_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?P<prefix>T\d+)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>tp\d+)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>wave\d+)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>ses-[A-Za-z0-9]+)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>pre)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>post)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>baseline)[_-].+", re.IGNORECASE),
    re.compile(r"^(?P<prefix>fu\d+)[_-].+", re.IGNORECASE),
)

_SUFFIX_PATTERN: re.Pattern[str] = re.compile(
    r".+(?P<sep>[_-])(?P<token>T\d+|tp\d+|wave\d+|ses-[A-Za-z0-9]+|pre|post|baseline|fu\d+)$",
    re.IGNORECASE,
)


def detect_wide_session_prefixes(columns: list[str], min_count: int = 3) -> list[str]:
    """Return detected session prefixes in wide-format columns.

    Prefixes are retained in first-seen case and must appear at least
    ``min_count`` times to reduce false positives.
    """
    from collections import Counter

    counts: Counter[str] = Counter()
    case_map: dict[str, str] = {}

    for col in columns:
        for pattern in _PREFIX_PATTERNS:
            match = pattern.match(str(col))
            if not match:
                continue
            prefix = match.group("prefix")
            key = prefix.upper()
            counts[key] += 1
            case_map.setdefault(key, prefix)
            break

    detected_prefixes = [
        case_map[key] for key, count in counts.items() if count >= min_count
    ]
    if detected_prefixes:
        return detected_prefixes

    # Fallback: detect suffix tokens like ADS01_pre / ADS01_post / score_T1.
    suffix_counts: Counter[str] = Counter()
    suffix_case_map: dict[str, str] = {}
    for col in columns:
        match = _SUFFIX_PATTERN.match(str(col))
        if not match:
            continue
        indicator = f"{match.group('sep')}{match.group('token')}"
        key = indicator.upper()
        suffix_counts[key] += 1
        suffix_case_map.setdefault(key, indicator)

    return [
        suffix_case_map[key]
        for key, count in suffix_counts.items()
        if count >= min_count
    ]


def _indicator_uses_structural_delimiters(indicator: str) -> bool:
    # Any punctuation-delimited token (e.g. ".1", "_pre", "-post") should
    # be matched as a structural marker rather than requiring word boundaries.
    return any(char in str(indicator) for char in "_.- ")


def _find_indicator_spans(column_name: str, indicator: str) -> list[tuple[int, int]]:
    """Return valid case-insensitive indicator spans for a column name."""
    column_text = str(column_name)
    indicator_text = str(indicator)
    if not indicator_text:
        return []

    spans: list[tuple[int, int]] = []
    for match in re.finditer(re.escape(indicator_text), column_text, re.IGNORECASE):
        start, end = match.span()
        if _indicator_uses_structural_delimiters(indicator_text):
            spans.append((start, end))
            continue

        previous_char = column_text[start - 1] if start > 0 else ""
        next_char = column_text[end] if end < len(column_text) else ""
        previous_ok = start == 0 or not previous_char.isalnum()
        next_ok = end == len(column_text) or not next_char.isalnum()
        if previous_ok and next_ok:
            spans.append((start, end))

    return spans


def _strip_indicator_from_column_name(
    column_name: str,
    indicator: str,
    *,
    span: tuple[int, int] | None = None,
) -> str:
    """Remove one case-insensitive indicator occurrence and normalize separators."""
    column_text = str(column_name)
    indicator_text = str(indicator)
    match_span = span
    if match_span is None:
        spans = _find_indicator_spans(column_text, indicator_text)
        if len(spans) != 1:
            return column_text
        match_span = spans[0]

    start, end = match_span
    before = column_text[:start]
    after = column_text[end:]
    joiner = ""
    if before and after and before[-1].isalnum() and after[0].isalnum():
        if indicator_text.startswith("_") or indicator_text.endswith("_"):
            joiner = "_"
        elif indicator_text.startswith("-") or indicator_text.endswith("-"):
            joiner = "-"

    stripped = before + joiner + after
    stripped = re.sub(r"[_-]{2,}", lambda match: match.group(0)[0], stripped)
    stripped = stripped.strip("_-")
    return stripped or column_text


def inspect_wide_to_long_columns(
    columns: list[str],
    *,
    session_indicators: list[str] | None = None,
    session_prefixes: list[str] | None = None,
) -> dict[str, Any]:
    """Inspect how wide-format columns map to session indicators and output names."""
    indicators = session_indicators or session_prefixes or []
    if not indicators:
        raise ValueError("No session indicators provided for wide-to-long conversion")

    indicator_upper_to_cols: dict[str, list[str]] = {
        indicator.upper(): [] for indicator in indicators
    }
    rename_map: dict[str, str] = {}
    matched_columns: list[dict[str, str]] = []
    ambiguous_columns: list[dict[str, Any]] = []

    for column in columns:
        column_text = str(column)
        unique_matches: list[dict[str, str | tuple[int, int]]] = []
        repeated_indicator_matches: list[dict[str, Any]] = []

        for indicator in indicators:
            spans = _find_indicator_spans(column_text, indicator)
            if len(spans) > 1:
                repeated_indicator_matches.append(
                    {
                        "indicator": indicator,
                        "match_count": len(spans),
                    }
                )
            elif len(spans) == 1:
                unique_matches.append(
                    {
                        "indicator": indicator,
                        "span": spans[0],
                        "output_column": _strip_indicator_from_column_name(
                            column_text,
                            indicator,
                            span=spans[0],
                        ),
                    }
                )

        if repeated_indicator_matches:
            ambiguous_columns.append(
                {
                    "column": column_text,
                    "reason": "indicator-occurs-multiple-times",
                    "details": repeated_indicator_matches,
                }
            )
            continue

        if len(unique_matches) > 1:
            ambiguous_columns.append(
                {
                    "column": column_text,
                    "reason": "multiple-indicators-match",
                    "details": [
                        {
                            "indicator": str(match["indicator"]),
                            "output_column": str(match["output_column"]),
                        }
                        for match in unique_matches
                    ],
                }
            )
            continue

        if not unique_matches:
            continue

        match = unique_matches[0]
        indicator = str(match["indicator"])
        indicator_upper_to_cols[indicator.upper()].append(column_text)
        rename_map[column_text] = str(match["output_column"])
        matched_columns.append(
            {
                "column": column_text,
                "indicator": indicator,
                "output_column": str(match["output_column"]),
            }
        )

    matched_set = set(rename_map)
    shared_cols = [str(column) for column in columns if str(column) not in matched_set]

    return {
        "indicators": list(indicators),
        "indicator_upper_to_cols": indicator_upper_to_cols,
        "rename_map": rename_map,
        "matched_columns": matched_columns,
        "ambiguous_columns": ambiguous_columns,
        "shared_columns": shared_cols,
    }


def _format_ambiguous_indicator_error(ambiguous_columns: list[dict[str, Any]]) -> str:
    examples: list[str] = []
    for item in ambiguous_columns[:3]:
        details = item.get("details") or []
        if item.get("reason") == "indicator-occurs-multiple-times":
            detail_text = ", ".join(
                f"{detail.get('indicator')} x{detail.get('match_count')}"
                for detail in details
            )
            examples.append(f"{item.get('column')} ({detail_text})")
        else:
            detail_text = ", ".join(
                str(detail.get("indicator"))
                for detail in details
                if detail.get("indicator")
            )
            examples.append(f"{item.get('column')} ({detail_text})")

    message = (
        "Ambiguous session indicator matches found. Use a more specific indicator and "
        "check the rename preview."
    )
    if examples:
        message += " Examples: " + "; ".join(examples)
    return message


def _refuse_lost_columns(plan: dict[str, Any], added_column: str) -> None:
    """A column that keeps its name must not be replaced by a stripped one or by the column added here."""
    shared_cols, rename_map, matched_columns = plan["shared_columns"], plan["rename_map"], plan["matched_columns"]
    new_names = {*rename_map.values(), added_column}
    taken = [column for column in shared_cols if column in new_names]
    if added_column in rename_map.values():
        taken.append(added_column)
    # Two wide columns of one session that strip to the same name (T1_score and score_T1).
    sources = Counter((m["indicator"], m["output_column"]) for m in matched_columns)
    taken += [new_name for (_, new_name), count in sources.items() if count > 1]
    if taken:
        names = ", ".join(f"'{column}'" for column in dict.fromkeys(taken))
        raise ValueError(
            f"Wide-to-long would lose data: {names} already exists and would be replaced. "
            "Rename that column in the input file first."
        )


def summarize_non_unique_id_values(
    df: Any,
    *,
    id_column: str,
    max_examples: int = 5,
) -> dict[str, Any]:
    """Summarize non-unique non-empty values for an ID column."""
    import pandas as pd

    column_name = str(id_column or "").strip()
    if not column_name:
        raise ValueError("ID column must be provided for uniqueness checks")
    if column_name not in df.columns:
        raise ValueError(f"Selected ID column '{column_name}' not found in input")

    counts: dict[str, int] = {}
    non_empty_rows = 0
    for value in df[column_name].tolist():
        if pd.isna(value):
            continue
        text = str(value).strip()
        if not text:
            continue
        non_empty_rows += 1
        counts[text] = counts.get(text, 0) + 1

    duplicate_counts: list[tuple[str, int]] = [
        (value, count) for value, count in counts.items() if count > 1
    ]
    duplicate_counts.sort(key=lambda item: (-item[1], item[0]))
    duplicates = [
        {"id_value": value, "row_count": count}
        for value, count in duplicate_counts
    ]

    return {
        "id_column": column_name,
        "rows_total": int(len(df)),
        "non_empty_id_rows": non_empty_rows,
        "non_unique_id_count": len(duplicates),
        "non_unique_examples": duplicates[: max(int(max_examples or 1), 1)],
    }


def resolve_wide_to_long_id_uniqueness(
    df: Any,
    *,
    source_format: str,
    explicit_id_column: str | None = None,
    max_examples: int = 5,
) -> dict[str, Any]:
    """Resolve the wide-table ID column and enforce non-empty ID uniqueness."""
    columns = [str(column) for column in df.columns]
    resolution = resolve_participants_id_selection(
        columns,
        source_format,
        explicit_id_column=explicit_id_column,
    )

    if bool(resolution.get("id_selection_required")):
        suggested = str(resolution.get("suggested_id_column") or "").strip()
        suffix = f" Suggested column: '{suggested}'." if suggested else ""
        raise ValueError(
            "Select the ID column for wide-to-long uniqueness checks before conversion."
            + suffix
        )

    id_column = str(resolution.get("resolved_id_column") or "").strip()
    if not id_column:
        raise ValueError(
            "Could not resolve an ID column for wide-to-long uniqueness checks."
        )

    summary = summarize_non_unique_id_values(
        df,
        id_column=id_column,
        max_examples=max_examples,
    )

    duplicate_count = int(summary.get("non_unique_id_count") or 0)
    if duplicate_count > 0:
        examples = summary.get("non_unique_examples") or []
        example_text = ", ".join(
            f"{item.get('id_value')} x{item.get('row_count')}"
            for item in examples
            if isinstance(item, dict)
        )
        if example_text:
            example_text = f" Examples: {example_text}."
        raise ValueError(
            "Selected input data has non-unique values for the selected ID column "
            f"'{id_column}'. Found {duplicate_count} duplicate ID value(s)."
            f"{example_text} "
            "Ensure each ID appears only once in the wide table before conversion."
        )

    return {
        "id_column": id_column,
        "id_resolution": resolution,
        "id_uniqueness": summary,
    }


def find_empty_data_rows(
    df: Any,
    *,
    id_column: str,
    data_columns: list[str],
) -> list[dict[str, Any]]:
    """Return participants whose session-coded data columns are all empty.

    A participant who dropped out before any measurement may still have an
    ID (and admin columns like a group code) while every wide-format
    session-coded column is blank. Converting such a row would otherwise
    silently emit "empty" long-format rows with no visible signal that
    anything is missing. Callers use this to warn about or exclude those
    rows before calling :func:`convert_wide_to_long_dataframe`.
    """
    import pandas as pd

    column_name = str(id_column or "").strip()
    if not column_name:
        raise ValueError("ID column must be provided to check for empty data rows")

    # Look up columns by position rather than by label (`row[col]` /
    # `df[col]`) so a duplicate-named column elsewhere in a real-world export
    # can't turn a single-cell lookup into a multi-column Series and raise
    # "truth value of a Series is ambiguous" deep inside this scan. Keep every
    # position per name (not just the first/last) so a value in any duplicate
    # occurrence of a data column still counts as "has data".
    positions_by_name: dict[str, list[int]] = {}
    for i, c in enumerate(df.columns):
        positions_by_name.setdefault(str(c), []).append(i)

    if column_name not in positions_by_name:
        raise ValueError(f"ID column '{column_name}' not found in input")
    id_position = positions_by_name[column_name][0]

    present_positions = [
        pos
        for c in data_columns
        for pos in positions_by_name.get(str(c), [])
    ]
    if not present_positions:
        return []

    empty_rows: list[dict[str, Any]] = []
    for row_pos in range(len(df)):
        has_any_value = False
        for col_pos in present_positions:
            value = df.iat[row_pos, col_pos]
            if pd.isna(value):
                continue
            if str(value).strip():
                has_any_value = True
                break
        if not has_any_value:
            idx = df.index[row_pos]
            id_value = df.iat[row_pos, id_position]
            empty_rows.append(
                {
                    "row_index": int(idx),
                    "id_value": None if pd.isna(id_value) else str(id_value).strip(),
                }
            )

    return empty_rows


def convert_wide_to_long_dataframe(
    df: Any,
    *,
    session_indicators: list[str] | None = None,
    session_prefixes: list[str] | None = None,
    session_column_name: str = "session",
    session_value_map: dict[str, str] | None = None,
    run_indicators: list[str] | None = None,
    run_column_name: str = "run",
    run_value_map: dict[str, str] | None = None,
) -> Any:
    """Convert wide session-coded columns into long rows.

    Example:
    - ``T1_score``, ``T2_score`` -> ``score`` with two rows and ``session`` in {T1,T2}.
    - ``score_T1``, ``score_T2`` also work when using ``session_indicators=["T1", "T2"]``.
    - With ``session_value_map={"T1": "pre", "T2": "post"}``, the session
        values become {pre, post}.
    - ``run_indicators=["run1", "run2"]`` performs a second pass on the session-long
        result, further splitting run-coded columns and adding a run column.
    """
    plan = inspect_wide_to_long_columns(
        [str(col) for col in df.columns],
        session_indicators=session_indicators,
        session_prefixes=session_prefixes,
    )
    indicators = plan["indicators"]
    indicator_upper_to_cols = plan["indicator_upper_to_cols"]
    matched_set = set(plan["rename_map"])
    if plan["ambiguous_columns"]:
        raise ValueError(_format_ambiguous_indicator_error(plan["ambiguous_columns"]))
    if not matched_set:
        raise ValueError(
            "No columns found for the selected session indicators: "
            + ", ".join(indicators)
        )

    shared_cols = plan["shared_columns"]
    _refuse_lost_columns(plan, session_column_name)

    long_frames = []
    normalized_value_map = {
        str(key).strip().upper(): str(value).strip()
        for key, value in (session_value_map or {}).items()
        if str(key).strip() and str(value).strip()
    }

    for indicator in indicators:
        indicator_upper = indicator.upper()
        matched_cols = indicator_upper_to_cols[indicator_upper]
        if not matched_cols:
            continue

        sub = df[shared_cols + matched_cols].copy()

        rename_map = {col: plan["rename_map"].get(col, col) for col in matched_cols}

        sub = sub.rename(columns=rename_map)
        sub[session_column_name] = normalized_value_map.get(indicator_upper, indicator)
        long_frames.append(sub)

    if not long_frames:
        raise ValueError(
            "No data could be converted. Ensure session indicators match your column names."
        )

    import pandas as pd

    long_df = pd.concat(long_frames, ignore_index=True)

    if run_indicators:
        long_df = _apply_run_pass(
            long_df,
            run_indicators=run_indicators,
            run_column_name=run_column_name,
            run_value_map=run_value_map,
            session_column_name=session_column_name,
        )

    return long_df


def _apply_run_pass(
    df: Any,
    *,
    run_indicators: list[str],
    run_column_name: str,
    run_value_map: dict[str, str] | None,
    session_column_name: str,
) -> Any:
    """Second-pass: expand run-coded columns in an already-session-long DataFrame."""
    import pandas as pd

    meta_cols = [c for c in df.columns if c == session_column_name]
    data_cols = [c for c in df.columns if c != session_column_name]

    plan = inspect_wide_to_long_columns(data_cols, session_indicators=run_indicators)
    if plan["ambiguous_columns"]:
        raise ValueError(_format_ambiguous_indicator_error(plan["ambiguous_columns"]))
    matched_set = set(plan["rename_map"])
    if not matched_set:
        raise ValueError(
            "No columns found for the selected run indicators: "
            + ", ".join(run_indicators)
        )

    shared_cols = plan["shared_columns"]
    normalized_value_map = {
        str(k).strip().upper(): str(v).strip()
        for k, v in (run_value_map or {}).items()
        if str(k).strip() and str(v).strip()
    }

    _refuse_lost_columns(plan, run_column_name)

    run_frames = []
    for indicator in plan["indicators"]:
        indicator_upper = indicator.upper()
        matched_cols = plan["indicator_upper_to_cols"][indicator_upper]
        if not matched_cols:
            continue

        sub = df[meta_cols + shared_cols + matched_cols].copy()
        rename_map = {col: plan["rename_map"].get(col, col) for col in matched_cols}
        sub = sub.rename(columns=rename_map)
        sub[run_column_name] = normalized_value_map.get(indicator_upper, indicator)
        run_frames.append(sub)

    if not run_frames:
        raise ValueError(
            "No data could be converted. Ensure run indicators match your column names."
        )

    return pd.concat(run_frames, ignore_index=True)
