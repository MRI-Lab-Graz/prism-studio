"""A flashed message can have several lines (`modality-version update` lists each failing template): the page
must show them as lines, and only flash text gets that treatment (other alerts hold template whitespace)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_flash_text_is_in_its_own_span_and_the_theme_keeps_its_line_breaks():
    base = (ROOT / "app/templates/base.html").read_text(encoding="utf-8")
    theme = (ROOT / "app/static/css/studio-theme.css").read_text(encoding="utf-8")

    assert '<span class="flash-message">{{ message }}</span>' in base
    assert re.search(r"\.flash-message\s*\{[^}]*white-space:\s*pre-line", theme)
