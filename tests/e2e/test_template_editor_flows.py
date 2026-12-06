"""Template editor in a real browser: empty required fields are red until filled, the section badge and the
readiness bars follow live, and the numbers are the backend's."""

import json
from pathlib import Path

from tests.template_fixtures import bilingual, project_template


def _open_incomplete_template(page, project, studio_url):
    template = bilingual(project_template())  # the language tests need a template that already has a second language
    template["Technical"].pop("Respondent")
    template["Study"].pop("Authors", None)
    (project / "code" / "library" / "survey" / "survey-x.json").write_text(json.dumps(template), encoding="utf-8")
    page.goto(f"{studio_url}/template-editor", wait_until="networkidle")
    page.select_option("#projectTemplateSelect", "survey-x.json")
    page.wait_for_selector("#completionPanel", state="visible")


def _administration(page):
    section = page.locator("details.te-subgroup", has=page.locator(".te-subgroup-title", has_text="Administration"))
    section.locator("summary").click()
    return section


def test_an_empty_required_field_is_red_and_the_section_counts_it(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    administration = _administration(page)

    badge = administration.locator(".te-subgroup-tally .badge")
    assert badge.inner_text() == "Required 3/4" and "bg-danger" in badge.get_attribute("class")
    field = administration.locator("#field_Technical_Respondent")
    assert "is-invalid" in field.get_attribute("class")
    assert page.locator("#teRequiredProgressBar").evaluate("e => e.style.width") != "100%"


def test_filling_the_field_turns_everything_green_without_a_reload(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    administration = _administration(page)

    administration.locator("#field_Technical_Respondent").select_option("self")

    page.wait_for_function("document.querySelector('#teRequiredProgressBar').style.width === '100%'")
    badge = administration.locator(".te-subgroup-tally .badge")
    assert badge.inner_text() == "Required 4/4" and "bg-success" in badge.get_attribute("class")
    assert "is-invalid" not in administration.locator("#field_Technical_Respondent").get_attribute("class")


def test_the_fair_bar_counts_recommended_fields_and_never_blocks(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)

    page.evaluate("document.querySelectorAll('details.te-subgroup').forEach((d) => { d.open = true; })")
    before = page.locator("#teFairScore").inner_text()
    page.locator("#field_Study_DOI").fill("10.1000/182")

    page.wait_for_function(f"document.querySelector('#teFairScore').textContent !== {json.dumps(before)}")
    assert page.locator("#teFairScore").inner_text().split("/")[0].isdigit()


def test_languages_is_a_pull_down_and_the_pick_becomes_a_green_chip(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    section = page.locator("details.te-subgroup", has=page.locator(".te-subgroup-title", has_text="Languages"))
    section.locator("summary").click()

    field = section.locator("[data-field-path='I18n/Languages']")
    field.locator("select").wait_for()
    field.locator("select").select_option("fr")
    page.wait_for_function("() => document.querySelector('#langBadges')?.textContent.includes('fr')")  # the backend adds it
    assert "fr" in page.locator("#langBadges").inner_text()  # the same code as the language bar: item texts get the slot too
    chips = [t.replace("\n", " ") for t in field.locator(".chip-badge").all_inner_texts()]
    assert chips == ["en (English) ×", "de (German) ×", "fr (French) ×"]
    assert field.locator("select option[value='fr']").count() == 0  # a picked language leaves the list
    assert field.locator("select option[value='de']").count() == 0  # so does one the template already has


def test_default_language_offers_the_chosen_languages_and_follows_them(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    section = page.locator("details.te-subgroup", has=page.locator(".te-subgroup-title", has_text="Languages"))
    section.locator("summary").click()
    languages = section.locator("[data-field-path='I18n/Languages']")
    default = section.locator("select[data-field-path='I18n/DefaultLanguage']")
    default.wait_for()
    assert default.locator("option").evaluate_all("o => o.map(x => x.value)") == ["", "en", "de"]

    languages.locator("select").select_option("fr")
    page.wait_for_function("() => document.querySelector('#langBadges')?.textContent.includes('fr')")  # the backend adds it
    assert "fr" in default.locator("option").evaluate_all("o => o.map(x => x.value)")

    default.select_option("fr")
    page.once("dialog", lambda dialog: dialog.accept())
    languages.locator(".chip-badge", has_text="fr").click()
    # the backend runs the removal; the default moves to a language the template still has
    page.wait_for_function("() => !document.querySelector(\"[data-field-path='I18n/DefaultLanguage'] option[value='fr']\")")
    assert default.input_value() == "en"
    assert default.locator("option").evaluate_all("o => o.map(x => x.value)") == ["", "en", "de"]


def _languages_section(page):
    section = page.locator("details.te-subgroup", has=page.locator(".te-subgroup-title", has_text="Languages"))
    section.locator("summary").click()
    return section


def _chip_codes(section):
    return [t.split(" ")[0] for t in section.locator("[data-field-path='I18n/Languages'] .chip-badge").all_inner_texts()]


def test_the_language_bar_adds_from_a_pull_down_and_declares_the_language(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    page.click("#btnAddLang")
    page.locator("#langChooser").select_option("fr")
    page.wait_for_function("() => document.querySelector('#langBadges')?.textContent.includes('fr')")  # the backend adds it
    assert "fr" in page.locator("#langBadges").inner_text()
    assert "fr" in _chip_codes(_languages_section(page))


def test_the_language_bar_removes_from_a_pull_down_and_undeclares_the_language(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#btnRemoveLang")
    page.locator("#langChooser").select_option("en")
    assert "en" not in _chip_codes(_languages_section(page))


def test_removing_a_chip_asks_first_and_declining_keeps_it(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    section = _languages_section(page)
    page.once("dialog", lambda dialog: dialog.dismiss())
    section.locator("[data-field-path='I18n/Languages'] .chip-badge", has_text="en").click()
    assert _chip_codes(section) == ["en", "de"]


def _open_template_without_items(page, project, studio_url):
    template = project_template()
    for key in [k for k in template if k not in {"Technical", "Study", "Metadata", "I18n", "Scoring", "Normative"}]:
        del template[key]
    template["I18n"]["Languages"] = ["en"]
    template["Technical"].pop("Language", None)
    template["I18n"].pop("DefaultLanguage", None)
    (project / "code" / "library" / "survey" / "survey-x.json").write_text(json.dumps(template), encoding="utf-8")
    page.goto(f"{studio_url}/template-editor", wait_until="networkidle")
    page.select_option("#projectTemplateSelect", "survey-x.json")
    page.wait_for_selector("#completionPanel", state="visible")


def test_a_language_added_to_a_template_without_items_shows_in_the_bar(page, project, studio_url):
    _open_template_without_items(page, project, studio_url)
    page.click("#btnAddLang")
    page.locator("#langChooser").select_option("fr")
    page.wait_for_function("() => document.querySelector('#langBadges')?.textContent.includes('fr')")  # the backend adds it
    assert page.locator("#langBadges [data-lang='fr']").count() == 1
    assert page.locator("#langBadges [data-lang='en']").count() == 1  # the declared one is listed too


def test_clicking_a_language_makes_it_the_primary_one(page, project, studio_url):
    _open_template_without_items(page, project, studio_url)
    assert "No primary language set" in page.locator("#langPrimaryBadge").inner_text()
    page.locator("#langBadges [data-lang='en'] [data-lang-primary]").click()
    assert page.locator("#langPrimaryBadge").inner_text() == "Primary: en"
    section = _languages_section(page)
    assert section.locator("select[data-field-path='I18n/DefaultLanguage']").input_value() == "en"


def test_every_language_in_the_bar_has_an_x_that_removes_it(page, project, studio_url):
    _open_template_without_items(page, project, studio_url)
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#langBadges [data-lang='en'] [data-lang-remove]").click()
    page.wait_for_function("() => !document.querySelector(\"#langBadges [data-lang='en']\")")
    assert page.locator("#langBadges [data-lang='en']").count() == 0


def test_nothing_below_the_pickers_shows_until_a_template_is_loaded(page, project, studio_url):
    (project / "code" / "library" / "survey" / "survey-x.json").write_text(json.dumps(project_template()), encoding="utf-8")
    page.goto(f"{studio_url}/template-editor", wait_until="networkidle")

    for hidden in ("#btnValidate", "#languageBar", "#editorViewTabs", "#editorView"):
        assert not page.locator(hidden).is_visible(), hidden

    page.select_option("#projectTemplateSelect", "survey-x.json")
    page.wait_for_selector("#editorViewTabs", state="visible")
    assert page.locator("#btnValidate").is_visible()

    page.click('label[for="modeCreate"]')
    page.click("#btnNew")  # a brand-new template also opens the workspace
    page.wait_for_selector("#editorViewTabs", state="visible")


def _wait_for_badge(page, path, color):
    """The badge follows the backend's completeness answer, a moment after the page loads or the field changes."""
    page.wait_for_function(
        "([path, color]) => document.querySelector(`[data-field-path='${path}'] > .studio-field-label > .badge`)"
        "?.classList.contains(color)",
        arg=[path, color],
    )


def test_a_filled_required_field_has_a_green_badge_and_an_empty_one_a_red_badge(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    _administration(page)
    _wait_for_badge(page, "Technical/Language", "bg-success")  # filled
    _wait_for_badge(page, "Technical/Respondent", "bg-danger")  # empty

    page.select_option("#field_Technical_Respondent", "self")
    _wait_for_badge(page, "Technical/Respondent", "bg-success")


def test_the_languages_badge_is_green_once_a_language_is_chosen(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    section = page.locator("details.te-subgroup", has=page.locator(".te-subgroup-title", has_text="Languages"))
    section.locator("summary").click()
    _wait_for_badge(page, "I18n/Languages", "bg-success")


def test_an_items_required_badge_is_green_while_filled_and_red_when_emptied(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    page.click("#tabItems")
    page.locator("#itemList .list-group-item").first.click()
    badge = "#itemForm [data-field-path='ITEM/Description'] > .studio-field-label > .badge"
    page.wait_for_function(f"document.querySelector(\"{badge}\")?.classList.contains('bg-success')")  # filled

    texts = page.locator("#field_ITEM_Description textarea, #field_ITEM_Description input")
    for i in range(texts.count()):
        texts.nth(i).fill("")
    page.wait_for_function(f"document.querySelector(\"{badge}\")?.classList.contains('bg-danger')")
    for i in range(texts.count()):
        texts.nth(i).fill("I drink coffee")
    page.wait_for_function(f"document.querySelector(\"{badge}\")?.classList.contains('bg-success')")


def test_the_prism_id_follows_the_task_name(page, project, studio_url):
    _open_incomplete_template(page, project, studio_url)
    page.evaluate("document.querySelectorAll('details.te-subgroup').forEach((d) => { d.open = true; })")
    slot = page.locator(".te-prism-id")
    task = page.locator("#field_Study_TaskName")

    page.wait_for_function("document.querySelector('.te-prism-id')?.textContent.includes('prism:')")
    assert slot.inner_text() == f"PRISM ID: prism:{task.input_value().lower().replace('_', '-')}"

    task.fill("demo")
    page.wait_for_function("document.querySelector('.te-prism-id').textContent.includes('prism:demo')")
    task.fill("")
    page.wait_for_function("document.querySelector('.te-prism-id').textContent.trim() === ''")
    task.fill("not valid!")
    page.wait_for_timeout(500)
    assert slot.inner_text().strip() == ""


def test_a_library_template_shows_its_project_fields_as_open_not_green_or_red(page, project, studio_url):
    page.goto(f"{studio_url}/template-editor", wait_until="networkidle")
    page.select_option("#globalTemplateSelect", "survey-demo.json")
    page.wait_for_selector("#completionPanel", state="visible")
    administration = _administration(page)

    _wait_for_badge(page, "Technical/Respondent", "badge-tier-project")
    badge = page.locator("[data-field-path='Technical/Respondent'] > .studio-field-label > .badge")
    assert badge.inner_text() == "PROJECT" and "bg-success" not in badge.get_attribute("class") and "bg-danger" not in badge.get_attribute("class")
    assert "is-invalid" not in administration.locator("#field_Technical_Respondent").get_attribute("class")
    project_badge = administration.locator(".te-subgroup-tally .badge", has_text="Project")
    assert project_badge.inner_text() == "Project 0/3" and "bg-success" not in project_badge.get_attribute("class")

    administration.locator("#field_Technical_Respondent").select_option("self")
    _wait_for_badge(page, "Technical/Respondent", "bg-success")



def _open_biometrics_template(page, project, studio_url):
    library = project / "code" / "library" / "biometrics"
    library.mkdir(parents=True)
    official = Path(__file__).resolve().parents[2] / "official" / "library" / "biometrics" / "biometrics-fitness.json"
    (library / "biometrics-fitness.json").write_text(official.read_text(encoding="utf-8"), encoding="utf-8")
    page.goto(f"{studio_url}/template-editor", wait_until="networkidle")
    page.select_option("#modality", "biometrics")
    page.select_option("#projectTemplateSelect", "biometrics-fitness.json")
    # the value, not the field: the blank form of the new modality has the field too and is replaced a moment later
    page.wait_for_function("document.querySelector('#field_Study_BiometricName')?.value")
    page.evaluate("document.querySelectorAll('details').forEach((d) => { d.open = true; })")


def test_biometrics_required_badges_follow_the_value_and_descriptive_fields_are_english_only(page, project, studio_url):
    _open_biometrics_template(page, project, studio_url)
    required = page.locator("div[data-field-path='Study/BiometricName'] > .studio-field-label > .badge")

    assert required.inner_text() == "REQUIRED" and "bg-success" in required.get_attribute("class")
    page.locator("#field_Study_BiometricName").fill("")
    assert "bg-danger" in required.get_attribute("class")
    page.locator("#field_Study_BiometricName").fill("fitness")
    assert "bg-success" in required.get_attribute("class")

    # no offer to add a language to a descriptive field; a free-text field (Instructions) keeps it
    description = page.locator("[data-field-path='Study/Description']").first
    instructions = page.locator("[data-field-path='Study/Instructions']").first
    assert description.get_by_text("Add language").count() == 0
    assert instructions.get_by_text("Add language").count() == 1
