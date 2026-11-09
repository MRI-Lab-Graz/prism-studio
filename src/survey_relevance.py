"""Translate a "show only if" condition between LimeSurvey and PRISM syntax.

PRISM:       THQ01 == 1 and THQ02 != "x"
LimeSurvey:  ((THQ01.NAOK == "A1")) && ((THQ02.NAOK != "x"))

Only comparisons joined by and/or/&&/|| and parentheses are translated;
anything else (function calls, arithmetic, ...) returns None.
"""

from __future__ import annotations

import re

# variable, optional .NAOK, operator, quoted or bare value
_COMPARISON = re.compile(
    r"""(?<![\w.])(\w+)(?:\.NAOK)?\s*(==|!=|<=|>=|<|>)\s*
        (?:"([^"]*)"|'([^']*)'|(-?\d+(?:\.\d+)?))(?!\w)""",
    re.VERBOSE,
)
_LEFTOVER = re.compile(r"[\s()&|]*")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_WORD_OPS = re.compile(r"\b(?:and|or)\b")


def _unwrap(expr: str) -> str:
    """Strip whitespace and parentheses that enclose the whole expression."""
    expr = expr.strip()
    while expr.startswith("(") and expr.endswith(")"):
        depth = 0
        for i, ch in enumerate(expr):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and i < len(expr) - 1:
                return expr
        expr = expr[1:-1].strip()
    return expr


def _translate(expr: str, render) -> str | None:
    """Replace every comparison via render(var, op, value); None if impossible."""
    failed = False

    def sub(m: re.Match) -> str:
        nonlocal failed
        value = next(g for g in m.groups()[2:] if g is not None)
        out = render(m.group(1), m.group(2), value)
        if out is None:
            failed = True
            return ""
        return out

    result = _COMPARISON.sub(sub, expr)
    if failed:
        return None
    # what is left once comparisons are gone must be glue only
    leftover = _WORD_OPS.sub("", _COMPARISON.sub("", expr))
    if not _LEFTOVER.fullmatch(leftover):
        return None
    return result


def from_limesurvey(
    expr: str, variables: dict[str, str], answer_codes: dict[str, dict[str, str]]
) -> str | None:
    """LimeSurvey equation -> PRISM Relevance, or None if not translatable."""

    def render(var, op, value):
        item = variables.get(var)
        if item is None:
            return None
        value = answer_codes.get(item, {}).get(value, value)
        shown = value if _NUMBER.fullmatch(value) else f'"{value}"'
        return f"{item} {op} {shown}"

    out = _translate(_unwrap(expr), render)
    if out is None:
        return None
    out = re.sub(r"\s*&&\s*", " and ", out)
    out = re.sub(r"\s*\|\|\s*", " or ", out)
    return _unwrap(re.sub(r"\(\(([^()]*)\)\)", r"(\1)", out))


def to_limesurvey(
    expr: str, ls_codes: dict[str, str], value_codes: dict[str, dict[str, str]]
) -> str | None:
    """PRISM Relevance -> LimeSurvey equation, or None if not translatable."""

    def render(item, op, value):
        code = ls_codes.get(item)
        if code is None:
            return None
        value = value_codes.get(item, {}).get(value, value)
        return f'(({code}.NAOK {op} "{value}"))'

    out = _translate(_unwrap(expr), render)
    if out is None:
        return None
    out = re.sub(r"\band\b", "&&", out)
    return re.sub(r"\bor\b", "||", out)
