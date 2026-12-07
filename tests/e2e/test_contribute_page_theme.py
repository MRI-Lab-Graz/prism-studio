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


def test_links_in_themed_alerts_are_readable(bare_page, studio_url):
    page = bare_page
    page.goto(f"{studio_url}/specifications/contribute", wait_until="networkidle")
    for variant in ("alert-primary", "alert-secondary", "alert-light"):
        text, link = page.evaluate(
            """(variant) => {
                const box = document.createElement('div');
                box.className = 'alert ' + variant;
                box.innerHTML = '<a href="#">a link</a>';
                document.querySelector('.studio-page-shell').appendChild(box);
                return [getComputedStyle(box).color, getComputedStyle(box.firstChild).color];
            }""",
            variant,
        )
        assert link == text, variant


def test_radio_heading_sits_above_its_radios(bare_page, studio_url):
    page = bare_page
    page.goto(f"{studio_url}/specifications/contribute", wait_until="networkidle")
    page.evaluate("""() => {
        for (const id of ['spec-panel-metric', 'spec-m-form', 'spec-m-kind-box']) document.getElementById(id).hidden = false;
    }""")
    box = page.get_by_role("group", name="What does it record?")
    heading = box.locator(".studio-field-label").bounding_box()
    radio = box.locator("#spec-m-kind-unit").bounding_box()
    assert heading["y"] + heading["height"] <= radio["y"] + 1
