"""Library-related prism_tools command handlers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from src.prism_template_validation import (
    relax_schema_for_library_template,
    strip_template_editor_internal_keys,
    validate_template_against_schema,
)
from src.methods_boilerplate import write_methods_boilerplate
from src.survey_template_normalization import normalize_survey_template_for_validation
from src.utils.io import dump_json_text


def cmd_library_generate_methods_text(args) -> None:
    libs = []
    if args.survey_lib:
        libs.append(args.survey_lib)
    if args.biometrics_lib:
        libs.append(args.biometrics_lib)

    write_methods_boilerplate(libs, args.output, lang=args.lang)


def cmd_library_sync(args) -> None:
    """Synchronize keys across library files using a template."""
    from src.maintenance.sync_survey_keys import sync_survey_keys
    from src.maintenance.sync_biometrics_keys import sync_biometrics_keys

    if args.modality == "survey":
        sync_survey_keys(args.path)
    elif args.modality == "biometrics":
        sync_biometrics_keys(args.path)
    else:
        print(f"Error: Unsupported modality for sync: {args.modality}")


def cmd_library_catalog(args) -> None:
    """Generate a CSV catalog of the survey library."""
    from src.maintenance.catalog_survey_library import generate_index

    generate_index(args.input, args.output)


def cmd_library_fill(args) -> None:
    """Fill missing metadata keys in library files based on schema."""
    from src.maintenance.fill_missing_metadata import process_file
    from src.schema_manager import load_schema

    schema = load_schema(args.modality, version=args.version)
    if not schema:
        print(f"Error: Could not load schema for {args.modality}")
        sys.exit(1)

    p = Path(args.path)
    if p.is_file():
        process_file(p, schema)
    elif p.is_dir():
        for f in p.glob("*.json"):
            process_file(f, schema)
    else:
        print(f"Error: Path not found: {args.path}")
        sys.exit(1)


_APP_ROOT_FOR_SCHEMAS = Path(__file__).resolve().parents[3]


def cmd_library_template_check(args) -> None:
    """The check Studio runs before a conversion: are the project's survey templates complete enough to convert with?
    With --input, the table is matched against the official templates first, as Studio's survey page does (the same
    backend functions run both)."""
    from contextlib import redirect_stdout

    from src.survey_input_checks import (
        check_project_templates,
        infer_tasks_against_official_templates,
        matching_summary,
    )
    from src.converters.id_detection import IdColumnNotDetectedError
    from src.converters.survey import MissingIdMappingError

    project_root = Path(args.project).resolve()
    input_path = Path(args.input).resolve() if getattr(args, "input", None) else None
    inferred = None
    if input_path:
        try:
            with redirect_stdout(sys.stderr):  # the converter narrates what it reads; stdout is the answer
                inferred = infer_tasks_against_official_templates(
                    input_path=input_path,
                    project_path=str(project_root),
                    id_column=args.id_column,
                    session_column=args.session_column,
                    sheet=args.sheet,
                    duplicate_handling=args.duplicate_handling,
                    separator_option=args.separator,
                    app_root=_APP_ROOT_FOR_SCHEMAS.parent,
                )
        except (IdColumnNotDetectedError, MissingIdMappingError) as exc:
            print(f"Error: {exc}")
            sys.exit(1)
        except Exception as exc:  # the answer says the matching failed; the templates are still checked
            inferred = {"match_error": str(exc)}
    elif args.tasks:
        inferred = {"tasks": [t.strip() for t in args.tasks.split(",") if t.strip()]}
    result = check_project_templates(
        project_root,
        matching_summary(input_path.name if input_path else None, inferred),
        schema_version=args.schema_version,
    )
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        matching = result["matching"]
        if matching["match_error"]:
            print(f"Warning: could not match {matching['input_file']} against the official templates: {matching['match_error']}")
        elif matching["input_file"]:
            print(f"{matching['input_file']} matches: {', '.join(matching['matched_tasks']) or 'no official template'}")
        for issue in result["issues"]:
            print(issue["message"])
        for warning in result["warnings"]:
            print(f"Warning: {Path(warning['file']).name}: {warning['message']}")
        if result["ok"]:
            print("All survey templates are complete.")
    if not result["ok"]:
        sys.exit(1)


def cmd_library_save_templates(args) -> None:
    """Save several templates (a JSON list of {filename, content}, or {"templates": [...]}) into the project's
    survey library - what Studio's "Save templates to project" does; the same function runs both."""
    from src.project_root import resolve_project_root_path
    from src.template_save import save_templates_to_project

    root = resolve_project_root_path(str(args.project))
    if root is None:
        print(f"Error: project not found: {args.project}")
        sys.exit(1)
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error: --input could not be read: {exc}")
        sys.exit(1)
    templates = data.get("templates") if isinstance(data, dict) else data
    if not templates:
        print("Error: No templates provided")
        sys.exit(1)
    result = save_templates_to_project(templates, project_root=root, app_root=_APP_ROOT_FOR_SCHEMAS)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for saved in result["saved_files"]:
            print(f"\u2705 Saved {saved['path']}")
        for line in result["warnings"] or []:
            print(f"warning: {line}")
        for line in result["errors"] or []:
            print(f"Error: {line}")
    if not result["success"]:
        sys.exit(1)


def cmd_library_template_schema(args) -> None:
    """Print the schema a template is checked against: the project's pinned version, else the latest (the same
    function answers Studio's Template Editor)."""
    from src.modality_versions import load_schema_for_project

    try:
        schema = load_schema_for_project(
            args.modality, args.project, str(Path(_APP_ROOT_FOR_SCHEMAS) / "schemas"), args.schema_version
        )
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    if not schema:
        print(f"Error: no schema found for {args.modality} version {args.schema_version}")
        sys.exit(1)
    print(json.dumps(schema, indent=2, ensure_ascii=False))


def cmd_library_template_validate(args) -> None:
    """Check one template the way Studio's Template Editor "Validate" does (the same function runs both):
    schema errors, item rules, and the language and item warnings. Exit 1 when there are errors."""
    from src.template_validate import validate_template_document

    try:
        template = json.loads(Path(args.template).read_text(encoding="utf-8"))
        result = validate_template_document(
            template, modality=args.modality, app_root=_APP_ROOT_FOR_SCHEMAS,
            schema_version=args.schema_version, is_global=bool(args.is_global),
            project_root=args.project,
        )
    except (OSError, json.JSONDecodeError, ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for error in result["errors"]:
            print(f"Error: {error['path']}: {error['message']}")
        for warning in result["language_warnings"] + result["item_warnings"]:
            print(f"Warning: {warning['message']}")
        if result["ok"]:
            print("Template is valid.")
    if not result["ok"]:
        sys.exit(1)


def _change_template_language(args, change) -> None:
    """Read --template, apply `change(template, language)`, print the result or write --output."""
    try:
        template = json.loads(Path(args.template).read_text(encoding="utf-8"))
        text = json.dumps(change(template, args.language), indent=2, ensure_ascii=False)
        if args.output:
            Path(args.output).write_text(text + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    if not args.output:
        print(text)


def cmd_library_template_remove_language(args) -> None:
    """Remove a language from a template's items, levels and instructions, as Studio's Remove Language does
    (the same function runs both). The general header is never touched. Prints the template, or writes --output."""
    from src.template_languages import remove_language

    _change_template_language(args, remove_language)


def cmd_library_template_add_language(args) -> None:
    """Add a language (empty texts) to a template's items, levels and instructions and declare it in I18n.Languages,
    as Studio's Add Language does (the same function runs both). Prints the template, or writes --output."""
    from src.template_languages import add_language

    _change_template_language(args, add_language)


def cmd_library_template_score(args) -> None:
    """How complete a template is: the numbers the template editor's rings show (the same function runs both).
    Exit 1 when it cannot be used yet (a required field is empty); recommended fields never decide that."""
    from src.template_completeness import template_completeness

    template_path = Path(args.template).resolve()
    try:
        template = json.loads(template_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error: --template could not be read: {exc}")
        sys.exit(1)
    result = template_completeness(
        template,
        source=template_path.name,
        app_root=_APP_ROOT_FOR_SCHEMAS,
        schema_version=args.schema_version,
        project=not args.is_global,
        project_root=args.project,
    )
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for label, key in (("Required", "required"), ("Recommended", "recommended")):
            part = result[key]
            print(f"{label}: {part['filled']}/{part['total']} ({result['percent'][key]}%)")
            for path in part["missing"]:
                print(f"  - {path}")
        if "project_only" in result:
            part = result["project_only"]
            print(f"Project (set when used in a project): {part['filled']}/{part['total']}")
            for path in part["open"]:
                print(f"  - {path}")
        for problem in result["problems"]:
            print(f"Problem: {problem}")
    if not result["complete"]:
        sys.exit(1)


def cmd_library_template_save(args) -> None:
    """Validate and save a single template into a project's library (or your personal one) -
    the CLI equivalent of the Studio GUI's Template Editor Save action: the same function runs both."""
    from src.template_save import TemplateExists, TemplateInvalid, save_template

    template_path = Path(args.template).resolve()
    if not template_path.exists():
        print(f"Error: --template not found: {template_path}")
        sys.exit(1)
    try:
        template = json.loads(template_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"Error: --template is not valid JSON: {exc}")
        sys.exit(1)

    to_personal = getattr(args, "to", "project") == "personal"
    if not to_personal and not args.project:
        print("Error: --project is required (or use --to personal)")
        sys.exit(1)
    try:
        saved = save_template(
            args.modality,
            args.filename,
            template,
            target="personal" if to_personal else "project",
            project_root=Path(args.project).resolve() if args.project else None,
            app_root=_APP_ROOT_FOR_SCHEMAS,
            schema_version=args.schema_version,
            relaxed=bool(args.is_global),
            allow_overwrite=bool(args.force),
        )
    except TemplateInvalid as exc:
        print("Error: template validation failed:")
        for err in exc.errors:
            print(f"  - {err['path']}: {err['message']}")
        sys.exit(1)
    except TemplateExists as exc:
        print(f'Error: "{exc.path.name}" already exists in the {"personal" if to_personal else "project"} library. Pass --force to overwrite.')
        sys.exit(1)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    for field in saved.missing:
        print(f"warning: {field['message']}")
    if saved.removed:
        print(f"removed LimeSurvey export settings from {len(saved.removed)} items")
    print(f"✅ Saved to {saved.path}")


def cmd_library_template_delete(args) -> None:
    """Delete a single project-library template — the CLI equivalent of
    the Studio GUI's Template Editor Delete action. Refuses to delete
    outside the project's own code/library/<modality>/ folder (never
    global/official templates)."""
    filename = str(args.filename).strip()
    if not filename or "/" in filename or "\\" in filename:
        print("Error: --filename must be a bare filename (no path separators)")
        sys.exit(1)
    if not filename.lower().endswith(".json"):
        filename += ".json"

    project_root = Path(args.project).resolve()
    project_folder = (project_root / "code" / "library" / args.modality).resolve()
    target = (project_folder / filename).resolve()

    if not str(target).startswith(str(project_folder)):
        print("Error: deletion is only permitted for project-library templates")
        sys.exit(1)

    if not target.exists():
        print(f"Error: template file not found: {target}")
        sys.exit(1)

    if not args.yes:
        confirmation = input(f"Delete {target}? [y/N] ").strip().lower()
        if confirmation not in {"y", "yes"}:
            print("Aborted.")
            return

    target.unlink()
    print(f"✅ Deleted {target}")


def cmd_library_share_template(args) -> None:
    """Print the prefilled share mail for a template file - the CLI equivalent of
    the Studio Template Editor's share offer after saving a new template."""
    from src.template_share import share_mail

    path = Path(args.input)
    mail = share_mail(json.loads(path.read_text(encoding="utf-8")), path.name)
    print(f"To:      {mail['to']}")
    print(f"Subject: {mail['subject']}")
    print(f"\n{mail['body']}\n")
    print(f"Mail link: {mail['mailto']}")
    print(f"Attach {path} and send it.")


def cmd_library_check_path(args) -> None:
    """Check a folder is a usable global template library (or recipes folder with
    --recipes) - the same check the Studio settings page runs before saving."""
    from src.config import library_folder_error, recipes_folder_error

    check = recipes_folder_error if args.recipes else library_folder_error
    problem = check(args.path)
    if problem:
        print(f"❌ {problem}", file=sys.stderr)
        sys.exit(1)
    print(f"✅ {args.path} is valid")
