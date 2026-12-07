"""Browser (Playwright) harness: the real Studio app in-process, one throwaway project.

Skips itself when playwright or its Chromium is not installed:
    pip install playwright && playwright install chromium
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import threading
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect, sync_playwright  # noqa: E402
from tests.template_fixtures import completed_official_library  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

PRISM_STUDIO_FILE = Path(__file__).resolve().parents[2] / "app" / "prism-studio.py"


@pytest.fixture(scope="session")
def studio_url(tmp_path_factory):
    settings_dir = tmp_path_factory.mktemp("app-settings")
    spec = importlib.util.spec_from_file_location("prism_studio_e2e", PRISM_STUDIO_FILE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # Flask locates app/static via the registered module
    spec.loader.exec_module(module)

    # Setting a project also saves "last project" to the user's real app settings.
    config = sys.modules["src.config"]
    original = config._get_user_app_settings_dir
    config._get_user_app_settings_dir = lambda: settings_dir

    server = make_server("127.0.0.1", 0, module.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    config._get_user_app_settings_dir = original


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # browser binary not installed
            pytest.skip(f"Chromium not available: {exc}")
        yield b
        b.close()


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "study"
    (root / "code" / "library" / "survey").mkdir(parents=True)
    # A real PRISM project always has these; the pages request them on load. The tools are
    # blocked (409) until Name, Authors, Keywords and Timepoints are set, so a project the
    # tool pages can work with has all four.
    (root / "project.json").write_text(
        json.dumps({
            "Basics": {"Name": "e2e", "Authors": ["Lovelace, Ada"], "Keywords": ["psychology", "experiment", "PRISM"]},
            "StudyDesign": {"Timepoints": "single"},
            "governance": {"contacts": [{"name": "Lovelace, Ada", "email": "ada@example.org", "corresponding": True}]},
        })
    )
    (root / "dataset_description.json").write_text(
        json.dumps({"Name": "e2e", "BIDSVersion": "1.10.0"})
    )
    return root


@pytest.fixture
def project_with_demo(project):
    """The project holds a completed copy of the DEMO template, as after the "complete your template" step:
    converting data needs a project template that says who answered and how it was administered."""
    shutil.copy(completed_official_library() / "survey-demo.json", project / "code" / "library" / "survey" / "survey-demo.json")


def _new_page(browser, studio_url, project_path=None):
    """Yield-able (context, page, problems); fails-on-error is asserted by the caller."""
    context = browser.new_context(viewport={"width": 1600, "height": 1000})  # navbar collapses below ~1300
    if project_path is not None:
        resp = context.request.post(
            f"{studio_url}/api/projects/current",
            data={"path": str(project_path), "name": "e2e"},
        )
        assert resp.ok, resp.text()
    page = context.new_page()
    problems: list[str] = []
    # A test that expects a failing response says so: page.allowed_http[409] = "/api/some-endpoint"
    page.allowed_http = {}

    def note_console(msg):
        if msg.type != "error":
            return
        if any(f"status of {status}" in msg.text for status in page.allowed_http):
            # Browsers log a failed response without its URL, so this filter is URL-blind
            # on purpose; the response listener below (status AND URL) is the real guard.
            return
        problems.append(f"console: {msg.text}")

    page.on("pageerror", lambda err: problems.append(f"JS error: {err}"))
    page.on("console", note_console)

    def note_failed_response(r):
        if r.status >= 400:
            allowed_url = page.allowed_http.get(r.status)
            if allowed_url and allowed_url in r.url:
                return
            try:
                body = r.text()[:200]
            except Exception:
                body = "<no body>"
            problems.append(f"HTTP {r.status}: {r.url} -> {body}")

    page.on("response", note_failed_response)
    return context, page, problems


@pytest.fixture
def app_page(browser, studio_url, project):
    """A page with the throwaway project open; fails the test on any browser-side error."""
    context, page, problems = _new_page(browser, studio_url, project)
    yield page
    context.close()
    assert not problems, "\n".join(problems)


@pytest.fixture
def bare_page(browser, studio_url):
    """A page with no project open (fresh install); fails the test on any browser-side error."""
    context, page, problems = _new_page(browser, studio_url)
    yield page
    context.close()
    assert not problems, "\n".join(problems)


@pytest.fixture
def page(app_page, studio_url):
    app_page.goto(f"{studio_url}/template-editor")
    return app_page


def open_metadata_sections(page, *targets):
    """Unfold study-metadata sections of the loaded project on /projects.

    The page opens the card and its three groups itself once the project has loaded. Wait for that,
    never click them: a click that lands after the page's own opening closes the section again.
    """
    for body in ("studyMetadataSection", "smCoreSetupGroupBody",
                 "smRecruitmentExecutionGroupBody", "smReportingFollowupGroupBody"):
        expect(page.locator(f"#{body}.collapse.show")).to_be_visible()
    for target in targets:
        if not page.locator(target).is_visible():
            page.locator(f'[data-bs-target="{target}"]').click()
            expect(page.locator(target)).to_be_visible()


@pytest.fixture
def fill_required_metadata():
    """Fill what the create form needs before Create Project turns green."""

    def fill(page, timepoints="single"):
        if not page.locator("#smBasics").is_visible():  # sections start folded
            page.locator('[data-bs-target="#smBasics"]').click()
        page.fill("#metadataName", "Sleep and memory")
        page.fill("#metadataKeywords", "sleep, memory, learning")
        row = page.locator("#metadataAuthorsList .author-row").first
        row.locator(".author-first").fill("Ada")
        row.locator(".author-last").fill("Lovelace")
        row.locator(".author-corresponding").check()
        row.locator(".author-email").fill("ada@example.org")
        row.locator('[data-f="accept"]').click()
        page.locator('[data-bs-target="#smStudyDesign"]').click()
        page.select_option("#smSDTimepoints", timepoints)

    return fill
