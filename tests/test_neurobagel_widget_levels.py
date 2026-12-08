"""The "NeuroBagel Harmonize To" pull-down lists one entry per level, so a concept must not list the same label twice
(other spellings of a level are `aliases`, which still match dataset codes)."""
import re
from pathlib import Path

WIDGET = Path(__file__).resolve().parents[1] / "app" / "static" / "neurobagel_widget.html"


def test_no_concept_offers_the_same_label_twice():
    html = WIDGET.read_text(encoding="utf-8")
    block = html.split("window.neurobagelCommonMappings = {", 1)[1].split("\n};", 1)[0]
    for concept, levels in re.findall(r'\n  "(\w+)": \{.*?"levels": \{(.*?)\n    \}', block, re.S):
        labels = re.findall(r'"label": "([^"]+)"', levels)
        assert len(labels) == len(set(labels)), f"{concept} repeats a label: {labels}"
