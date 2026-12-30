"""axe-core on every Studio page in the WCAG enhanced view: no WCAG 2.2 A/AA violation."""

import pytest

from tests.e2e.pages import PAGES
from tests.e2e.test_accessibility_states import wcag_violations


@pytest.mark.parametrize("path", PAGES)
def test_page_has_no_accessibility_violations(app_page, studio_url, path):
    app_page.goto(f"{studio_url}{path}", wait_until="networkidle")
    found = wcag_violations(app_page)  # in the WCAG enhanced view (Settings switch, off by default)
    assert found == [], f"axe violations on {path}: {found}"


@pytest.mark.parametrize("path", PAGES + ["/specifications/survey"])
def test_page_reflows_at_320_px_without_sideways_scrolling(app_page, studio_url, path):
    app_page.set_viewport_size({"width": 320, "height": 800})  # WCAG 1.4.10: the same as 400% zoom on 1280
    app_page.goto(f"{studio_url}{path}", wait_until="networkidle")
    app_page.evaluate("document.documentElement.setAttribute('data-wcag', '')")
    # a wide font: the system font differs per platform, and a page that only just fits on one overflows on another
    app_page.evaluate("document.body.style.fontFamily = 'Courier New, Liberation Mono, monospace'")
    app_page.wait_for_timeout(600)
    width = app_page.evaluate("document.documentElement.scrollWidth")
    too_wide = app_page.evaluate(
        "[...document.querySelectorAll('body *')]"
        ".filter(e => e.getBoundingClientRect().right > 321 && [...e.children].every(c => c.getBoundingClientRect().right <= 321))"
        ".slice(0, 8).map(e => Math.round(e.getBoundingClientRect().right) + ' ' + e.outerHTML.slice(0, 100))"
    )
    # the width decides: an overflowing ::after (accordion arrow) belongs to no element in the list
    assert width <= 320, f"{path} is {width}px wide: {too_wide}"


@pytest.mark.parametrize("path", PAGES)
def test_form_control_borders_have_3_to_1_contrast(app_page, studio_url, path):
    """WCAG 1.4.11, which axe does not check."""
    app_page.goto(f"{studio_url}{path}", wait_until="networkidle")
    app_page.evaluate("document.documentElement.setAttribute('data-wcag', '')")
    app_page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # closed ones are not drawn
    app_page.wait_for_timeout(600)
    faint = app_page.evaluate(BORDER_CONTRAST)
    assert faint == [], faint


# every enabled control's border against the first opaque background behind it
BORDER_CONTRAST = """(() => {
  const rgba = c => { const v = (c.match(/[\\d.]+/g) || []).map(Number); return v.length < 4 ? [...v, 1] : v; };
  const lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b; };
  const found = [];
  for (const e of document.querySelectorAll('input:not([type=hidden]):not([type=file]):not([type=range]), select, textarea')) {
    if (e.disabled || !e.offsetParent || e.closest('.visually-hidden, .btn-check')) continue;
    let p = e.parentElement, bg = [255, 255, 255, 1];
    while (p) { const c = rgba(getComputedStyle(p).backgroundColor); if (c[3] > .5) { bg = c; break; } p = p.parentElement; }
    const s = getComputedStyle(e), border = rgba(s.borderTopColor);
    const mixed = [0, 1, 2].map(i => border[i] * border[3] + bg[i] * (1 - border[3]));
    const a = lum(mixed), b = lum(bg), ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < 3 || parseFloat(s.borderTopWidth) === 0)
      found.push(ratio.toFixed(2) + ' ' + s.borderTopColor + ' ' + e.tagName + '#' + e.id + '.' + e.className);
  }
  return found.slice(0, 12);
})()"""
