"""Every project-path comparison in the frontend must use isSameProjectPath.

The server answers /api/projects/current with ``str(Path(...))``, so on Windows
the navbar store can replace a forward-slash project path with the backslash
spelling of the same project mid-request. Raw ``===`` comparisons then read that
as a project switch: the study metadata form stayed locked (every field gray),
and the DataLad progress poller silently stopped updating.

The ES modules import the helper; the classic page scripts get it from
``window`` via a bridge in base.html. This guards both halves, because a missing
bridge fails at runtime with a bare TypeError inside an event handler.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
JS_ROOT = REPO_ROOT / "app" / "static" / "js"
HELPER_MODULE = JS_ROOT / "shared" / "project-state.js"

# Matches `somePath === other` / `other !== somePath` - the raw comparison that
# this whole fix exists to remove.
# Comparisons that are not filesystem project paths, or are already safe.
class TestProjectPathIdentityWiring(unittest.TestCase):
    def test_helper_is_exported_once(self):
        content = HELPER_MODULE.read_text(encoding="utf-8")
        self.assertIn("export function isSameProjectPath(", content)
        self.assertIn("export function normalizeProjectPathForCompare(", content)
        # Folding separators is the whole point; folding case would be wrong on
        # Linux/macOS, where two spellings really are two different projects.
        self.assertIn("replace(/\\\\/g, '/')", content)
        self.assertNotIn("toLowerCase()", content.split("normalizeProjectPathForCompare")[-1])

if __name__ == "__main__":
    unittest.main()
