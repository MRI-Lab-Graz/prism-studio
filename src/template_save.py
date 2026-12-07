"""Saving a template into a library: one function for ``library template-save`` and Studio's Save button."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.personal_library import personal_library_folder
from src.prism_template_validation import (
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    is_missing_field_error,
    missing_required_fields,
    relax_schema_for_library_template,
    strip_template_editor_internal_keys,
    validate_template_against_schema,
    with_default_task_name,
)
from src.modality_versions import load_schema_for_project
from src.schema_manager import apply_schema_validation_profile
from src.survey_export_settings import strip_export_settings
from src.survey_template_normalization import normalize_survey_template_for_validation
from src.utils.io import dump_json_text


@dataclass
class SavedTemplate:
    """What a save did: the file, the problems it does not refuse over (``{path, message, severity}``; severity is
    SEVERITY_ERROR or SEVERITY_WARNING from ``src.prism_template_validation``), and what it stripped."""

    path: Path
    missing: list[dict]
    removed: list[str]


class TemplateInvalid(Exception):
    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__("; ".join(f"{e.get('path')}: {e.get('message')}" for e in errors))


class TemplateExists(Exception):
    def __init__(self, path: Path):
        self.path = path
        super().__init__(f"{path.name} already exists")


class TemplateIncomplete(TemplateInvalid):
    """A template used for converting or exporting lacks required fields; the message has one line per field."""

    def __init__(self, errors: list[dict], tasks=()):
        self.errors = errors
        self.tasks = list(tasks)  # the tasks whose templates are incomplete, when a conversion found them
        Exception.__init__(self, "\n".join(e["message"] for e in errors))


_MISSING_HINTS = {"Technical/Respondent": " – set who answered the questionnaire (self, parent, clinician, …)"}


def gate_schema(*, app_root=None, schema_version: str = "stable", project: bool = True, project_root=None) -> dict:
    """The survey schema a template used for converting (``project=True``: a project copy) or exporting
    (``project=False``: the global fields only) must satisfy."""
    schema = apply_schema_validation_profile(
        load_schema_for_project(
            "survey", project_root, str(Path(app_root) / "schemas") if app_root else None, schema_version
        ),
        profile="project",
    )
    return schema if project else relax_schema_for_library_template(schema)


def gate_findings(template: dict, *, source: str, schema: dict) -> list[dict]:
    """The error findings that stop a template from being used: required fields not filled in, and declared-language
    errors. The file name is the task name."""
    template = with_default_task_name(template, Path(source).name, "survey")
    found = [*missing_required_fields(template, schema), *_language_findings(template)]
    return [f for f in found if f["severity"] == SEVERITY_ERROR]


def require_complete_template(
    template: dict, *, source: str, app_root=None, schema_version: str = "stable", project: bool = True, project_root=None
) -> None:
    """Raise ``TemplateIncomplete`` unless ``template`` has every field the survey schema requires and no
    declared-language error. Saving never needs this; using a template does. A template used in a project
    (``project=True``, converting data) is a project copy and needs the project-level fields (Respondent,
    AdministrationMethod, SoftwarePlatform) too; an export of a template (``project=False``) needs the global
    fields only."""
    schema = gate_schema(app_root=app_root, schema_version=schema_version, project=project, project_root=project_root)
    errors = [
        {"path": f["path"], "message": f"{f['message']} in {source}{_MISSING_HINTS.get(f['path'], '')}"}
        for f in gate_findings(template, source=source, schema=schema)
    ]
    if errors:
        raise TemplateIncomplete(errors)


def save_template(
    modality: str,
    filename: str,
    template: dict,
    *,
    target: str,
    project_root,
    app_root,
    schema_version: str = "stable",
    relaxed: bool = False,
    allow_overwrite: bool = False,
) -> SavedTemplate:
    """Validate ``template`` and write it into the project's ``code/library/<modality>`` (``target="project"``) or
    the personal library (``"personal"``). ``relaxed`` validates it as a library template (not a project copy), as
    every personal one is: the project-only fields are optional, the task name never is.

    Export settings are stripped from a survey template first. Required fields that are missing or empty, and
    language findings (``I18n.Languages`` against the texts), do not refuse the save: the file is written and they
    come back in ``SavedTemplate.missing``. Every other schema error raises TemplateInvalid.

    Raises ValueError (bad filename or template), TemplateInvalid, TemplateExists, RuntimeError (no project or
    personal library to save into) and FileNotFoundError (no schema).
    """
    filename = str(filename or "").strip()
    if not filename or "/" in filename or "\\" in filename:
        raise ValueError("Invalid filename: it must be a bare filename (no path separators)")
    if not filename.lower().endswith(".json"):
        filename += ".json"
    if not isinstance(template, dict):
        raise ValueError("Template must be a JSON object")

    template = strip_template_editor_internal_keys(template)
    removed: list[str] = []
    if modality == "survey":
        template, removed = strip_export_settings(template)
        template = normalize_survey_template_for_validation(template)

    schema = load_schema_for_project(
        modality, project_root if target == "project" else None, str(Path(app_root) / "schemas"), schema_version
    )
    if not schema:
        raise FileNotFoundError(f"No schema found for modality={modality} version={schema_version}")
    if isinstance(template.get("Metadata"), dict) and isinstance(schema.get("version"), str):
        template = {**template, "Metadata": {**template["Metadata"], "SchemaVersion": schema["version"]}}  # what it was checked against
    relaxed = relaxed or target == "personal"
    if relaxed:
        schema = relax_schema_for_library_template(schema)
    errors = list(validate_template_against_schema(instance=template, schema=schema))
    missing = missing_required_fields(template, schema)
    refused = [e for e in errors if not is_missing_field_error(e, template, missing)]
    if refused:
        raise TemplateInvalid(refused)
    missing += _language_findings(template)

    if target == "personal":
        folder = personal_library_folder(modality, app_root)
    elif project_root is None:
        raise RuntimeError("Select a project first; templates are saved into the project's code/library.")
    else:
        folder = Path(project_root) / "code" / "library" / modality
    path = folder / filename
    if path.exists() and not allow_overwrite:
        raise TemplateExists(path)
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_json_text(template), encoding="utf-8")
    return SavedTemplate(path=path, missing=missing, removed=removed)


def save_templates_to_project(templates: list, *, project_root, app_root) -> dict:
    """Save the survey templates a conversion made (``[{filename, content}]``) into the project's library: what
    Studio's "Save templates to project" and ``library save-templates`` answer.

    Each one goes through ``save_template``, so it is validated, stripped of export settings and written the same
    way as a template saved from the editor. A file that already exists is overwritten (the user chose to save
    these). A template that is refused is reported in ``errors`` and skipped; the others are still saved.
    ``success`` means at least one file was written. ``warnings`` lists fields a saved template still lacks."""
    folder = Path(project_root) / "code" / "library" / "survey"
    saved, errors, warnings = [], [], []
    for entry in templates:
        filename = (entry or {}).get("filename") if isinstance(entry, dict) else None
        content = entry.get("content") if isinstance(entry, dict) else None
        if not filename or content is None:
            errors.append("Invalid template entry: missing filename or content")
            continue
        try:
            result = save_template(
                "survey", filename, content, target="project", project_root=project_root, app_root=app_root,
                allow_overwrite=True,
            )
        except TemplateInvalid as exc:
            errors.append(f"{filename}: {exc}")
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            errors.append(f"{filename}: {exc}")
        else:
            saved.append({"filename": result.path.name, "path": str(result.path)})
            warnings += [f"{result.path.name}: {m['message']}" for m in result.missing]
    return {
        "success": bool(saved),
        "saved_files": saved,
        "saved_count": len(saved),
        "library_path": str(folder),
        "errors": errors or None,
        "warnings": warnings or None,
    }


def _texts(value) -> list[str]:
    values = value.values() if isinstance(value, dict) else [value]
    return [v.strip() for v in values if isinstance(v, str) and v.strip()]


def _copied_description_warnings(template: dict) -> list[dict]:
    """Older Excel imports took Study.Description from the first item's text; report a description that is an item's."""
    from src.template_languages import NOT_ITEMS, section

    study_texts = set(_texts(section(template, "Study").get("Description")))
    if not study_texts:
        return []
    items = {k: v for k, v in template.items() if k not in NOT_ITEMS and isinstance(v, dict)}
    if len(items) < 2:  # a one-item instrument may well describe itself with its only item
        return []
    for key, item in items.items():
        if study_texts & set(_texts(item.get("Description"))):
            return [{
                "path": "Study.Description",
                "message": f"Study.Description is the same text as item {key}; describe the instrument itself "
                "(older Excel imports took it from the first item).",
                "severity": SEVERITY_WARNING,
            }]
    return []


def template_warnings(template: dict) -> tuple[list[dict], list[dict]]:
    """(language, item) findings that do not stop a template from being used but the user should see. A check that
    cannot run is itself a warning: it is never skipped silently."""
    from src.template_validator import TemplateValidator

    language: list[dict] = []
    items: list[dict] = []
    try:
        language = TemplateValidator.validate_language_consistency_from_data(
            template, file_name="template", supersede_declared=True
        )
    except Exception as exc:
        language = [{"path": "(template)", "message": f"The language check could not run: {exc}", "severity": SEVERITY_WARNING}]
    try:
        items = [f for f in TemplateValidator.validate_item_rules_from_data(template) if f["severity"] != SEVERITY_ERROR]
    except Exception as exc:
        items = [{"path": "(template)", "message": f"The item check could not run: {exc}", "severity": SEVERITY_WARNING}]
    return language, items + _copied_description_warnings(template)


def _language_findings(template: dict) -> list[dict]:
    from src.template_validator import TemplateValidator

    findings = TemplateValidator.validate_language_consistency_from_data(template, supersede_declared=True)
    return [{"path": f["path"], "message": f["message"], "severity": f["severity"]} for f in findings]
