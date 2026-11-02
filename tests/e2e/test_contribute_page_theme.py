"""The Propose changes page looks like the project page (CLAUDE.md: the project page is the reference)."""

GREEN = "rgb(31, 139, 92)"  # --studio-semantic-primary


def test_contribute_page_uses_the_theme(bare_page, studio_url):
    page = bare_page
    page.goto(f"{studio_url}/specifications/contribute", wait_until="networkidle")
    assert page.locator(".studio-page-header h2").inner_text().strip() == "Propose changes"
    style = "(e, p) => getComputedStyle(e)[p]"
    assert page.locator(".list-group-item.active").evaluate(style, "backgroundColor") == GREEN
    # the sidebar's group headings are small, muted h6-style headings, not page titles
    assert page.locator("nav h2.h6").first.evaluate(style, "fontSize") == "16px"
    page.select_option("#spec-kind", "biometrics")
    page.locator("#spec-sections .sm-section-toggle").first.click()
    assert page.locator("#spec-sections label.studio-field-label").count() > 0
    assert page.locator("#spec-step2-rule").evaluate(style, "backgroundColor") != "rgb(66, 133, 244)"
