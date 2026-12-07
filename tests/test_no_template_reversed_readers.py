"""Reversal is a recipe fact (Transforms.Invert); nothing reads or writes the template item flag any more."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {"template_validator.py", "reversed_migration.py", "recipes.py", "parser.py", "validation_matrix.py"}


def test_only_validator_and_migration_mention_the_flag():
    hits = []
    for base in ("src", "app/src", "app/static/js"):
        for f in (ROOT / base).rglob("*"):
            if f.suffix not in (".py", ".js") or f.name.endswith(".test.js") or f.name in ALLOWED:
                continue
            text = f.read_text(encoding="utf-8", errors="ignore")
            if "Reversed" in text or "template_reversed_items" in text:
                hits.append(str(f.relative_to(ROOT)))
    assert hits == []


def test_no_official_template_item_is_reversed():
    bad = []
    for f in (ROOT / "official/library/survey").glob("*.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        bad += [f"{f.name}:{k}" for k, v in data.items() if isinstance(v, dict) and v.get("Reversed") is True]
    assert bad == []


def test_generated_templates_carry_no_reversed_key():
    from app.src.hostile_demo_generator import build_random_survey_template
    from src.converters.phenotype_import import _build_minimal_sidecar

    _, template, codes = build_random_survey_template(seed=1)
    assert all("Reversed" not in template[c] for c in codes)
    assert "Reversed" not in _build_minimal_sidecar("t", ["A"], {})["A"]
