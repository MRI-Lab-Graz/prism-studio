"""Tests for questionnaire_renderer module (Word export)."""

import io
import json
import pytest

pytest.importorskip("docx")

# Ensure app/ is importable
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from tests.template_fixtures import complete  # noqa: E402


def _likert_template():
    return {
        "Study": {
            "OriginalName": {"en": "Test Questionnaire", "de": "Test-Fragebogen"},
            "ShortName": "TQ",
            "Authors": ["Test Author"],
            "Year": 2026,
            "Instructions": {
                "en": "Please answer all questions.",
                "de": "Bitte beantworten Sie alle Fragen.",
            },
        },
        "Technical": {"StimulusType": "Questionnaire", "Language": ""},
        "TQ01": {
            "Description": {"en": "I feel happy", "de": "Ich bin gluecklich"},
            "Levels": {
                "0": {"en": "Never"},
                "1": {"en": "Sometimes"},
                "2": {"en": "Always"},
            },
            "DataType": "integer",
        },
        "TQ02": {
            "Description": {"en": "I feel calm", "de": "Ich bin ruhig"},
            "Levels": {
                "0": {"en": "Never"},
                "1": {"en": "Sometimes"},
                "2": {"en": "Always"},
            },
            "DataType": "integer",
            "Reversed": True,
        },
        "TQ03": {
            "Description": {"en": "I feel strong", "de": "Ich bin stark"},
            "Levels": {
                "0": {"en": "Never"},
                "1": {"en": "Sometimes"},
                "2": {"en": "Always"},
            },
            "DataType": "integer",
        },
    }


def _mixed_template():
    return {
        "Study": {
            "OriginalName": "Mixed Types",
            "ShortName": "MIX",
        },
        "Technical": {"StimulusType": "Questionnaire"},
        "M01": {
            "Description": "How old are you?",
            "InputType": "numerical",
            "MinValue": 18,
            "MaxValue": 99,
        },
        "M02": {
            "Description": "Describe your feelings",
            "InputType": "text",
            "TextConfig": {"multiline": True, "rows": 3},
        },
        "M03": {
            "Description": "Rate your pain",
            "InputType": "slider",
            "SliderConfig": {"min": 0, "max": 100},
        },
        "M04": {
            "Description": "Select your country",
            "InputType": "dropdown",
            "Levels": {str(i): f"Country {i}" for i in range(15)},
        },
    }


@pytest.fixture
def likert_template():
    return complete(_likert_template(), "tq")  # an export needs a complete template


@pytest.fixture
def mixed_template():
    return complete(_mixed_template(), "mix")


def test_render_likert_produces_valid_docx(likert_template):
    from src.questionnaire_renderer import render_questionnaire_docx

    buf = render_questionnaire_docx(likert_template, language="en")
    assert isinstance(buf, io.BytesIO)
    assert buf.getvalue()[:4] == b"PK\x03\x04"  # ZIP magic (docx is a ZIP)

    from docx import Document

    doc = Document(buf)
    # Should have tables: PID/Date, Instructions, Matrix
    assert len(doc.tables) >= 2
    # Matrix table should have header + 3 items
    matrix = [t for t in doc.tables if len(t.columns) > 2]
    assert len(matrix) == 1
    assert len(matrix[0].rows) == 4  # 1 header + 3 items


def test_render_likert_german(likert_template):
    from src.questionnaire_renderer import render_questionnaire_docx
    from docx import Document

    buf = render_questionnaire_docx(likert_template, language="de")
    doc = Document(buf)
    # Title should be German
    title_text = doc.paragraphs[0].text
    assert "Test-Fragebogen" in title_text


def test_render_with_options(likert_template):
    from src.questionnaire_renderer import render_questionnaire_docx
    from docx import Document

    buf = render_questionnaire_docx(
        likert_template,
        language="en",
        options={
            "show_participant_id": False,
            "show_date_field": False,
            "show_study_info": False,
            "show_item_codes": True,
            "font_size": 12,
            "item_column_pct": 60,
        },
    )
    doc = Document(buf)
    # No PID/Date table (2 cols), only instructions + matrix
    pid_tables = [t for t in doc.tables if len(t.columns) == 2]
    assert len(pid_tables) == 0


def test_render_mixed_types(mixed_template):
    from src.questionnaire_renderer import render_questionnaire_docx
    from docx import Document

    buf = render_questionnaire_docx(mixed_template, language="en")
    doc = Document(buf)
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "How old are you?" in full_text
    assert "Min: 18" in full_text
    assert "Describe your feelings" in full_text
    assert "Rate your pain" in full_text


def _docx_parts(buf):
    """Content of every part of a .docx (zip entry timestamps are not content)."""
    import zipfile

    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_render_randomized(likert_template):
    from src.questionnaire_renderer import render_questionnaire_docx
    from docx import Document

    buf1 = render_questionnaire_docx(
        likert_template,
        language="en",
        options={"randomize_items": True, "random_seed": 42},
    )
    buf2 = render_questionnaire_docx(
        likert_template,
        language="en",
        options={"randomize_items": True, "random_seed": 42},
    )
    # Same seed = same output (compare content: raw zip bytes carry render-time
    # stamps, which made this test fail whenever the renders straddled a tick)
    assert _docx_parts(buf1) == _docx_parts(buf2)

    buf3 = render_questionnaire_docx(
        likert_template,
        language="en",
        options={"randomize_items": True, "random_seed": 99},
    )
    # Different seed = different output (items reordered)
    # Note: with only 3 items there's a chance of same order, but very unlikely
    doc1 = Document(io.BytesIO(buf1.getvalue()))
    doc3 = Document(io.BytesIO(buf3.getvalue()))
    # At least verify both produce valid docs
    assert len(doc1.tables) > 0
    assert len(doc3.tables) > 0


def test_same_seed_renders_the_same_content_even_when_the_clock_moves(
    likert_template, monkeypatch
):
    """A .docx is a zip whose entries carry the render time (2 s resolution), so
    raw bytes differ whenever two renders straddle a tick. What must be equal for
    the same seed is the content of the document parts."""
    import time

    from src.questionnaire_renderer import render_questionnaire_docx

    real_time = time.time
    ticks = iter(range(0, 10_000, 10))
    monkeypatch.setattr(time, "time", lambda: real_time() + next(ticks))

    options = {"randomize_items": True, "random_seed": 42}
    buf1 = render_questionnaire_docx(likert_template, language="en", options=options)
    buf2 = render_questionnaire_docx(likert_template, language="en", options=options)

    assert buf1.getvalue() != buf2.getvalue()  # the zip timestamps moved
    assert _docx_parts(buf1) == _docx_parts(buf2)  # the content did not


def test_hidden_items_excluded(likert_template):
    from src.questionnaire_renderer import render_questionnaire_docx
    from docx import Document

    likert_template["HIDDEN01"] = {
        "Description": "Should not appear",
        "InputType": "calculated",
        "Calculation": {"formula": "TQ01 + TQ02"},
    }
    buf = render_questionnaire_docx(likert_template, language="en")
    doc = Document(buf)
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Should not appear" not in full_text


@pytest.mark.parametrize(
    "item, kind",
    [
        ({"Description": "Weight", "DataType": "integer"}, "numerical"),  # what a LimeSurvey import writes
        ({"Description": "Story", "DataType": "string"}, "long-text"),
        ({"Description": "Q", "Levels": {"1": "a", "2": "b"}, "LimeSurvey": {"questionType": "N"}}, "radio"),
        ({"Description": "Q", "Levels": {str(i): str(i) for i in range(12)}}, "dropdown"),
        ({"Description": "Q", "InputType": "text"}, "short-text"),
        ({"Description": "Q", "Calculation": {"formula": "a + b"}}, "hidden"),
    ],
)
def test_word_export_uses_the_limesurvey_exports_derivation(item, kind):
    """One derivation of the question type (limesurvey_exporter.ls_question_type), from the generic
    fields only; a template's LimeSurvey.questionType is an old export setting and is ignored."""
    from src.questionnaire_renderer import _detect_question_type

    assert _detect_question_type(item) == kind


# ── the on-screen preview is drawn from the same blocks as the Word file ──

def _answers_template():
    levels = {"1": {"en": "Female"}, "2": {"en": "Male"}, "3": {"en": "Other"}}
    many = {str(i): {"en": f"Language {i}"} for i in range(1, 22)}
    return {
        "Study": {"OriginalName": {"en": "Mixed"}},
        "Technical": {"StimulusType": "Questionnaire", "Language": ""},
        "sex": {"Description": {"en": "Sex at birth"}, "Levels": levels},
        "lang": {"Description": {"en": "Native language"}, "Levels": many},
        "age": {"Description": {"en": "Age in years"}, "Unit": "years", "MinValue": 18, "MaxValue": 100, "DataType": "integer"},
        "name": {"Description": {"en": "Your <b>name</b>"}},
    }


def test_preview_html_shows_the_answers_of_single_items():
    from src.questionnaire_renderer import render_questionnaire_html

    html = render_questionnaire_html(_answers_template(), "en")

    for label in ("Female", "Male", "Other", "Language 1", "Language 21"):
        assert label in html
    assert "Min: 18" in html and "Max: 100" in html


def test_preview_html_draws_a_matrix_for_items_sharing_a_scale():
    from src.questionnaire_renderer import render_questionnaire_html

    html = render_questionnaire_html(_likert_template(), "en")

    assert "<table" in html and "never" in html.lower()


def test_preview_html_escapes_the_template_text():
    from src.questionnaire_renderer import render_questionnaire_html

    html = render_questionnaire_html(_answers_template(), "en")

    assert "&lt;b&gt;name&lt;/b&gt;" in html and "<b>name</b>" not in html


def test_every_answer_in_the_word_file_is_in_the_preview():
    from docx import Document
    from src.questionnaire_renderer import render_questionnaire_docx, render_questionnaire_html

    template = _answers_template()
    html = render_questionnaire_html(template, "en")
    doc = Document(render_questionnaire_docx(template, "en"))
    words = [p.text for p in doc.paragraphs]

    for text in words:
        for label in ("Female", "Male", "Other", "Language 7"):
            if label in text:
                assert label in html


def test_reversed_item_flag_is_not_marked_in_print(likert_template):
    """Reversal is a recipe fact; a questionnaire for participants never marks it."""
    import io
    from docx import Document
    from src.questionnaire_renderer import render_questionnaire_docx, render_questionnaire_html

    docx_text = "\n".join(p.text for p in Document(io.BytesIO(render_questionnaire_docx(likert_template, language="en").getvalue())).paragraphs)
    assert "(R)" not in docx_text
    assert "(R)" not in render_questionnaire_html(likert_template, language="en")
