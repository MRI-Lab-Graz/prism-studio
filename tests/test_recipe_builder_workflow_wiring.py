import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RECIPE_BUILDER_TEMPLATE = REPO_ROOT / "app" / "templates" / "recipe_builder.html"
RECIPE_BUILDER_SCRIPT = REPO_ROOT / "app" / "static" / "js" / "recipe_builder.js"


class TestRecipeBuilderWorkflowWiring(unittest.TestCase):
    def test_recipe_builder_template_has_modality_picker_filled_from_the_project(self):
        content = RECIPE_BUILDER_TEMPLATE.read_text(encoding="utf-8")

        self.assertIn('id="rbModalityPicker"', content)
        self.assertNotIn('<option value="survey" selected>', content)
        self.assertNotIn('<option value="biometrics">', content)

    def test_recipe_builder_script_shows_modality_load_failure_via_modality_state(self):
        content = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("modules/recipe-builder/modality-state.js", content)
        self.assertIn("modalityListState(", content)

    def test_selected_modality_never_falls_back_to_survey(self):
        content = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertNotIn("=== 'biometrics' ? 'biometrics' : 'survey'", content)
        self.assertIn("modalityOptions(", content)

    def test_run_summary_box_explains_what_happens_when_the_recipe_runs(self):
        template = RECIPE_BUILDER_TEMPLATE.read_text(encoding="utf-8")
        script = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertIn('id="rbRunSummary"', template)
        self.assertIn("What happens when this recipe runs", template)

        self.assertIn("./modules/recipe-builder/missing-data.js", script)
        # The box is redrawn whenever scales or inversion change.
        for renderer in ("function renderScaleCanvas()", "function renderInversionBox()"):
            body = script[script.index(renderer) :]
            body = body[: body.index("\n    }\n")]
            self.assertIn("renderRunSummary()", body, renderer)

    def test_missing_answers_are_one_plain_choice_per_scale(self):
        script = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        # The choice is read from and written back to the recipe fields ...
        self.assertIn("policyFromScore(rawScore)", script)
        self.assertIn("applyPolicyToScore(score,", script)
        # ... and offered in plain words.
        for label in ("Use the answered items", "Require at least", "Require all items"):
            self.assertIn(label, script)

    def test_save_message_says_what_was_saved_and_what_to_do_next(self):
        script = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("Recipe saved", script)
        self.assertIn("Analysis Outputs", script)
        # The technical path stays available, but as a detail.
        self.assertIn("_escHtml(data.path", script)


    def test_new_recipes_are_prefilled_from_the_template_but_saved_ones_are_not(self):
        template = RECIPE_BUILDER_TEMPLATE.read_text(encoding="utf-8")
        script = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertIn('id="rbMetaFromTemplate"', template)
        self.assertIn("Pre-filled from the template", template)

        load = script[script.index("async function loadItemsAndRecipe") :]
        load = load[: load.index("configureItemInfoLanguageSelector(")]
        # An existing recipe keeps its own values; only a new one is pre-filled.
        existing, _, fresh = load.partition("if (recipeData.recipe) {")
        branch_existing, _, branch_new = fresh.partition("} else {")
        self.assertIn("importRecipe(recipeData.recipe)", branch_existing)
        self.assertNotIn("prefillMetadataFromTemplate(", branch_existing)
        self.assertIn("prefillMetadataFromTemplate(itemsData.template_metadata)", branch_new)


    def test_recipes_have_no_doi_field(self):
        """A recipe's DOI was never read by any output, so the builder does not offer it."""
        template = RECIPE_BUILDER_TEMPLATE.read_text(encoding="utf-8")
        script = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertNotIn("rbMetaDoi", template)
        self.assertNotIn("rbMetaDoi", script)
        self.assertNotIn("DOI", script)


    def test_saving_keeps_everything_the_builder_does_not_edit(self):
        """buildRecipeJSON used to build a fresh recipe, dropping Psychometrics, Usage,
        References, Transforms.Derived and any other loaded content on save."""
        script = RECIPE_BUILDER_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("./modules/recipe-builder/recipe-merge.js", script)
        self.assertIn("state.loadedRecipe = recipeData.recipe || null", script)

        build = script[script.index("function buildRecipeJSON()") :]
        build = build[: build.index("// ── Preview")]
        self.assertIn("buildRecipe({", build)
        self.assertIn("loaded: state.loadedRecipe", build)
        # The old from-scratch construction is gone.
        self.assertNotIn("RecipeVersion: '1.0'", build)

        # A localized Name/Description is shown as text, not "[object Object]".
        importer = script[script.index("function importRecipe(") :]
        importer = importer[: importer.index("function scoreToScale")]
        self.assertIn("metadataFieldText(s.Name)", importer)

if __name__ == "__main__":
    unittest.main()
