import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CREATE_FORM_TEMPLATE = (
    REPO_ROOT / "app" / "templates" / "includes" / "projects" / "create_form.html"
)
INIT_BIDS_TEMPLATE = (
    REPO_ROOT / "app" / "templates" / "includes" / "projects" / "init_bids_form.html"
)
class TestProjectsCompactViewWiring(unittest.TestCase):
    def test_project_setup_forms_include_datalad_toggle(self):
        create_content = CREATE_FORM_TEMPLATE.read_text(encoding="utf-8")
        init_content = INIT_BIDS_TEMPLATE.read_text(encoding="utf-8")

        self.assertIn('id="projectUseDatalad"', create_content)
        self.assertIn("Use DataLad version control for this new project", create_content)
        self.assertIn('id="createDataladAvailability"', create_content)
        self.assertIn("Checking whether DataLad and git-annex are available on this machine", create_content)
        self.assertIn('id="initBidsUseDatalad"', init_content)
        self.assertIn('id="initBidsRemoteStatus"', init_content)
        # Local vs remote is an either/or choice, not two side-by-side field sets.
        self.assertIn('id="initBidsSourceLocal"', init_content)
        self.assertIn('id="initBidsSourceRemote"', init_content)
        self.assertIn('id="initBidsRemoteGroup" class="d-none"', init_content)
        self.assertIn("Use DataLad version control for this dataset", init_content)

if __name__ == "__main__":
    unittest.main()
