import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WIDGET_FILE = REPO_ROOT / "app" / "static" / "neurobagel_widget.html"
PARTICIPANTS_MODULE = (
    REPO_ROOT / "app" / "static" / "js" / "modules" / "converter" / "participants.js"
)


class TestParticipantsNeurobagelWidgetWiring(unittest.TestCase):
    def test_remove_from_output_keeps_scroll_and_is_red(self):
        widget_content = WIDGET_FILE.read_text(encoding="utf-8")

        self.assertIn("nb-btn-danger", widget_content)
        self.assertIn("const scrollY = window.scrollY;", widget_content)
        self.assertIn("window.scrollTo(0, scrollY);", widget_content)

    def test_variable_change_preview_rerun_restores_scroll(self):
        participants_content = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        self.assertIn("keepScrollY", participants_content)
        self.assertIn("window.scrollTo(0, keepScrollY)", participants_content)

    def test_widget_limits_categorical_rows_to_observed_dataset_codes(self):
        widget_content = WIDGET_FILE.read_text(encoding="utf-8")

        self.assertIn(
            "Dataset codes define the editable rows.",
            widget_content,
        )
        self.assertIn(
            "const knownLevels = colData.levels && typeof colData.levels === 'object'",
            widget_content,
        )
        self.assertIn("const sourceKey = String(value ?? '').trim();", widget_content)
        self.assertIn("const knownLevel = knownLevels[sourceKey];", widget_content)
        # Vocabulary labels/URIs are never applied to observed codes on load;
        # the user approves each level explicitly.
        self.assertIn("label: sourceKey,", widget_content)
        self.assertNotIn("label: knownLevel?.label", widget_content)

if __name__ == "__main__":
    unittest.main()
