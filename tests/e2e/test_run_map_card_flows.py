"""The Run mapping card on the Projects page: add and remove a mapping, and move old mapping files."""

import json

from playwright.sync_api import expect


def open_card(page, studio_url):
    page.goto(f"{studio_url}/projects")
    expect(page.locator("#runMapCard")).to_be_visible(timeout=30000)
    page.locator('[data-bs-target="#runMapBody"]').click()
    expect(page.locator("#runMapBody.collapse.show")).to_be_visible()


def test_a_mapping_is_added_and_removed(app_page, studio_url, project):
    runs = project / "code" / "mapping" / "runs.json"
    open_card(app_page, studio_url)
    app_page.fill("#runMapLabel", "vorher")
    app_page.fill("#runMapTarget", "pre")
    app_page.click("#runMapAdd")
    expect(app_page.locator("#runMapRows")).to_contain_text("vorher → run-pre")
    assert json.loads(runs.read_text(encoding="utf-8")) == {"*": {"vorher": "pre"}}

    app_page.get_by_role("button", name="Remove vorher").click()
    expect(app_page.locator("#runMapRows")).not_to_contain_text("vorher")
    assert json.loads(runs.read_text(encoding="utf-8")) == {}


def test_old_mapping_files_are_moved_from_the_notice(app_page, studio_url, project):
    app_page.allowed_http[400] = "-map?project_path"  # both maps refuse to read until the files are moved
    (project / "code" / "session_map.json").write_text('{"eins": "1"}', encoding="utf-8")
    app_page.goto(f"{studio_url}/projects")
    expect(app_page.locator("#mappingLegacyNotice")).to_be_visible(timeout=30000)  # without opening the card

    app_page.click("#mappingMigrate")

    expect(app_page.locator("#mappingLegacyNotice")).to_be_hidden()
    expect(app_page.locator("#sessionMapRows")).to_contain_text("eins")  # the session card comes back by itself
    assert (project / "code" / "mapping" / "sessions.json").is_file()
