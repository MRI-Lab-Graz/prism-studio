"""Copy a survey template's reversed items (item flag ``Reversed``) into its recipe's ``Transforms.Invert``.

Reversal is a recipe fact. A reversal is never lost or guessed: an item without one clear scale range is
reported (``no_scale``, ``ambiguous_scale``), an existing Invert whose scale disagrees with the template is
reported (``scale_conflict``) and that recipe is left untouched. Existing Invert items are kept; running
twice changes nothing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from src.recipe_builder import (
    _task_from_template_filename,
    extract_item_ranges_from_template,
    extract_items_from_template,
    extract_template_reversed_items,
)
from src.recipe_validation import validate_recipe


def build_invert_transform(item_ids: list[str], get_range: Callable[[str], dict | None]) -> tuple[dict | None, list[str]]:
    """``Transforms.Invert`` for ``item_ids`` and the items without a range (Python twin of the Recipe Builder's
    ``buildInvertTransform`` in scale-fallback.js): the most common range is ``Scale``, differing ranges get
    ``ItemScales``, an item without a range is left out, never given a made-up scale."""
    scales = {i: {"min": r["min"], "max": r["max"]} for i in item_ids if (r := get_range(i))}
    missing = [i for i in item_ids if i not in scales]
    if not scales:
        return None, missing
    pairs = [(r["min"], r["max"]) for r in scales.values()]
    best = max(dict.fromkeys(pairs), key=pairs.count)  # first-seen wins a tie, like the JS stable sort
    invert = {"Scale": {"min": best[0], "max": best[1]}, "Items": [i for i in item_ids if i in scales]}
    if len(set(pairs)) > 1:
        invert["ItemScales"] = scales
    return invert, missing


def _read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))  # a broken file raises: never a silent "nothing reversed"


def _pair(scale) -> tuple | None:
    if isinstance(scale, dict) and scale.get("min") is not None and scale.get("max") is not None:
        return (scale["min"], scale["max"])
    return None


def migrate_reversed(template_path, recipe_path, *, dry_run: bool) -> dict:
    """Merge the template's Reversed items into the recipe's Transforms.Invert; write unless ``dry_run``."""
    template_path, recipe_path = Path(template_path), Path(recipe_path)
    _read_json(template_path)
    raw = recipe_path.read_text(encoding="utf-8")
    recipe = json.loads(raw)
    task = _task_from_template_filename(template_path.name, modality="survey") or recipe_path.stem.removeprefix("recipe-")
    result: dict = {"task": task, "added": [], "already": [], "no_scale": []}

    ranges = extract_item_ranges_from_template(str(template_path), modality="survey")
    transforms = recipe.get("Transforms") or {}
    invert = transforms.get("Invert") or {}
    existing = list(invert.get("Items") or [])
    item_scales = invert.get("ItemScales") or {}
    item_range: dict[str, dict] = {}
    for item in extract_template_reversed_items(str(template_path), modality="survey"):
        # The item's one range over its default and every variant; several (a Likert and a VAS variant) is none.
        distinct = {(r["min"], r["max"]) for r in (ranges.get(item) or {}).values()}
        rng = dict(zip(("min", "max"), next(iter(distinct)))) if len(distinct) == 1 else None
        if item in existing:
            result["already"].append(item)
            have = _pair(item_scales.get(item)) or _pair(invert.get("Scale"))
            if rng is not None and have != (rng["min"], rng["max"]):
                result.setdefault("scale_conflict", []).append(item)
        elif rng is not None:
            result["added"].append(item)
            item_range[item] = rng
        else:
            result["no_scale"].append(item)
            if len(distinct) > 1:
                result.setdefault("ambiguous_scale", []).append(item)

    if not result["added"]:
        return result
    if existing and _pair(invert.get("Scale")) is None:  # an Invert with items but no scale: needs the user
        result.setdefault("scale_conflict", []).extend(existing)
    if result.get("scale_conflict"):
        return result

    if existing:
        scale = _pair(invert["Scale"])
        invert["Items"] = existing + result["added"]
        for item in result["added"]:
            rng = item_range[item]
            if (rng["min"], rng["max"]) != scale:
                invert.setdefault("ItemScales", {})[item] = rng
    else:
        built, _ = build_invert_transform(result["added"], item_range.get)
        invert.update(built)
    transforms["Invert"] = invert
    recipe["Transforms"] = transforms

    errors = validate_recipe(
        recipe, recipe_id=recipe_path.stem,
        known_items=set(extract_items_from_template(str(template_path), modality="survey")) or None,
    )
    if errors:
        result["invalid"] = errors
        return result
    if not dry_run:
        text = json.dumps(recipe, indent=2, ensure_ascii=False) + ("\n" if raw.endswith("\n") else "")
        recipe_path.write_text(text, encoding="utf-8")
    return result


def migrate_library(templates_dir, recipes_dir, *, dry_run: bool) -> list[dict]:
    """``migrate_reversed`` for every template in ``templates_dir`` that has Reversed items; the recipe is
    ``recipes_dir/recipe-<task>.json``. A missing recipe is reported (``no_recipe``), never created."""
    results = []
    for template in sorted(Path(templates_dir).glob("*.json")):
        task = _task_from_template_filename(template.name, modality="survey")
        if not task:
            continue
        _read_json(template)
        reversed_items = extract_template_reversed_items(str(template), modality="survey")
        if not reversed_items:
            continue
        recipe = Path(recipes_dir) / f"recipe-{task}.json"
        if not recipe.is_file():
            results.append({"task": task, "no_recipe": reversed_items})
            continue
        results.append(migrate_reversed(template, recipe, dry_run=dry_run))
    return results
