"""Tests that the CLI's `recipes surveys/biometrics --anonymized` flag
exist and default off. That they anonymize is tested end to end in
tests/test_recipes_anonymize_every_output.py and test_cli_studio_parity.py.

See docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md (P1-3).
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

class TestParserExposesAnonymizationFlags:
    def test_surveys_and_biometrics_share_the_same_anonymization_flags(self):
        from src.cli.parser import build_prism_tools_parsers

        parser, _ = build_prism_tools_parsers(APP_ROOT.resolve())

        for kind in ("surveys", "biometrics"):
            args = parser.parse_args(
                [
                    "recipes",
                    kind,
                    "--prism",
                    "/tmp/does-not-need-to-exist",
                    "--anonymized",
                    "--mask-questions",
                    "--id-length",
                    "10",
                    "--random-ids",
                ]
            )
            assert args.anonymized is True
            assert args.mask_questions is True
            assert args.id_length == 10
            assert args.random_ids is True

    def test_anonymization_flags_default_off(self):
        from src.cli.parser import build_prism_tools_parsers

        parser, _ = build_prism_tools_parsers(APP_ROOT.resolve())
        args = parser.parse_args(
            ["recipes", "surveys", "--prism", "/tmp/does-not-need-to-exist"]
        )
        assert args.anonymized is False
        assert args.mask_questions is False
        assert args.id_length == 8
        assert args.random_ids is False
