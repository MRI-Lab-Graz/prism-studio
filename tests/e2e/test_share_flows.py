"""Share & Archive page: export a project the way a user does."""

import zipfile


from playwright.sync_api import expect


def start_standard_export(page, studio_url, out, validation_mode):
    page.goto(f"{studio_url}/projects/share")
    expect(page.locator("#exportProjectCard")).to_be_visible()
    if not page.locator("#exportOutputFolder").is_visible():
        page.locator('[data-bs-target="#exportSection"]').click()
    page.fill("#exportOutputFolder", str(out))
    page.select_option("#exportValidationMode", validation_mode)
    page.get_by_role("button", name="Standard Export & Save").click()
    page.wait_for_function(
        "() => document.getElementById('exportProgress').style.display === 'none'", timeout=30000
    )


def test_standard_export_is_blocked_while_validation_finds_errors(app_page, studio_url, tmp_path):
    out = tmp_path / "exports"
    out.mkdir()

    start_standard_export(app_page, studio_url, out, "both")

    expect(app_page.locator("#exportProjectCard")).to_contain_text("Export blocked: validation found")
    assert list(out.glob("*.zip")) == []


def test_standard_export_without_validation_writes_a_zip_with_the_project_files(app_page, studio_url, tmp_path):
    out = tmp_path / "exports"
    out.mkdir()

    start_standard_export(app_page, studio_url, out, "ignore")

    zips = list(out.glob("*.zip"))
    assert len(zips) == 1, app_page.inner_text("#exportProjectCard")[-400:]
    with zipfile.ZipFile(zips[0]) as z:
        assert "dataset_description.json" in " ".join(z.namelist())


def test_preferences_that_arrive_late_keep_the_typed_output_folder(app_page, studio_url, tmp_path):
    """They used to blank it, and the export then landed next to the project."""
    held = []
    app_page.route("**/api/projects/preferences/export?*", lambda route: held.append(route))
    app_page.goto(f"{studio_url}/projects/share")
    expect(app_page.locator("#exportProjectCard")).to_be_visible()
    if not app_page.locator("#exportOutputFolder").is_visible():
        app_page.locator('[data-bs-target="#exportSection"]').click()
    app_page.fill("#exportOutputFolder", str(tmp_path))
    app_page.wait_for_timeout(500)
    assert held, "the page asked for its saved preferences"

    for route in held:
        route.continue_()

    app_page.wait_for_timeout(1000)
    expect(app_page.locator("#exportOutputFolder")).to_have_value(str(tmp_path))


def test_preferences_that_arrive_late_keep_the_choices_already_made(app_page, studio_url, project):
    """They used to reset "Ignore validation", and the export was then blocked."""
    data = project / "sub-01" / "ses-1" / "survey"
    data.mkdir(parents=True)
    (data / "sub-01_ses-1_task-demo_survey.tsv").write_text("a\n1\n")
    held = []
    # read the saved preferences now, deliver them after the user has chosen
    app_page.route(
        "**/api/projects/preferences/export?*",
        lambda route: held.append((route, route.fetch())),
    )
    app_page.goto(f"{studio_url}/projects/share")
    expect(app_page.locator("#exportProjectCard")).to_be_visible()
    if not app_page.locator("#exportOutputFolder").is_visible():
        app_page.locator('[data-bs-target="#exportSection"]').click()
    app_page.select_option("#exportValidationMode", "ignore")
    app_page.select_option("#exportRepositoryMode", "datalad_preserving")
    subject = app_page.locator(".export-subject-filter").first
    # the box sits in a collapsed filter list: untick it the way a click would
    subject.evaluate("box => box.click()")
    app_page.wait_for_timeout(500)
    assert held, "the page asked for its saved preferences"

    for route, saved_before in held:
        route.fulfill(response=saved_before)

    app_page.wait_for_timeout(1000)
    expect(app_page.locator("#exportValidationMode")).to_have_value("ignore")
    expect(app_page.locator("#exportRepositoryMode")).to_have_value("datalad_preserving")
    expect(subject).not_to_be_checked()


def test_the_anc_button_validates_first_and_writes_an_anonymized_folder_next_to_the_project(app_page, studio_url, project):
    (project / "sub-001").mkdir()
    (project / "sub-001" / "sub-001_task-x_survey.tsv").write_text("v\n1\n", encoding="utf-8")
    (project / "participants.tsv").write_text("participant_id\tage\nsub-001\t30\n", encoding="utf-8")
    (project / "sourcedata").mkdir()
    app_page.goto(f"{studio_url}/projects/share")
    expect(app_page.locator("#exportProjectCard")).to_be_visible()
    if not app_page.locator("#exportOutputFolder").is_visible():
        app_page.locator('[data-bs-target="#exportSection"]').click()
    app_page.locator('[data-bs-target="#ancExportCollapse"]').click()
    app_page.get_by_label("Convert to Git LFS").check()
    held = []
    app_page.route("**/api/projects/anc-export", lambda route: held.append(route))
    app_page.get_by_role("button", name="Export for ANC").click()
    expect(app_page.locator("#exportStatusText")).to_be_visible()
    expect(app_page.locator("#exportCancelBtn")).to_be_hidden()  # this export cannot be cancelled
    held[0].continue_()
    app_page.unroute("**/api/projects/anc-export")
    expect(app_page.locator("#exportResult")).to_contain_text("Export blocked: validation found", timeout=30000)
    assert not (project.parent / "study_anc_export").exists()

    app_page.select_option("#exportValidationMode", "ignore")
    app_page.get_by_role("button", name="Export for ANC").click()
    expect(app_page.locator("#exportResult")).to_contain_text("ANC Export Successful", timeout=30000)
    expect(app_page.locator("#exportResult")).to_contain_text("sourcedata/ was left out")
    out = project.parent / "study_anc_export"
    assert (out / "GIT_LFS_SETUP.md").is_file()
    assert "sub-001" not in (out / "participants.tsv").read_text(encoding="utf-8")
    assert not (out / "sub-001").exists()
