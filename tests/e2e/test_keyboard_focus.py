"""Keyboard users must see where they are: in the WCAG enhanced view, the focused control has a visible outline on every page."""

import pytest

from tests.e2e.pages import PAGES


# the focused control, or the label that stands in for a visually hidden input
OUTLINE_OF_FOCUSED = """(() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const seen = x => { const r = x.getBoundingClientRect(); return r.width > 2 && r.height > 2 && +getComputedStyle(x).opacity > 0; };
  const t = seen(e) ? e : [e.previousElementSibling, e.nextElementSibling].find(x => x && x.matches('label') && seen(x));
  const name = e.outerHTML.slice(0, 90);
  if (!t) return [name, 'invisible'];
  const s = getComputedStyle(t);
  return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 3 ? null : [name, s.outlineStyle + ' ' + s.outlineWidth];
})()"""


@pytest.mark.parametrize("path", PAGES)
def test_tabbing_shows_a_thick_outline_on_every_control(app_page, studio_url, path):
    app_page.goto(f"{studio_url}{path}", wait_until="networkidle")
    # the WCAG enhanced view is the Settings switch "wcag_enhanced_view" (off by default); this is the "on" look
    app_page.evaluate("document.documentElement.setAttribute('data-wcag', '')")
    app_page.emulate_media(reduced_motion="reduce")
    bad = []
    for _ in range(150):  # ponytail: the first 150 tab stops; raise it if a page grows longer
        app_page.keyboard.press("Tab")
        found = app_page.evaluate(OUTLINE_OF_FOCUSED)
        if found and found not in bad:
            bad.append(found)
    assert bad == []


@pytest.mark.parametrize("path", PAGES)
def test_first_tab_stop_is_a_skip_link_to_the_main_content(app_page, studio_url, path):
    app_page.goto(f"{studio_url}{path}", wait_until="networkidle")
    app_page.keyboard.press("Tab")
    first = app_page.evaluate("[document.activeElement.getAttribute('href'), document.activeElement.textContent.trim()]")
    assert first == ["#main-content", "Skip to main content"], first
    assert app_page.evaluate("!!document.querySelector('main#main-content')")
