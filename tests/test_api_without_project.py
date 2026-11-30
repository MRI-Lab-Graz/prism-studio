"""With no project open, a GET to an /api/ route gets a JSON error like every other method does, never the HTML
of the Projects page (the guard used to redirect every GET, so the page's response.json() threw on HTML)."""

import importlib.util
import sys
from pathlib import Path

import pytest

PRISM_STUDIO_FILE = Path(__file__).resolve().parents[1] / "app" / "prism-studio.py"


@pytest.fixture(scope="module")
def client():
    spec = importlib.util.spec_from_file_location("prism_studio_api_without_project", str(PRISM_STUDIO_FILE))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # Flask locates app/static via the registered module
    spec.loader.exec_module(module)
    return module.app.test_client()  # a fresh client has no session, so no project


def test_a_get_to_an_api_route_without_a_project_is_a_json_error_not_a_redirect(client):
    response = client.get("/api/participants-check")

    assert response.status_code == 400
    assert response.is_json
    assert response.get_json() == {"success": False, "error": "No current project selected"}


def test_a_post_to_an_api_route_without_a_project_gives_the_same_json_error(client):
    response = client.post("/api/participants-check")

    assert response.status_code == 400
    assert response.get_json() == {"success": False, "error": "No current project selected"}


def test_a_page_without_a_project_still_redirects_to_the_projects_page(client):
    response = client.get("/file-management")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/projects")


def test_the_validate_page_can_still_resolve_its_default_library_without_a_project(client):
    """The validate page works without a project (one-off validation) and asks for this on load."""
    response = client.get("/api/validation/default-library-path")

    assert response.status_code == 200
    assert response.get_json()["project_path"] == ""
