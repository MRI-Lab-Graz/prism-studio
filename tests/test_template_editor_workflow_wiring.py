import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_EDITOR_TEMPLATE = REPO_ROOT / "app" / "templates" / "template_editor.html"
TEMPLATE_EDITOR_SCRIPT = REPO_ROOT / "app" / "static" / "js" / "template-editor.js"
TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT = (
    REPO_ROOT / "app" / "static" / "js" / "template-editor" / "source-workflow.js"
)
TEMPLATE_EDITOR_BLUEPRINT = (
    REPO_ROOT
    / "app"
    / "src"
    / "web"
    / "blueprints"
    / "tools_template_editor_blueprint.py"
)


class TestTemplateEditorWorkflowWiring(unittest.TestCase):
    def test_general_info_is_questionnaire_info_and_item_work_lives_in_items(self):
        page = TEMPLATE_EDITOR_TEMPLATE.read_text(encoding="utf-8")
        script = TEMPLATE_EDITOR_SCRIPT.read_text(encoding="utf-8")

        self.assertNotIn("toolPropertiesSection", page)
        self.assertNotIn("Top-level", page)
        self.assertIn("Questionnaire info", page)
        self.assertNotIn("renderToolProperties", script)
        self.assertNotIn("toolPropertiesForm", script)
        # Selected item and Bulk edit are shown with the Items tab only
        self.assertIn('id="bulkEditPanel"', page)
        visibility = script[script.index("function setItemsPanelVisible") :][:1200]
        self.assertIn("selectedItemPanelEl.classList.toggle('d-none', !itemsPanelVisible)", visibility)
        self.assertIn("bulkEditPanelEl.classList.toggle('d-none', !itemsPanelVisible)", visibility)

    def test_the_alert_area_is_visible_before_a_template_is_loaded(self):
        # A failed first import used to show its error inside the hidden workspace.
        page = TEMPLATE_EDITOR_TEMPLATE.read_text(encoding="utf-8")

        self.assertLess(page.index('id="alertArea"'), page.index('id="templateWorkspace"'))

    def test_the_excel_group_picker_stays_after_loading_one_group(self):
        script = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")
        body = script[script.index("async function loadExcelGroup") :]
        body = body[: body.index("\n}\n")]

        self.assertNotIn("hideExcelGroupPicker", body)

    def test_questionnaire_info_is_the_only_layout_of_study_and_technical(self):
        # A translation edit used to re-render a section with the old Technical sub-groups
        # inside a Questionnaire info section, duplicating its fields.
        script = TEMPLATE_EDITOR_SCRIPT.read_text(encoding="utf-8")

        self.assertNotIn("TECHNICAL_GROUPS", script)
        self.assertNotIn("renderSectionGroup", script)
        self.assertNotIn("technical-groups", script)
        self.assertNotIn("renderSection(sectionKey, currentTemplate[sectionKey]", script)
        self.assertFalse((TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.parent / "technical-groups.js").exists())

    def test_the_bars_show_what_the_backend_counts_and_empty_required_fields_turn_red_live(self):
        page = TEMPLATE_EDITOR_TEMPLATE.read_text(encoding="utf-8")
        script = TEMPLATE_EDITOR_SCRIPT.read_text(encoding="utf-8")

        # two readiness rows (required, FAIR) as on the project page; the numbers come from the completeness route
        self.assertIn("readiness_row('teRequired'", page)
        self.assertIn("readiness_row('teFair'", page)
        self.assertNotIn("completionBarFill", page + script)
        self.assertNotIn("calculateCompletion", script)
        self.assertIn("/api/template-editor/completeness", script)
        # an empty required field is marked by its red border, not by an extra line
        self.assertNotIn("te-required-hint", script)
        self.assertIn("function paintCompleteness", script)
        self.assertIn("countMissing", script)
        self.assertIn("is-invalid", script[script.index("function paintCompleteness") :][:2500])

    def test_template_editor_save_api_rejects_unconfirmed_conflicts(self):
        content = TEMPLATE_EDITOR_BLUEPRINT.read_text(encoding="utf-8")
        backend = (TEMPLATE_EDITOR_BLUEPRINT.parents[4] / "src" / "template_save.py").read_text(encoding="utf-8")

        # the route only passes the flag on and shows the conflict; the shared function decides
        self.assertIn('allow_overwrite=bool(payload.get("allow_overwrite", False))', content)
        self.assertIn("except TemplateExists as exc:", content)
        self.assertIn('"code": "file_exists"', content)
        self.assertIn("if path.exists() and not allow_overwrite:", backend)

    def test_import_accepts_a_prism_template_json(self):
        template = TEMPLATE_EDITOR_TEMPLATE.read_text(encoding="utf-8")
        source = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")
        picker = source[source.index("async function pickTemplateSource") : source.index("export async function importTemplateSource")]

        self.assertIn(".json", picker)
        # The "?" tooltip lists it too.
        self.assertIn("PRISM template</strong>: .json", template)

    def test_json_import_is_read_in_the_browser_not_sent_to_a_converter(self):
        source = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("./json-import.js", source)
        importer = source[source.index("export async function importTemplateSource") :]
        importer = importer[: importer.index("export async function deleteCurrentTemplate")]

        json_branch = importer.index("parsePrismTemplateJson(text,")
        # The .json branch comes before the codebook and generator paths ...
        self.assertLess(json_branch, importer.index("isExcelCodebook)"))
        self.assertLess(json_branch, importer.rindex("importLimeSurvey("))  # the .lss/.lsa call
        # ... and reuses the normal import finish (validation) so Save works as usual.
        self.assertIn("applyImportedTemplate(", importer[json_branch:])

    def test_a_template_without_a_language_asks_for_it_in_the_language_bar(self):
        """A Pavlovia file has no language: the import row has no language field; the language bar asks."""
        source = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")
        html = (REPO_ROOT / "app" / "templates" / "template_editor.html").read_text(encoding="utf-8")
        editor = (REPO_ROOT / "app" / "static" / "js" / "template-editor.js").read_text(encoding="utf-8")

        self.assertNotIn("sourceLanguageInput", html + editor + source)
        self.assertNotIn("language: context", source)
        self.assertIn('id="primaryLanguageForm"', html)
        self.assertIn('id="primaryLanguageInput"', html)
        self.assertIn("applyPrimaryLanguage(", editor)
        self.assertIn("needsPrimaryLanguage(", editor)
        self.assertIn("needsPrimaryLanguage(", source)  # Validate refuses without a language
        # only for a template imported with no language known, never for a loaded library template
        self.assertIn("languageRequiredFor", source)
        self.assertIn("languageRequiredFor", editor)
        self.assertIn("data.languages.length === 0", source)

    def test_both_translation_widgets_offer_the_languages_the_schema_requires(self):
        """Description uses one widget, License and RecallPeriod the other: both need the English row."""
        editor = (REPO_ROOT / "app" / "static" / "js" / "template-editor.js").read_text(encoding="utf-8")
        self.assertEqual(editor.count("StudioTheme.translationKeys(fieldSchema, "), 2)

    def test_changing_the_limesurvey_split_never_loads_a_template_unasked(self):
        source = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")
        importer = source[source.index("async function importLimeSurvey") :]
        importer = importer[: importer.index("export async function importTemplateSource")]
        onchange = importer[importer.index("sourceSplitSelectEl.onchange") :]
        onchange = onchange[: onchange.index("};")]

        self.assertIn("importLimeSurvey(context, file, null, true)", onchange)
        self.assertNotIn("captureEditorState", onchange)
        # A split change never auto-loads the single entry it may list.
        self.assertIn("questionnaires.length === 1 && !fromSplitChange", importer)

    def test_an_imported_template_still_asks_before_overwriting_a_project_template(self):
        """getSaveDecision confirms an overwrite unless the template was loaded from the
        project library; an import must never count as loaded from it."""
        source = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")
        applied = source[source.index("function applyImportedTemplate") :]
        applied = applied[: applied.index("async function finishImport")]

        self.assertIn("context.loadedFromProjectLibrary = false", applied)
        editor = TEMPLATE_EDITOR_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("Overwrite it?", editor)

    def test_delete_does_not_null_the_template_before_rendering(self):
        """renderAll() dereferences currentTemplate; nulling it made the render throw
        and skipped the template-list refresh, so a deleted file stayed in the dropdown."""
        source = TEMPLATE_EDITOR_SOURCE_WORKFLOW_SCRIPT.read_text(encoding="utf-8")
        deleted = source[source.index("export async function deleteCurrentTemplate") :]
        deleted = deleted[: deleted.index("export function bindTemplateEditorSourceWorkflowEvents")]

        self.assertNotIn("context.currentTemplate = null", deleted)
        self.assertIn("context.currentTemplate = {}", deleted)


if __name__ == "__main__":
    unittest.main()
