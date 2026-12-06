"""The animated logo: still for reduced motion wherever it moves, and sharp on the Studio home page."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERO = "app/templates/includes/home/hero.html"


@pytest.mark.parametrize("page", ["README.md", "docs/index.rst", HERO])
def test_every_animated_logo_has_a_still_for_reduced_motion(page):
    text = (ROOT / page).read_text(encoding="utf-8")
    picture = next(p for p in re.findall(r"<picture>.*?</picture>", text, re.S) if "prism_logo" in p)
    first = re.search(r"<source[^>]*>", picture)[0]  # the browser takes the first source that matches

    assert "(prefers-reduced-motion: reduce)" in first and "animated" not in first
    assert "prism_logo_animated.webp" in picture


def test_the_home_page_logos_have_the_full_width_of_the_art():
    text = (ROOT / HERO).read_text(encoding="utf-8")
    width = int(re.search(r'width="(\d+)"', text)[1])
    files = re.findall(r"img/(prism_logo\w*\.webp)", text)

    assert len(files) == 2
    for name in files:
        data = (ROOT / "app" / "static" / "img" / name).read_bytes()
        assert data[12:16] == b"VP8X"
        assert int.from_bytes(data[24:27], "little") + 1 == width, name
