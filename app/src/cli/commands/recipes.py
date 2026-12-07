"""Recipe-related prism_tools command handlers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from src.config import get_effective_library_paths
from src.recipe_validation import read_participant_variables, validate_recipe
from src.recipes_surveys import anonymize_recipe_output, compute_survey_recipes

_APP_ROOT = Path(__file__).resolve().parents[3]


def _resolve_default_repo_root() -> Path:
    return _APP_ROOT.parent if _APP_ROOT.name == "app" else _APP_ROOT


def global_survey_library_root() -> Path | None:
    """The global template library, resolved as in Studio (configured, else official)."""
    from src.library_roots import global_survey_library_root as _root

    return _root(_APP_ROOT)


def run_recipes_job(
    *,
    prism_root: Path,
    repo_root: Path,
    recipe_dir: str | None,
    recipe_filter: str | None,
    sessions_filter: str | None,
    out_format: str,
    modality: str,
    lang: str,
    layout: str,
    include_raw: bool = False,
    boilerplate: bool = False,
    merge_all: bool = False,
    include_recipe_prefix: bool = True,
    anonymized: bool = False,
    missing_policy: str = "system-missing",
    missing_numeric_value: float | None = None,
):
    """Run recipe computation using the same adapter path as prism_tools CLI."""
    return compute_survey_recipes(
        prism_root=prism_root,
        repo_root=repo_root,
        recipe_dir=recipe_dir,
        survey=recipe_filter,
        sessions=sessions_filter,
        out_format=out_format,
        modality=modality,
        lang=lang,
        layout=layout,
        include_raw=include_raw,
        boilerplate=boilerplate,
        merge_all=merge_all,
        include_recipe_prefix=include_recipe_prefix,
        anonymized=anonymized,
        missing_policy=missing_policy,
        missing_numeric_value=missing_numeric_value,
    )


def _run_anonymization_if_requested(args, *, prism_root: Path, result) -> None:
    """Anonymize recipe output when --anonymized was passed.

    Shared by cmd_recipes_surveys/cmd_recipes_biometrics so the CLI's
    --anonymized flag anonymizes participant IDs the same way the Studio
    GUI's Recipes page "Anonymize" option does, instead of only renaming
    the output folder (see docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md,
    P1-3).
    """
    if not bool(getattr(args, "anonymized", False)):
        return

    mask_questions = bool(getattr(args, "mask_questions", False))
    id_length = int(getattr(args, "id_length", 8) or 8)
    random_ids = bool(getattr(args, "random_ids", False))

    try:
        anonymized_count, mapping_file_path = anonymize_recipe_output(
            dataset_path=prism_root,
            out_root=result.out_root,
            out_format=result.out_format,
            id_length=id_length,
            random_ids=random_ids,
            mask_questions=mask_questions,
        )
    except Exception as e:
        print(f"❌ Anonymization failed: {e}")
        sys.exit(1)

    print(f"🔒 Anonymized {anonymized_count} file(s); mapping: {mapping_file_path}")
    if mask_questions:
        print("🔒 Masked question/item text columns")


def cmd_recipes_surveys(args):
    prism_root = Path(args.prism).resolve()
    if not prism_root.exists() or not prism_root.is_dir():
        print(f"Error: --prism is not a directory: {prism_root}")
        sys.exit(1)

    if hasattr(args, "repo") and args.repo:
        repo_root = Path(args.repo).resolve()
    else:
        lib_paths = get_effective_library_paths(app_root=str(_APP_ROOT))
        if lib_paths["global_library_root"]:
            repo_root = Path(lib_paths["global_library_root"]).resolve()
            print(f"ℹ️  Using global library: {repo_root}")
        else:
            repo_root = _resolve_default_repo_root().resolve()
            print(f"ℹ️  Using default repository root: {repo_root}")

    if not repo_root.exists() or not repo_root.is_dir():
        print(f"Error: --repo is not a directory: {repo_root}")
        sys.exit(1)

    out_format = str(getattr(args, "format", "flat") or "flat").strip().lower()
    recipe_dir = (
        str(args.recipes).strip() if getattr(args, "recipes", None) else ""
    ) or None
    survey_filter = (
        str(args.survey).strip() if getattr(args, "survey", None) else ""
    ) or None
    sessions_filter = (
        str(args.sessions).strip() if getattr(args, "sessions", None) else ""
    ) or None
    lang = str(getattr(args, "lang", "en") or "en").strip().lower()
    layout = str(getattr(args, "layout", "long") or "long").strip().lower()
    include_raw = bool(getattr(args, "include_raw", False))
    merge_all = bool(getattr(args, "merge_all", False))
    include_recipe_prefix = bool(getattr(args, "include_recipe_prefix", True))
    anonymized = bool(getattr(args, "anonymized", False))
    missing_policy = str(
        getattr(args, "missing_policy", "system-missing") or "system-missing"
    ).strip().lower()
    missing_numeric_value_raw = getattr(args, "missing_numeric_value", None)
    missing_numeric_value = (
        float(missing_numeric_value_raw)
        if missing_numeric_value_raw is not None
        else None
    )

    try:
        result = run_recipes_job(
            prism_root=prism_root,
            repo_root=repo_root,
            recipe_dir=recipe_dir,
            recipe_filter=survey_filter,
            sessions_filter=sessions_filter,
            out_format=out_format,
            modality="survey",
            lang=lang,
            layout=layout,
            include_raw=include_raw,
            merge_all=merge_all,
            include_recipe_prefix=include_recipe_prefix,
            anonymized=anonymized,
            missing_policy=missing_policy,
            missing_numeric_value=missing_numeric_value,
        )
        print(
            f"✅ Survey recipe scoring complete: {result.written_files} file(s) written"
        )
        _run_anonymization_if_requested(args, prism_root=prism_root, result=result)
        if result.flat_out_path:
            print(f"   Flat output: {result.flat_out_path}")
        if result.fallback_note:
            print(f"   Note: {result.fallback_note}")
        for warning in result.data_warnings:
            print(f"   Warning: {warning}")
        if result.nan_report:
            print("   Columns with all n/a:")
            for key, cols in result.nan_report.items():
                joined = ", ".join(sorted(cols))
                print(f"     - {key}: {joined}")

        if getattr(args, "boilerplate", False):
            try:
                from src.readme_generator import generate_methods_for_dataset

                text = generate_methods_for_dataset(
                    prism_root=prism_root,
                    repo_root=repo_root,
                    surveys=survey_filter,
                    sessions=sessions_filter,
                    modality="survey",
                    lang=lang,
                )
                out = result.out_root / "methods_survey.md"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(text, encoding="utf-8")
                print(f"📝 Methods boilerplate written: {out}")
            except Exception as e:
                print(f"⚠️  Could not generate methods boilerplate: {e}")
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


def cmd_recipes_biometrics(args):
    prism_root = Path(args.prism).resolve()
    if not prism_root.exists() or not prism_root.is_dir():
        print(f"Error: --prism is not a directory: {prism_root}")
        sys.exit(1)

    if hasattr(args, "repo") and args.repo:
        repo_root = Path(args.repo).resolve()
    else:
        lib_paths = get_effective_library_paths(app_root=str(_APP_ROOT))
        if lib_paths["global_library_root"]:
            repo_root = Path(lib_paths["global_library_root"]).resolve()
            print(f"ℹ️  Using global library: {repo_root}")
        else:
            repo_root = _resolve_default_repo_root().resolve()
            print(f"ℹ️  Using default repository root: {repo_root}")

    if not repo_root.exists() or not repo_root.is_dir():
        print(f"Error: --repo is not a directory: {repo_root}")
        sys.exit(1)

    out_format = str(getattr(args, "format", "flat") or "flat").strip().lower()
    recipe_dir = (
        str(args.recipes).strip() if getattr(args, "recipes", None) else ""
    ) or None
    biometric_filter = (
        str(args.biometric).strip() if getattr(args, "biometric", None) else ""
    ) or None
    sessions_filter = (
        str(args.sessions).strip() if getattr(args, "sessions", None) else ""
    ) or None
    lang = str(getattr(args, "lang", "en") or "en").strip().lower()
    layout = str(getattr(args, "layout", "long") or "long").strip().lower()
    merge_all = bool(getattr(args, "merge_all", False))
    include_recipe_prefix = bool(getattr(args, "include_recipe_prefix", True))
    anonymized = bool(getattr(args, "anonymized", False))
    missing_policy = str(
        getattr(args, "missing_policy", "system-missing") or "system-missing"
    ).strip().lower()
    missing_numeric_value_raw = getattr(args, "missing_numeric_value", None)
    missing_numeric_value = (
        float(missing_numeric_value_raw)
        if missing_numeric_value_raw is not None
        else None
    )

    try:
        result = run_recipes_job(
            prism_root=prism_root,
            repo_root=repo_root,
            recipe_dir=recipe_dir,
            recipe_filter=biometric_filter,
            sessions_filter=sessions_filter,
            out_format=out_format,
            modality="biometrics",
            lang=lang,
            layout=layout,
            merge_all=merge_all,
            include_recipe_prefix=include_recipe_prefix,
            anonymized=anonymized,
            missing_policy=missing_policy,
            missing_numeric_value=missing_numeric_value,
        )
        print(
            f"✅ Biometric recipe scoring complete: {result.written_files} file(s) written"
        )
        _run_anonymization_if_requested(args, prism_root=prism_root, result=result)
        if result.flat_out_path:
            print(f"   Flat output: {result.flat_out_path}")
        if result.fallback_note:
            print(f"   Note: {result.fallback_note}")
        for warning in result.data_warnings:
            print(f"   Warning: {warning}")
        if result.nan_report:
            print("   Columns with all n/a:")
            for key, cols in result.nan_report.items():
                joined = ", ".join(sorted(cols))
                print(f"     - {key}: {joined}")
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


def cmd_recipes_validate_file(args) -> None:
    """Validate a hand-authored (or Recipe Builder-exported) recipe JSON
    file without running a full scoring job — the same
    src.recipe_validation.validate_recipe check `recipes surveys`/
    `recipes biometrics` run internally, and the Studio GUI's Recipe
    Builder "Save" action already uses. See
    docs/_archive/GUI_BACKEND_AUDIT_2026-08-07.md, P2 (Recipe Builder):
    the interactive item-picking/reordering UI is client-side form state,
    not business logic, but there was no CLI way to pre-flight-check a
    recipe file's validity on its own."""
    recipe_path = Path(args.recipe).resolve()
    if not recipe_path.exists():
        print(f"Error: recipe file not found: {recipe_path}")
        sys.exit(1)

    try:
        recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"Error: {recipe_path} is not valid JSON: {exc}")
        sys.exit(1)

    known_items = None
    known_items_from = getattr(args, "known_items_from", None)
    if known_items_from:
        template_path = Path(known_items_from).resolve()
        if not template_path.exists():
            print(f"Error: --known-items-from not found: {template_path}")
            sys.exit(1)
        try:
            template = json.loads(template_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"Error: --known-items-from is not valid JSON: {exc}")
            sys.exit(1)

        from src.survey_scale_inference import get_survey_item_map

        known_items = set(get_survey_item_map(template).keys())

    recipe_id = getattr(args, "recipe_id", None) or recipe_path.stem

    project = getattr(args, "project", None)
    if project and not Path(project).is_dir():
        print(f"Error: --project not found: {project}")
        sys.exit(1)
    errors = validate_recipe(
        recipe,
        recipe_id=recipe_id,
        known_items=known_items,
        participant_variables=read_participant_variables(project) if project else None,
    )

    if getattr(args, "json", False):
        print(json.dumps({"success": not errors, "errors": errors}, indent=2))
        if errors:
            sys.exit(1)
        return

    if errors:
        print(f"❌ {len(errors)} validation error(s):")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)

    print(f"✅ {recipe_path} is a valid recipe.")


def cmd_recipes_save(args) -> None:
    """Validate a recipe against its template and save it into the project,
    matching the Studio GUI's Recipe Builder 'Save' action."""
    from src.recipe_builder import (
        RecipeSaveError,
        save_recipe_to_project,
    )

    as_json = bool(getattr(args, "json", False))
    try:
        recipe = json.loads(Path(args.recipe).read_text(encoding="utf-8"))
        result = save_recipe_to_project(
            str(Path(args.project).resolve()),
            recipe,
            modality=args.modality,
            global_root=global_survey_library_root(),
        )
    except RecipeSaveError as error:
        errors = error.validation_errors or []
        if as_json:
            print(json.dumps({"success": False, "error": str(error), "validation_errors": errors}, indent=2))
        else:
            print(f"❌ {error}")
            for item in errors:
                print(f"  - {item}")
        sys.exit(1)
    except (OSError, json.JSONDecodeError) as error:
        if as_json:
            print(json.dumps({"success": False, "error": str(error)}, indent=2))
        else:
            print(f"❌ {error}")
        sys.exit(1)

    if as_json:
        print(json.dumps({"success": True, **result}, indent=2))
        return
    print(f"✅ Saved {result['path']}")
    for warning in result.get("warnings") or []:
        print(f"  ⚠ {warning}")


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def cmd_recipes_templates(args) -> None:
    """The templates the Recipe Builder offers (JSON, as its survey list endpoint returns them)."""
    from src.recipe_builder import list_builder_templates

    include_global = bool(getattr(args, "include_global", False))
    _print_json({
        "surveys": list_builder_templates(
            Path(args.project).resolve(), modality=args.modality, include_global=include_global, global_root=global_survey_library_root()
        ),
        "include_global": include_global,
        "modality": args.modality,
    })


def cmd_recipes_modalities(args) -> None:
    """The modalities the Recipe Builder offers, or with --for-run the runnable ones (JSON)."""
    from src.library_roots import global_recipes_root
    from src.recipe_builder import list_builder_modalities, list_run_modalities

    if getattr(args, "for_run", False):
        _print_json(list_run_modalities(Path(args.project).resolve(), global_recipes_root(_APP_ROOT)))
        return
    _print_json({"modalities": list_builder_modalities(Path(args.project).resolve())})


def cmd_recipes_draft(args) -> None:
    """What a new recipe for a task starts from: items, descriptions, scale ranges, reversed items (JSON)."""
    from src.recipe_builder import draft_from_template

    _print_json(draft_from_template(
        Path(args.project).resolve(), args.task, modality=args.modality,
        include_global=bool(getattr(args, "include_global", False)), global_root=global_survey_library_root(),
    ))


def cmd_recipes_load(args) -> None:
    """The project's saved recipe for a task (JSON; ``{"recipe": null}`` when there is none)."""
    from src.recipe_builder import RecipeSaveError, load_recipe

    try:
        found = load_recipe(Path(args.project).resolve(), args.task, modality=args.modality)
    except RecipeSaveError as exc:
        print(f"❌ {exc}")
        sys.exit(1)
    _print_json({"recipe": found[0], "path": str(found[1])} if found else {"recipe": None})


_MIGRATE_REVERSED_LISTS = (
    "added", "already", "no_scale", "ambiguous_scale", "scale_conflict", "unexpected_flag_type", "no_recipe",
    "invalid", "unreadable",
)
# What needs the user (ambiguous_scale is a subset of no_scale).
_MIGRATE_REVERSED_ATTENTION = ("no_scale", "scale_conflict", "unexpected_flag_type", "no_recipe", "invalid", "unreadable")


def cmd_recipes_migrate_reversed(args) -> None:
    """Copy each template's Reversed items into its recipe's Transforms.Invert (dry run unless --apply).
    Exits 1 when anything needs the user."""
    from src.reversed_migration import migrate_library

    apply = bool(getattr(args, "apply", False))
    try:
        results = migrate_library(Path(args.templates), Path(args.recipes), dry_run=not apply)
    except ValueError as exc:
        print(f"❌ {exc}")
        sys.exit(1)
    totals = dict.fromkeys(_MIGRATE_REVERSED_LISTS, 0)
    changed = reformatted = 0
    for result in results:
        lines = [f"  {key}: {', '.join(result[key])}" for key in _MIGRATE_REVERSED_LISTS if result.get(key)]
        if result.get("added") and not result.get("scale_conflict") and not result.get("invalid"):
            changed += 1
            if result.get("reformatted"):
                reformatted += 1
                lines.append("  reformatted: the file was not indent-2 JSON, its layout changes too")
        for key in _MIGRATE_REVERSED_LISTS:
            totals[key] += len(result.get(key) or [])
        if lines:
            print(result["task"])
            print("\n".join(lines))
    labels = {"invalid": "validation errors", "unreadable": "unreadable files"}
    print(("Applied" if apply else "Dry run (nothing written, use --apply)") + ":")
    print(f"  templates with Reversed items: {len(results)}")
    print(f"  recipes {'changed' if apply else 'that would change'}: {changed} ({reformatted} reformatted)")
    print(f"  tasks without a recipe: {sum(1 for r in results if 'no_recipe' in r)}")
    for key in _MIGRATE_REVERSED_LISTS:
        print(f"  {labels.get(key, key + ' items')}: {totals[key]}")
    attention = sum(totals[key] for key in _MIGRATE_REVERSED_ATTENTION)
    if attention:
        print(f"{attention} item(s) need attention")
        sys.exit(1)


def cmd_recipes_formula_check(args) -> None:
    """Evaluate a score formula on sample values (JSON: ok, result, message)."""
    from src.recipes_formula_tools import check_formula, validate_formula_args

    try:
        values = json.loads(args.values or "{}")
    except ValueError:
        values = args.values  # a string: reported below with the shared sentence
    items = [i.strip() for i in (args.items or "").split(",") if i.strip()]
    error = validate_formula_args(args.formula, items, values)
    if error:
        print(f"❌ {error}")
        sys.exit(1)
    _print_json(check_formula(args.formula, items, values))


def cmd_recipes_formula_latex(args) -> None:
    """A score formula as LaTeX (JSON, as the Studio formula helper shows it)."""
    from src.recipes_formula_tools import formula_to_latex, validate_formula_args

    error = validate_formula_args(args.formula)
    if error:
        print(f"❌ {error}")
        sys.exit(1)
    _print_json(formula_to_latex(args.formula))
