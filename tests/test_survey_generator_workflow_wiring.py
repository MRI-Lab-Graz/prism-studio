import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if __name__ == "__main__":
    unittest.main()


class TestExportLanguagesLiveInTheCustomizer(unittest.TestCase):
    """The generator picks a Base Language only; export languages are chosen in Customize & Export."""

    def test_customizer_export_languages_are_a_dropdown_of_whatever_the_templates_offer(self):
        html = (REPO_ROOT / "app" / "templates" / "survey_customizer.html").read_text(encoding="utf-8")
        script = (REPO_ROOT / "app" / "static" / "js" / "survey-customizer.js").read_text(encoding="utf-8")

        self.assertIn('id="exportLanguageButton"', html)
        self.assertIn('data-bs-toggle="dropdown"', html)
        self.assertIn("resolveLanguages(", script)
        self.assertIn("languageLabel(", script)
        # no hardcoded language list
        self.assertNotIn('<option value="de">', html)
