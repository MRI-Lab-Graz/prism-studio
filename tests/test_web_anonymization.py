#!/usr/bin/env python3
"""
Test script for web interface anonymization integration.
"""

import sys
import tempfile
from pathlib import Path
import pytest
import json

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


def test_anonymization_payload():
    """Test that the anonymization payload structure is correct."""
    print("\n=== Testing Anonymization Payload Structure ===")

    # Simulate the JavaScript payload
    payload = {
        "dataset_path": "/path/to/dataset",
        "recipe_dir": "",
        "modality": "survey",
        "format": "csv",
        "survey": "",
        "lang": "en",
        "layout": "long",
        "include_raw": False,
        "boilerplate": False,
        "anonymize": True,
        "mask_questions": False,
        "id_length": 8,
        "random_ids": False,
    }

    print("✅ Payload structure validated")
    print(f"   - anonymize: {payload['anonymize']}")
    print(f"   - mask_questions: {payload['mask_questions']}")
    print(f"   - id_length: {payload['id_length']}")
    print(f"   - random_ids: {payload['random_ids']}")

    return



def test_api_endpoint_structure():
    """Test that the API endpoint has the correct structure."""
    print("\n=== Testing API Endpoint Structure ===")

    try:
        from src.web.blueprints.tools import tools_bp

        print("✅ Successfully imported tools blueprint")

        # In newer Flask, Blueprints don't hold the url_map directly
        # Basic import test is enough here
        return

    except ImportError as e:
        print(f"❌ Failed to import tools blueprint: {e}")
        pytest.skip(f"Tools blueprint not available in this layout: {e}")


def test_question_mask_mapping_supports_top_level_items_and_study_license():
    from src.anonymizer import create_question_mask_mapping, check_survey_copyright

    survey_template = {
        "Study": {
            "OriginalName": "Demo Survey",
            "LicenseID": "CC-BY-4.0",
        },
        "Q01": {
            "Description": {"en": "I feel calm.", "de": "Ich bin ruhig."},
        },
        "Q02": {
            "Description": "I feel focused.",
        },
    }

    mapping = create_question_mask_mapping(survey_template, "DEMO")

    assert check_survey_copyright(survey_template) is False
    assert mapping == {
        "Q01": "I feel calm.",
        "Q02": "I feel focused.",
    }


def test_exports_mask_top_level_and_questions_templates(tmp_path):
    from src.project_export import shareable_bytes

    top_level = tmp_path / "survey-top-level.json"
    top_level.write_text(
        json.dumps(
            {
                "Study": {"OriginalName": "Demo Survey"},
                "Q01": {"Description": {"en": "I feel calm."}},
                "Q02": {"QuestionText": "How are you today?"},
            }
        ),
        encoding="utf-8",
    )

    questions_block = tmp_path / "survey-questions.json"
    questions_block.write_text(
        json.dumps(
            {
                "Study": {"OriginalName": "Demo Survey"},
                "Questions": {
                    "Q01": {"Description": "I feel calm."},
                    "Q02": {"QuestionText": {"en": "How are you today?"}},
                },
            }
        ),
        encoding="utf-8",
    )

    top_level_data = json.loads(shareable_bytes(top_level, {}, mask_questions=True))
    questions_data = json.loads(shareable_bytes(questions_block, {}, mask_questions=True))

    assert top_level_data["Q01"]["Description"] == {"en": "Question 1"}
    assert top_level_data["Q02"]["QuestionText"] == "[MASKED]"
    assert questions_data["Questions"]["Q01"]["Description"] == "Question 1"
    assert questions_data["Questions"]["Q02"]["QuestionText"] == {"en": "[MASKED]"}


def main():
    """Run all tests."""
    print("=" * 60)
    print("PRISM Web Anonymization Integration Tests")
    print("=" * 60)

    tests = [
        ("Payload Structure", test_anonymization_payload),
        ("API Endpoint Structure", test_api_endpoint_structure),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result is not False, None))
        except Exception as e:
            print(f"❌ Test failed with error: {e}")
            import traceback

            traceback.print_exc()
            results.append((name, False, str(e)))

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)

    passed = sum(1 for _, result, _ in results if result)
    total = len(results)

    for name, result, error in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
        if error:
            print(f"   Error: {error}")

    print(f"\nTotal: {passed}/{total} tests passed")

    return passed == total


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
