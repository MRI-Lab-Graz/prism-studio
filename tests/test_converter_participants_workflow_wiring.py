import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PARTICIPANTS_TEMPLATE = REPO_ROOT / "app" / "templates" / "converter_participants.html"
PARTICIPANTS_MODULE = (
    REPO_ROOT / "app" / "static" / "js" / "modules" / "converter" / "participants.js"
)
class TestConverterParticipantsWorkflowWiring(unittest.TestCase):
    def test_result_messages_sit_below_the_create_button(self):
        template = PARTICIPANTS_TEMPLATE.read_text(encoding="utf-8")
        convert = template.index('id="participantsConvertBtn"')
        for message in ("participantsError", "participantsInfo", "participantsSuccess"):
            self.assertGreater(template.index(f'id="{message}"'), convert, message)

    def test_annotation_is_a_required_stage_before_create_replace(self):
        template = PARTICIPANTS_TEMPLATE.read_text(encoding="utf-8")
        module = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        self.assertIn('id="participantsAnnotationConfirmBtn"', template)
        self.assertNotIn("Participant Metadata (Optional)", template)
        self.assertNotIn(">Optional</span>", template)
        # The Create/Replace button lives below the annotation stage, not in the top row.
        self.assertGreater(
            template.index('id="participantsConvertBtn"'),
            template.index('id="participantsAnnotationConfirmBtn"'),
        )
        self.assertIn("createAnnotationGate", module)
        self.assertIn("participantsAnnotationGate.isConfirmed()", module)

    def test_longitudinal_session_choice_is_wired_into_the_page(self):
        template = PARTICIPANTS_TEMPLATE.read_text(encoding="utf-8")
        module = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        for element_id in (
            "participantsSessionChoiceCard",
            "participantsSessionModeOne",
            "participantsSessionModeSplit",
            "participantsSessionByDateBtn",
            "participantsSessionColumn",
            "participantsSessionValue",
        ):
            self.assertIn(f'id="{element_id}"', template)

        # The always-visible checkbox is gone: numbering by date is offered inside the card.
        self.assertNotIn('id="participantsSessionsFromDate"', template)
        self.assertIn("./participants-session-choice.js", module)
        # The chosen session travels with every file request ...
        self.assertIn("sessionChoiceFormFields(participantsSessionChoice)", module)
        # ... the card is fed by the preview response ...
        self.assertIn("data.session_candidates", module)
        self.assertIn("data.repeat_conflicts", module)
        # ... and Convert is disabled (and refused on click) while the question is unanswered.
        self.assertIn("sessionChoiceBlockReasonForRoute(", module)
        can_apply = module[module.index("function canApplyParticipantsConversion") :]
        self.assertIn("participantsSessionBlockReason()", can_apply[:400])
        self.assertIn("const sessionBlockReason = participantsSessionBlockReason();", module)

    def test_replace_ignores_the_old_participants_json_and_asks_first(self):
        module = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        self.assertIn("./participants-replace-policy.js", module)

        # Site 1: the preview must not merge the saved participants.json over it.
        preview_schema = module[
            module.index("async function buildEffectivePreviewSchema") :
            module.index("// Preview button handler")
        ]
        self.assertIn("currentReplaceDiscardsSchema()", preview_schema)

        # Site 2: the annotation panel must not load the saved participants.json.
        loader = module[
            module.index("// Prefer currently saved project participants.json") :
            module.index("// Only fetch project participants.tsv columns")
        ]
        self.assertIn("currentReplaceDiscardsSchema()", loader)

        # The shared helper is built on the tested policy.
        helper = module[
            module.index("function currentReplaceDiscardsSchema") :
            module.index("function getParticipantsFileAction")
        ]
        self.assertIn("discardsExistingSchema({", helper)

        # Choosing Replace over existing files asks before discarding them.
        card_click = module[
            module.index("participantsCaseGuideCards.addEventListener('click'") :
            module.index("// Run immediately")
        ]
        self.assertIn("REPLACE_CONFIRMATION_MESSAGE", card_click)
        self.assertIn("window.confirm(", card_click)

    def test_an_unchosen_default_workflow_does_not_count_as_selected(self):
        """The built-in default case must not look "already selected" for a project
        with existing files, or clicking Replace never shows the confirmation."""
        module = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        sync = module[
            module.index("function syncParticipantsWorkflowSelection") :
            module.index("function getExistingParticipantFileNames")
        ]
        self.assertIn("effectiveSelectedCase(", sync)

        card_click = module[
            module.index("participantsCaseGuideCards.addEventListener('click'") :
            module.index("// Run immediately")
        ]
        self.assertIn("participantsExplicitCase = {", card_click)

    def test_session_mode_buttons_look_unanswered_until_one_is_clicked(self):
        """Both modes must be styled identically before a choice: one outlined in
        primary next to a grey one reads as "preselected"."""
        template = PARTICIPANTS_TEMPLATE.read_text(encoding="utf-8")
        module = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        def button_tag(element_id):
            start = template.index(f'id="{element_id}"')
            return template[template.rindex("<button", 0, start) : template.index(">", start)]

        yes = button_tag("participantsSessionModeOne")
        no = button_tag("participantsSessionModeSplit")
        self.assertIn("btn-outline-secondary", yes)
        self.assertIn("btn-outline-secondary", no)
        self.assertNotIn("btn-outline-primary", yes)

        # Only the clicked answer is filled.
        self.assertIn("toggle('btn-primary'", module)

    def test_warnings_in_the_info_box_use_the_warning_style(self):
        """A warning must not sit in the green info box (the theme's alert-info is
        green, so an identical-rows warning read as good news)."""
        module = PARTICIPANTS_MODULE.read_text(encoding="utf-8")

        block = module[
            module.index("const dataWarnings = Array.isArray(data.data_warnings)") :
            module.index("previewStage = 'rendering preview table'")
        ]
        self.assertIn("classList.toggle('alert-warning', hasWarnings && dataErrors.length === 0)", block)
        self.assertIn("classList.toggle('alert-info', !hasWarnings && dataErrors.length === 0)", block)
        self.assertIn("classList.toggle('alert-danger', dataErrors.length > 0)", block)

    def test_participants_file_input_has_no_accept_filter(self):
        """Safari/macOS greys out every file on first open when accept= lists
        extensions macOS does not know (.rdata, .lsa, ...). The type is
        validated after selection (JS hint + server check) instead."""
        template = PARTICIPANTS_TEMPLATE.read_text(encoding="utf-8")
        start = template.index('id="participantsDataFile"')
        tag = template[template.rindex("<input", 0, start) : template.index(">", start)]

        self.assertNotIn("accept=", tag)


if __name__ == "__main__":
    unittest.main()
