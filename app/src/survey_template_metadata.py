"""Helpers for reading canonical study-level metadata from PRISM survey templates.

Canonical field name (introduced in schema v0.2):
  - ``Study.ShortName``   (was ``Study.Abbreviation``)

Both keys are supported for backward compatibility with project-local templates
that have not yet been migrated. The item count is derived from the items.
"""

from __future__ import annotations

from typing import Any

from src.template_info import count_items


def get_study_short_name(study: dict[str, Any], language: str | None = None) -> str:
    """Return the short name / abbreviation for a survey.

    Prefers the canonical ``ShortName`` key; falls back to legacy ``Abbreviation``.
    If ``ShortName`` is a translation dict, *language* (default ``"en"``) is used.

    Args:
        study: The ``Study`` sub-dict of a PRISM survey template.
        language: BCP-47 language tag for i18n lookups, e.g. ``"en"`` or ``"de"``.

    Returns:
        The short name string, or ``""`` if absent.
    """
    value = study.get("ShortName") or study.get("Abbreviation")
    if not value:
        return ""
    if isinstance(value, dict):
        lang = language or "en"
        return str(value.get(lang) or value.get("en") or next(iter(value.values()), ""))
    return str(value)


def get_template_item_count(template: dict[str, Any]) -> int | None:
    """Return the number of items in a survey template (derived, never stored).

    Returns ``None`` if the template has no items.
    """
    return count_items(template) or None
