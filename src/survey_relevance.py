"""Translate a "show only if" condition between LimeSurvey and PRISM syntax.

PRISM:       THQ01 == 1 and THQ02 != "x"
LimeSurvey:  ((THQ01.NAOK == "A1")) && ((THQ02.NAOK != "x"))

Only ==/!= comparisons joined by and/or/&&/|| and balanced parentheses are
translated. None means "not translatable" (anything else, an unknown
variable, or a value holding a double quote).
"""

from __future__ import annotations

import re

# One token: a comparison, a parenthesis, an operator, or whitespace.
_TOKEN = re.compile(
    r"""(?P<cmp>(?P<var>\w+)(?:\.NAOK)?\s*(?P<op>==|!=)\s*
          (?:"(?P<dq>[^"]*)"|'(?P<sq>[^']*)'|(?P<num>-?\d+(?:\.\d+)?)(?!\w)))
      | (?P<par>[()])
      | (?P<bool>&&|\|\||\band\b|\bor\b)
      | (?P<ws>\s+)""",
    re.VERBOSE,
)
_WORDS = {"&&": "and", "and": "and", "||": "or", "or": "or"}


def _tokens(expr: str) -> list[tuple[str, str, str, str]] | None:
    """Split into (kind, var, op, value) tokens; None if malformed.

    Operators and parentheses are checked as a sequence, so values are never
    looked at by anything but the comparison pattern itself.
    """
    toks, pos, depth, want_operand = [], 0, 0, True
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m:
            return None
        pos = m.end()
        if m.group("ws"):
            continue
        if m.group("cmp"):
            if not want_operand:
                return None
            value = next(m.group(g) for g in ("dq", "sq", "num") if m.group(g) is not None)
            toks.append(("cmp", m.group("var"), m.group("op"), value))
            want_operand = False
        elif m.group("par") == "(":
            if not want_operand:
                return None
            depth += 1
            toks.append(("(", "", "", ""))
        elif m.group("par") == ")":
            depth -= 1
            if want_operand or depth < 0:
                return None
            toks.append((")", "", "", ""))
        else:
            if want_operand:
                return None
            toks.append(("bool", "", "", _WORDS[m.group("bool")]))
            want_operand = True
    if want_operand or depth:
        return None
    return toks


def _unwrap(toks: list) -> list:
    """Drop parentheses that enclose the whole expression."""
    while toks[0][0] == "(" and toks[-1][0] == ")":
        depth = 0
        for i, t in enumerate(toks):
            depth += (t[0] == "(") - (t[0] == ")")
            if depth == 0 and i < len(toks) - 1:
                return toks
        toks = toks[1:-1]
    return toks


def _collapse(toks: list) -> list:
    """((cmp)) -> (cmp)."""
    out = list(toks)
    i = 0
    while i <= len(out) - 5:
        kinds = [t[0] for t in out[i : i + 5]]
        if kinds == ["(", "(", "cmp", ")", ")"]:
            del out[i], out[i + 3]  # outer "(" and the matching ")"
        else:
            i += 1
    return out


def _translate(expr: str, render_cmp, bool_text: dict[str, str], collapse: bool):
    toks = _tokens(expr)
    if not toks:
        return None
    if collapse:
        toks = _collapse(toks)
    toks = _unwrap(toks)
    parts = []
    for kind, var, op, value in toks:
        if kind == "cmp":
            text = render_cmp(var, op, value)
            if text is None:
                return None
            parts.append(text)
        elif kind == "bool":
            parts.append(f" {bool_text[value]} ")
        else:
            parts.append(kind)
    return "".join(parts)


def _to_prism(expr: str, item_of, answer_codes: dict[str, dict[str, str]]) -> str | None:
    """PRISM Relevance: each variable named by ``item_of(var)``, values renamed by ``answer_codes``."""

    def render(var, op, value):
        item = item_of(var)
        if item is None:
            return None
        value = answer_codes.get(item, {}).get(value, value)
        if '"' in value:
            return None
        shown = value if re.fullmatch(r"-?\d+(?:\.\d+)?", value) else f'"{value}"'
        return f"{item} {op} {shown}"

    return _translate(expr, render, {"and": "and", "or": "or"}, collapse=True)


def from_limesurvey(
    expr: str, variables: dict[str, str], answer_codes: dict[str, dict[str, str]]
) -> str | None:
    """LimeSurvey equation -> PRISM Relevance, or None if not translatable."""
    return _to_prism(expr, variables.get, answer_codes)


def rename_values(expr: str, renamed: dict[str, dict[str, str]]) -> str | None:
    """PRISM Relevance with the compared values of the items in ``renamed`` (item -> {old: new})
    replaced, e.g. after their answer codes got numbers; None if not translatable."""
    return _to_prism(expr, lambda var: var, renamed)


def to_limesurvey(
    expr: str, ls_codes: dict[str, str], value_codes: dict[str, dict[str, str]]
) -> str | None:
    """PRISM Relevance -> LimeSurvey equation, or None if not translatable.

    ``value_codes``: item -> {Levels key: answer code written}. For an item with answers, a
    value that is no Levels key (except "", "not answered") is not translatable.
    """

    def render(item, op, value):
        code = ls_codes.get(item)
        codes = value_codes.get(item) or {}
        if code is None or (codes and value != "" and value not in codes):
            return None  # unknown item, or a value its answers can never hold
        value = codes.get(value, value)
        if '"' in value or "\\" in value:
            return None
        return f'(({code}.NAOK {op} "{value}"))'

    return _translate(expr, render, {"and": "&&", "or": "||"}, collapse=False)
