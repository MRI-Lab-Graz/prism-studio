"""Runtime entrypoint for prism_tools CLI.

Keeps command wiring separate from the compatibility launcher script.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from src.save_gate import ensure_prism_tools_env
from src.share_publish import apply_env_identity
from src.cli.commands.anonymize import cmd_anonymize
from src.cli.commands.biosample import (
    cmd_biosample_import,
    cmd_biosample_migrate_wide,
    cmd_biosample_template,
)
from src.cli.commands.biometrics import (
    cmd_biometrics_convert,
    cmd_biometrics_detect,
    cmd_biometrics_import_excel,
)
from src.cli.commands.convert import (
    cmd_convert_physio,
    cmd_convert_wide_to_long,
    cmd_physio_batch_convert,
)
from src.cli.commands.dataset import (
    cmd_dataset_build_biometrics_smoketest,
    cmd_dataset_cleanup_project_metadata,
    cmd_dataset_rename_sessions,
    cmd_dataset_rename_subjects,
    cmd_dataset_renumber_runs,
    cmd_dataset_rewrite_entities,
    cmd_dataset_undo,
)
from src.cli.commands.file_management import (
    cmd_file_management_delete_files,
    cmd_file_management_remove_scans_tsv,
    cmd_file_management_raw_peek,
    cmd_file_management_rename_physio,
)
from src.cli.commands.json_editor import cmd_json_editor_save, cmd_json_editor_validate
from src.cli.commands.hostile_demo import cmd_dataset_build_hostile_demo
from src.cli.commands.validation_matrix import cmd_dataset_validation_matrix
from src.cli.commands.environment import (
    cmd_environment_convert,
    cmd_environment_preview,
    cmd_environment_scan_mri,
)
from src.cli.commands.library import (
    cmd_library_catalog,
    cmd_library_fill,
    cmd_library_generate_methods_text,
    cmd_library_sync,
    cmd_library_share_template,
    cmd_library_check_path,
    cmd_library_template_check,
    cmd_library_template_delete,
    cmd_library_template_save,
    cmd_library_template_add_language,
    cmd_library_template_remove_language,
    cmd_library_template_score,
    cmd_library_save_templates,
    cmd_library_template_schema,
    cmd_library_template_validate,
)
from src.cli.commands.participants import (
    cmd_participants_convert,
    cmd_participants_copies,
    cmd_participants_detect_id,
    cmd_participants_fix_bids,
    cmd_participants_merge,
    cmd_participants_neurobagel_schema,
    cmd_participants_preview,
    cmd_participants_save_mapping,
    cmd_participants_save_schema,
)
from src.cli.commands.merge_versions import cmd_merge_versions
from src.cli.commands.save_gate import cmd_save_gate
from src.cli.commands.datalad import (
    cmd_datalad_doctor,
    cmd_datalad_enable,
    cmd_datalad_identity,
    cmd_datalad_save,
    cmd_datalad_status,
)
from src.cli.commands.sessions import (
    cmd_sessions_forget_import,
    cmd_sessions_review,
    cmd_sessions_set,
    cmd_sessions_unset,
)
from src.cli.commands.methods import cmd_methods_generate
from src.cli.commands.rawdata import (
    cmd_rawdata_close,
    cmd_rawdata_methods,
    cmd_rawdata_reopen,
    cmd_rawdata_status,
)
from src.cli.commands.project import (
    cmd_project_delete,
    cmd_project_fix,
    cmd_project_fixable,
    cmd_project_generate_readme,
    cmd_project_mark,
    cmd_project_regenerate_citation,
    cmd_project_set_schema_version,
)
from src.cli.commands.rsync import cmd_rsync_config, cmd_rsync_sync
from src.cli.commands.preregistration import cmd_preregistration_draft
from src.cli.commands.export import (
    cmd_export_anc,
    cmd_export_annex_availability,
    cmd_export_deface,
    cmd_export_deface_preflight,
    cmd_export_deface_report,
    cmd_export_folder,
    cmd_export_git_lfs,
    cmd_export_openminds,
    cmd_export_openminds_tasks,
    cmd_export_project,
    cmd_export_structure,
)
from src.cli.commands.settings import cmd_settings_set, cmd_settings_show
from src.cli.commands.mapping import cmd_mapping_migrate
from src.cli.commands.run_map import cmd_run_map_set, cmd_run_map_show, cmd_run_map_unset
from src.cli.commands.session_map import (
    cmd_session_map_set,
    cmd_session_map_show,
    cmd_session_map_suggest,
    cmd_session_map_unset,
)
from src.cli.commands.session_order import (
    cmd_session_order_import,
    cmd_session_order_set,
    cmd_session_order_show,
    cmd_session_order_unset,
)
from src.cli.commands.recipes import (
    cmd_recipes_biometrics,
    cmd_recipes_draft,
    cmd_recipes_formula_check,
    cmd_recipes_formula_latex,
    cmd_recipes_load,
    cmd_recipes_migrate_reversed,
    cmd_recipes_save,
    cmd_recipes_modalities,
    cmd_recipes_where_options,
    cmd_recipes_templates,
    cmd_recipes_surveys,
    cmd_recipes_validate_file,
)
from src.cli.commands.survey import (
    cmd_survey_convert,
    cmd_survey_customizer_groups,
    cmd_survey_export_lss,
    cmd_survey_export_lss_customized,
    cmd_survey_export_pavlovia,
    cmd_survey_export_questionnaire_docx,
    cmd_survey_i18n_autotranslate,
    cmd_survey_i18n_build,
    cmd_survey_i18n_migrate,
    cmd_survey_import_excel,
    cmd_survey_import_limesurvey,
    cmd_survey_item_map,
    cmd_survey_import_codebook,
    cmd_survey_import_pavlovia,
    cmd_survey_prepare_pavlovia,
    cmd_survey_answer_codes,
    cmd_survey_detect_columns,
    cmd_survey_detect_version_contexts,
    cmd_survey_import_limesurvey_batch,
    cmd_survey_import_lsq,
    cmd_survey_validate,
)
from src.cli.commands.modality import cmd_modality_propose
from src.cli.commands.spec import (
    cmd_spec_catalog,
    cmd_spec_example,
    cmd_spec_propose_metric,
    cmd_spec_propose_new_kind,
    cmd_spec_check_kind_name,
    cmd_spec_update,
    cmd_spec_propose_values,
    cmd_spec_local_add_term,
    cmd_spec_local_add_values,
    cmd_spec_local_list,
    cmd_spec_local_remove,
    cmd_spec_local_remove_values,
    cmd_spec_local_add_survey,
    cmd_spec_local_remove_survey,
    cmd_spec_propose,
)
from src.cli.commands.lookup import cmd_doi_lookup, cmd_orcid_search
from src.cli.commands.terms import cmd_terms_check_links, cmd_terms_coverage, cmd_terms_export_links, cmd_terms_freeze, cmd_terms_list, cmd_terms_propose, cmd_terms_resolve, cmd_terms_show, cmd_terms_suggest
from src.cli.commands.modality_version import (
    cmd_modality_version_ensure,
    cmd_modality_version_freeze,
    cmd_modality_version_set,
    cmd_modality_version_list,
    cmd_modality_version_pin,
    cmd_modality_version_status,
    cmd_modality_version_update,
)
from src.cli.commands.template_export import cmd_template_export
from src.cli.dispatch import dispatch_prism_tools
from src.cli.parser import build_prism_tools_parsers

APP_ROOT = Path(__file__).resolve().parents[2]


def cmd_demo_create(args) -> None:
    """Create a demo dataset."""
    output_path = Path(args.output)
    demo_source = APP_ROOT / "demo" / "prism_demo"

    if output_path.exists():
        print(f"Error: Output path '{output_path}' already exists.")
        sys.exit(1)

    print(f"Creating demo dataset at {output_path}...")
    try:
        shutil.copytree(demo_source, output_path)
        print("✅ Demo dataset created successfully.")
    except Exception as error:
        print(f"Error creating demo dataset: {error}")
        sys.exit(1)


def main() -> None:
    apply_env_identity()
    ensure_prism_tools_env()
    parser, parsers = build_prism_tools_parsers(APP_ROOT)
    args = parser.parse_args()
    dispatch_prism_tools(
        args,
        parsers=parsers,
        handlers={
            "anonymize": cmd_anonymize,
            "template_export": cmd_template_export,
            "modality_propose": cmd_modality_propose,
            "spec_local_list": cmd_spec_local_list,
            "spec_local_add_term": cmd_spec_local_add_term,
            "spec_local_remove": cmd_spec_local_remove,
            "spec_local_add_values": cmd_spec_local_add_values,
            "spec_local_remove_values": cmd_spec_local_remove_values,
            "spec_local_add_survey": cmd_spec_local_add_survey,
            "spec_local_remove_survey": cmd_spec_local_remove_survey,
            "spec_propose": cmd_spec_propose,
            "spec_catalog": cmd_spec_catalog,
            "spec_example": cmd_spec_example,
            "spec_propose_values": cmd_spec_propose_values,
            "spec_propose_metric": cmd_spec_propose_metric,
            "spec_propose_new_kind": cmd_spec_propose_new_kind,
            "spec_check_kind_name": cmd_spec_check_kind_name,
            "spec_update": cmd_spec_update,
            "doi_lookup": cmd_doi_lookup,
            "orcid_search": cmd_orcid_search,
            "terms_check_links": cmd_terms_check_links,
            "terms_export_links": cmd_terms_export_links,
            "terms_coverage": cmd_terms_coverage,
            "terms_list": cmd_terms_list,
            "terms_show": cmd_terms_show,
            "terms_freeze": cmd_terms_freeze,
            "terms_resolve": cmd_terms_resolve,
            "terms_suggest": cmd_terms_suggest,
            "terms_propose": cmd_terms_propose,
            "modality_version_status": cmd_modality_version_status,
            "modality_version_list": cmd_modality_version_list,
            "modality_version_pin": cmd_modality_version_pin,
            "modality_version_ensure": cmd_modality_version_ensure,
            "modality_version_update": cmd_modality_version_update,
            "modality_version_freeze": cmd_modality_version_freeze,
            "modality_version_set": cmd_modality_version_set,
            "convert_physio": cmd_convert_physio,
            "wide_to_long": cmd_convert_wide_to_long,
            "demo_create": cmd_demo_create,
            "survey_import_excel": cmd_survey_import_excel,
            "survey_convert": cmd_survey_convert,
            "survey_validate": cmd_survey_validate,
            "survey_export_lss": cmd_survey_export_lss,
            "survey_customizer_groups": cmd_survey_customizer_groups,
            "survey_export_lss_customized": cmd_survey_export_lss_customized,
            "survey_export_pavlovia": cmd_survey_export_pavlovia,
            "survey_export_questionnaire_docx": cmd_survey_export_questionnaire_docx,
            "survey_import_limesurvey": cmd_survey_import_limesurvey,
            "survey_item_map": cmd_survey_item_map,
            "survey_import_codebook": cmd_survey_import_codebook,
            "survey_import_pavlovia": cmd_survey_import_pavlovia,
            "survey_prepare_pavlovia": cmd_survey_prepare_pavlovia,
            "survey_answer_codes": cmd_survey_answer_codes,
            "survey_detect_columns": cmd_survey_detect_columns,
            "survey_detect_version_contexts": cmd_survey_detect_version_contexts,
            "survey_import_limesurvey_batch": cmd_survey_import_limesurvey_batch,
            "survey_i18n_migrate": cmd_survey_i18n_migrate,
            "survey_i18n_build": cmd_survey_i18n_build,
            "survey_i18n_autotranslate": cmd_survey_i18n_autotranslate,
            "participants_detect_id": cmd_participants_detect_id,
            "participants_preview": cmd_participants_preview,
            "participants_convert": cmd_participants_convert,
            "participants_merge": cmd_participants_merge,
            "participants_copies": cmd_participants_copies,
            "participants_save_mapping": cmd_participants_save_mapping,
            "participants_neurobagel_schema": cmd_participants_neurobagel_schema,
            "participants_save_schema": cmd_participants_save_schema,
            "participants_fix_bids": cmd_participants_fix_bids,
            "datalad_doctor": cmd_datalad_doctor,
            "preregistration_draft": cmd_preregistration_draft,
            "methods_generate": cmd_methods_generate,
            "rawdata_close": cmd_rawdata_close,
            "rawdata_reopen": cmd_rawdata_reopen,
            "rawdata_methods": cmd_rawdata_methods,
            "rawdata_status": cmd_rawdata_status,
            "project_generate_readme": cmd_project_generate_readme,
            "project_regenerate_citation": cmd_project_regenerate_citation,
            "project_fixable": cmd_project_fixable,
            "project_mark": cmd_project_mark,
            "project_fix": cmd_project_fix,
            "project_delete": cmd_project_delete,
            "datalad_enable": cmd_datalad_enable,
            "datalad_identity": cmd_datalad_identity,
            "datalad_save": cmd_datalad_save,
            "datalad_status": cmd_datalad_status,
            "project_set_schema_version": cmd_project_set_schema_version,
            "rsync_config": cmd_rsync_config,
            "rsync_sync": cmd_rsync_sync,
            "export_project": cmd_export_project,
            "export_folder": cmd_export_folder,
            "export_git_lfs": cmd_export_git_lfs,
            "export_annex_availability": cmd_export_annex_availability,
            "export_structure": cmd_export_structure,
            "export_deface_report": cmd_export_deface_report,
            "export_deface_preflight": cmd_export_deface_preflight,
            "export_deface": cmd_export_deface,
            "export_anc": cmd_export_anc,
            "export_openminds": cmd_export_openminds,
            "export_openminds_tasks": cmd_export_openminds_tasks,
            "settings_show": cmd_settings_show,
            "settings_set": cmd_settings_set,
            "mapping_migrate": cmd_mapping_migrate,
            "run_map_show": cmd_run_map_show,
            "run_map_set": cmd_run_map_set,
            "run_map_unset": cmd_run_map_unset,
            "session_map_show": cmd_session_map_show,
            "session_map_set": cmd_session_map_set,
            "session_map_suggest": cmd_session_map_suggest,
            "session_map_unset": cmd_session_map_unset,
            "session_order_show": cmd_session_order_show,
            "session_order_set": cmd_session_order_set,
            "session_order_unset": cmd_session_order_unset,
            "session_order_import": cmd_session_order_import,
            "sessions_review": cmd_sessions_review,
            "sessions_set": cmd_sessions_set,
            "sessions_unset": cmd_sessions_unset,
            "sessions_forget-import": cmd_sessions_forget_import,
            "save_gate": cmd_save_gate,
            "merge_versions": cmd_merge_versions,
            "survey_import_lsq": cmd_survey_import_lsq,
            "dataset_rename_sessions": cmd_dataset_rename_sessions,
            "dataset_renumber_runs": cmd_dataset_renumber_runs,
            "dataset_undo": cmd_dataset_undo,
            "recipes_save": cmd_recipes_save,
            "recipes_draft": cmd_recipes_draft,
            "recipes_load": cmd_recipes_load,
            "recipes_formula_check": cmd_recipes_formula_check,
            "recipes_formula_latex": cmd_recipes_formula_latex,
            "recipes_templates": cmd_recipes_templates,
            "recipes_modalities": cmd_recipes_modalities,
            "recipes_where_options": cmd_recipes_where_options,
            "environment_preview": cmd_environment_preview,
            "environment_convert": cmd_environment_convert,
            "environment_scan_mri": cmd_environment_scan_mri,
            "biometrics_detect": cmd_biometrics_detect,
            "biometrics_convert": cmd_biometrics_convert,
            "biometrics_import_excel": cmd_biometrics_import_excel,
            "biosample_template": cmd_biosample_template,
            "biosample_import": cmd_biosample_import,
            "biosample_migrate_wide": cmd_biosample_migrate_wide,
            "physio_batch_convert": cmd_physio_batch_convert,
            "library_generate_methods_text": cmd_library_generate_methods_text,
            "library_sync": cmd_library_sync,
            "library_catalog": cmd_library_catalog,
            "library_fill": cmd_library_fill,
            "library_template_save": cmd_library_template_save,
            "library_template_check": cmd_library_template_check,
            "library_template_add_language": cmd_library_template_add_language,
            "library_template_remove_language": cmd_library_template_remove_language,
            "library_template_score": cmd_library_template_score,
            "library_template_schema": cmd_library_template_schema,
            "library_template_validate": cmd_library_template_validate,
            "library_save_templates": cmd_library_save_templates,
            "library_share_template": cmd_library_share_template,
            "library_check_path": cmd_library_check_path,
            "library_template_delete": cmd_library_template_delete,
            "dataset_build_biometrics_smoketest": cmd_dataset_build_biometrics_smoketest,
            "dataset_cleanup_project_metadata": cmd_dataset_cleanup_project_metadata,
            "dataset_rename_subjects": cmd_dataset_rename_subjects,
            "dataset_rewrite_entities": cmd_dataset_rewrite_entities,
            "file_management_delete_files": cmd_file_management_delete_files,
            "file_management_remove_scans_tsv": cmd_file_management_remove_scans_tsv,
            "file_management_raw_peek": cmd_file_management_raw_peek,
            "file_management_rename_physio": cmd_file_management_rename_physio,
            "json_editor_save": cmd_json_editor_save,
            "json_editor_validate": cmd_json_editor_validate,
            "dataset_build_hostile_demo": cmd_dataset_build_hostile_demo,
            "dataset_validation_matrix": cmd_dataset_validation_matrix,
            "recipes_surveys": cmd_recipes_surveys,
            "recipes_biometrics": cmd_recipes_biometrics,
            "recipes_validate_file": cmd_recipes_validate_file,
            "recipes_migrate_reversed": cmd_recipes_migrate_reversed,
        },
    )


if __name__ == "__main__":
    main()
