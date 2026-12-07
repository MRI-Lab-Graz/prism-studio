"""Themed parts live in the theme; a page must not carry its own copy (see CLAUDE.md, "One theme for every page")."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# page files that already use the theme; add a page here when it has been moved
THEMED_PAGE_FILES = [
    "app/static/js/template-editor.js",
    "app/static/css/template-editor.css",
    "app/templates/template_editor.html",
]
# markers of the old per-page look: field tiles, rings, "complete" badge, hand-built field labels
OLD_PAGE_LOOK = ["te-field", "te-item-field", "te-ring", "te-section-badge", "completionRings"]


def test_themed_pages_have_no_page_local_copies_of_themed_parts():
    for rel in THEMED_PAGE_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for marker in OLD_PAGE_LOOK:
            assert marker not in text, f"{rel} still has {marker!r}: use the theme part instead"


def test_editor_builds_field_headings_only_through_the_theme():
    js = (ROOT / "app/static/js/template-editor.js").read_text(encoding="utf-8")
    assert "schema-hint" not in js


CONTRIBUTE_PAGE = ["app/templates/specifications_contribute.html", "app/static/js/modules/specification/contribute.js"]


def test_contribute_page_builds_field_headings_through_the_theme():
    html, js = ((ROOT / rel).read_text(encoding="utf-8") for rel in CONTRIBUTE_PAGE)
    assert '<label class="form-label' not in html, "use the field_label macro"
    assert '"form-label' not in js, "use StudioTheme.fieldLabel"
    assert "StudioTheme.fieldLabel" in js


def test_every_alert_colour_a_page_uses_is_themed():
    # Bootswatch draws an unthemed variant in its own blue; the theme must restyle every one a page uses.
    theme = (ROOT / "app/static/css/studio-theme.css").read_text(encoding="utf-8")
    used = set()
    for path in [*(ROOT / "app/templates").rglob("*.html"), *(ROOT / "app/static/js").rglob("*.js")]:
        if "vendor" not in path.parts:
            used |= set(re.findall(r"\balert-(primary|secondary|success|info|warning|danger|light|dark)\b", path.read_text(encoding="utf-8")))
    missing = sorted(v for v in used if f".alert-{v}" not in theme)
    assert not missing, f"studio-theme.css does not style .alert-{missing}"
    assert ".list-group-item.active" in theme
