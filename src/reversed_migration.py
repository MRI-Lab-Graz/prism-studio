"""Copy a survey template's reversed items (item flag ``Reversed``) into its recipe's ``Transforms.Invert``.

Reversal is a recipe fact. A reversal is never lost or guessed: an item without one clear scale range is
reported (``no_scale``, ``ambiguous_scale``), an existing Invert whose scale disagrees with the template is
reported (``scale_conflict``) and that recipe is left untouched. Existing Invert items are kept; running
twice changes nothing.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Callable

from src.recipe_builder import (
    _task_from_template_filename,
    _template_item_map,
    extract_item_ranges_from_template,
    extract_items_from_template,
    recipe_file_names,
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


def _read_json(path: Path) -> dict:
    """The file's JSON object. A broken or non-object file raises (ValueError): never a silent "nothing reversed"."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{Path(path).name}: not a JSON object")
    return data


def _reversed_items(template_path: Path) -> tuple[list[str], list[str]]:
    """``(reversed, unexpected)``: items whose ``Reversed`` is JSON ``true``, and items whose ``Reversed`` is not a
    boolean (``"false"``, ``1``): those are reported, never read as a reversal either way."""
    items = _template_item_map(_read_json(template_path), modality="survey")
    reversed_, unexpected = [], []
    for item_id, item in items.items():
        if item.get("_exclude", False) or "Reversed" not in item:
            continue
        flag = item["Reversed"]
        if not isinstance(flag, bool):
            unexpected.append(item_id)
        elif flag:
            reversed_.append(item_id)
    return reversed_, unexpected


def _pair(scale) -> tuple | None:
    if isinstance(scale, dict) and scale.get("min") is not None and scale.get("max") is not None:
        return (scale["min"], scale["max"])
    return None


def _write_atomic(path: Path, text: str) -> None:
    """Write ``text`` to a temp file next to ``path`` and move it over ``path``: a failure leaves the old file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))  # mkstemp makes 0600; keep the recipe's own mode
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def migrate_reversed(template_path, recipe_path, *, dry_run: bool) -> dict:
    """Merge the template's Reversed items into the recipe's Transforms.Invert; write unless ``dry_run``."""
    template_path, recipe_path = Path(template_path), Path(recipe_path)
    reversed_items, unexpected = _reversed_items(template_path)
    raw = recipe_path.read_text(encoding="utf-8")
    recipe = json.loads(raw)
    transforms = recipe.get("Transforms", {}) if isinstance(recipe, dict) else None
    invert = transforms.get("Invert", {}) if isinstance(transforms, dict) else None
    if not isinstance(invert, dict):
        raise ValueError(f"{recipe_path.name}: the recipe, its Transforms and Transforms.Invert must be JSON objects")
    task = _task_from_template_filename(template_path.name, modality="survey") or recipe_path.stem.removeprefix("recipe-")
    result: dict = {"task": task, "added": [], "already": [], "no_scale": []}
    if unexpected:
        result["unexpected_flag_type"] = unexpected

    ranges = extract_item_ranges_from_template(str(template_path), modality="survey")
    existing = list(invert.get("Items") or [])
    existing_by_lower = {str(i).lower(): i for i in existing}  # "a02" in the recipe is the template's A02
    item_scales = invert.get("ItemScales") or {}
    item_range: dict[str, dict] = {}
    for item in reversed_items:
        # The item's one range over its default and every variant; several (a Likert and a VAS variant) is none.
        distinct = {(r["min"], r["max"]) for r in (ranges.get(item) or {}).values()}
        rng = dict(zip(("min", "max"), next(iter(distinct)))) if len(distinct) == 1 else None
        if item.lower() in existing_by_lower:
            result["already"].append(item)
            have = _pair(item_scales.get(existing_by_lower[item.lower()])) or _pair(invert.get("Scale"))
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

    newline = "\n" if raw.endswith("\n") else ""
    if raw != json.dumps(recipe, indent=2, ensure_ascii=False) + newline:
        result["reformatted"] = True  # the file was not in the indent-2 form: the write changes its layout too
    if existing:
        scale = _pair(invert["Scale"])
        invert["Items"] = existing + result["added"]
        for item in result["added"]:
            rng = item_range[item]
            if (rng["min"], rng["max"]) != scale:
                invert.setdefault("ItemScales", {})[item] = rng
    else:
        built, _ = build_invert_transform(result["added"], item_range.get)
        invert.pop("ItemScales", None)  # stale per-item scales of an empty Invert
        invert.update(built)
    transforms["Invert"] = invert
    recipe["Transforms"] = transforms

    known = set(extract_items_from_template(str(template_path), modality="survey")) or None

    def check(candidate):
        return validate_recipe(candidate, recipe_id=recipe_path.stem, known_items=known)

    # only what the new Invert breaks: a recipe may use things this command cannot know (participants.tsv columns)
    before = set(check(json.loads(raw)))
    errors = [error for error in check(recipe) if error not in before]
    if errors:
        result["invalid"] = errors
        return result
    if not dry_run:
        _write_atomic(recipe_path, json.dumps(recipe, indent=2, ensure_ascii=False) + newline)
    return result


def legacy_reversal_warnings(template_path) -> list[str]:
    """A template that still flags items as reversed: nothing reads the flag, so a new recipe must say it."""
    items, _ = _reversed_items(Path(template_path))
    if not items:
        return []
    return [
        f"This template marks {len(items)} item(s) as reversed ({', '.join(items)}). The mark is no longer used: "
        "mark these items as reversed in the recipe."
    ]


def migrate_library(templates_dir, recipes_dir, *, dry_run: bool) -> list[dict]:
    """``migrate_reversed`` for every template in ``templates_dir`` with Reversed items (or a non-boolean flag); the
    recipe is found by ``recipe_file_names``. A missing recipe is reported (``no_recipe``), never created; an
    unreadable file is reported (``unreadable``) and the other tasks still run."""
    for folder in (templates_dir, recipes_dir):
        if not Path(folder).is_dir():
            raise ValueError(f"Folder not found: {folder}")
    results = []
    for template in sorted(Path(templates_dir).glob("*.json")):
        task = _task_from_template_filename(template.name, modality="survey")
        if not task:
            continue
        try:
            reversed_items, unexpected = _reversed_items(template)
            if not reversed_items and not unexpected:
                continue
            recipe = next(
                (p for name in recipe_file_names(task, modality="survey") if (p := Path(recipes_dir) / name).is_file()),
                None,
            )
            if recipe is None:
                result = {"task": task}
                if reversed_items:
                    result["no_recipe"] = reversed_items
                if unexpected:
                    result["unexpected_flag_type"] = unexpected
                results.append(result)
                continue
            results.append(migrate_reversed(template, recipe, dry_run=dry_run))
        except (OSError, ValueError) as exc:
            results.append({"task": task, "unreadable": [str(exc)]})
    return results
