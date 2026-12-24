import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, session

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
app_path = os.path.join(project_root, "app")
if app_path not in sys.path:
    sys.path.insert(0, app_path)

from src.datalad_doctor import install_command
from src.project_icons import get_project_icon_classes


class _ProjectManagerStub:
    def __init__(self):
        self.validated_path = None
        self.create_calls = []
        self.init_calls = []

    def validate_structure(self, path: str):
        self.validated_path = path
        return {"valid": True, "issues": [], "fixable_issues": [], "stats": {}}

    def create_project(self, path: str, config: dict):
        self.create_calls.append((path, config))
        return {"success": True, "path": path, "created_files": [], "message": "ok"}

    def init_on_existing_bids(self, path: str, config: dict, *, progress_callback=None):
        self.init_calls.append((path, config))
        if progress_callback is not None:
            progress_callback("stub init started", "info")
        return {"success": True, "path": path, "created_files": [], "message": "ok"}

    def inspect_remote_dataset_source(self, remote_url: str):
        normalized = str(remote_url or "").strip()
        if not normalized:
            return {
                "active": False,
                "valid": False,
                "requires_datalad": False,
                "message": "",
            }
        return {
            "active": True,
            "valid": True,
            "remote_url": normalized,
            "remote_kind": "openneuro" if "OpenNeuroDatasets" in normalized else "git",
            "requires_datalad": "OpenNeuroDatasets" in normalized,
            "clone_method": "datalad_install" if "OpenNeuroDatasets" in normalized else "git_clone",
            "message": "ok",
        }

    def get_datalad_status(self, path: str, *, fast: bool = False):
        return {
            "enabled": False,
            "available": False,
            "can_save": False,
            "message": "Current project is not a DataLad dataset.",
            "path": str(path),
        }


class TestProjectsLifecycleHandlers(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.tmp_dir.name) / "demo_project"
        self.project_root.mkdir(parents=True, exist_ok=True)
        (self.project_root / "project.json").write_text("{}", encoding="utf-8")
        self.project_root_alt = Path(self.tmp_dir.name) / "demo_project_alt"
        self.project_root_alt.mkdir(parents=True, exist_ok=True)
        (self.project_root_alt / "project.json").write_text(
            '{"name": "Alt Dataset"}',
            encoding="utf-8",
        )
        self.app = Flask(__name__)
        self.app.secret_key = os.urandom(32)
        self.module = importlib.import_module(
            "src.web.blueprints.projects_lifecycle_handlers"
        )
        self.handle_datalad_preflight_status = self.module.handle_datalad_preflight_status
        self.handle_remote_source_status = self.module.handle_remote_source_status
        self.handle_validate_project = self.module.handle_validate_project
        self.handle_project_path_status = self.module.handle_project_path_status
        self.handle_set_current = self.module.handle_set_current
        self.handle_project_summary = self.module.handle_project_summary
        self.handle_get_recent_projects = self.module.handle_get_recent_projects
        self.handle_set_recent_projects = self.module.handle_set_recent_projects
        self.handle_recruitment_location_search = (
            self.module.handle_recruitment_location_search
        )
        self.allowed_icons = set(get_project_icon_classes())

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_validate_project_accepts_project_directory(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Dataset From JSON"}', encoding="utf-8"
        )
        manager = _ProjectManagerStub()
        captured = {}

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        with self.app.test_request_context(
            "/api/projects/validate",
            method="POST",
            json={"path": str(self.project_root)},
        ):
            response = self.handle_validate_project(
                project_manager=manager,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(manager.validated_path, str(self.project_root))
        self.assertEqual(body["current_project"]["path"], str(self.project_root))
        self.assertEqual(body["current_project"]["name"], "Dataset From JSON")
        self.assertIn(body["current_project"]["icon"], self.allowed_icons)
        self.assertEqual(
            body["current_project"]["project_json_path"],
            str(self.project_root / "project.json"),
        )
        self.assertEqual(captured["path"], str(self.project_root))
        self.assertEqual(captured["name"], "Dataset From JSON")

        project_payload = json.loads(
            (self.project_root / "project.json").read_text(encoding="utf-8")
        )
        self.assertIn(project_payload.get("icon"), self.allowed_icons)

    def test_set_current_prefers_project_json_name(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Resolved Name"}', encoding="utf-8"
        )
        (self.project_root / "sub-01" / "ses-01" / "func").mkdir(parents=True)
        (self.project_root / "dataset_description.json").write_text(
            "{}", encoding="utf-8"
        )
        captured = {}

        def get_current_project():
            return {
                "path": captured.get("path", ""),
                "name": captured.get("name", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root), "name": "Stale Name"},
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(body["current"]["path"], str(self.project_root))
        self.assertEqual(body["current"]["name"], "Resolved Name")
        self.assertEqual(body["project_summary"]["subjects"], 1)
        self.assertEqual(body["project_summary"]["sessions"], 1)
        self.assertEqual(body["project_summary"]["modalities"], 1)
        self.assertEqual(body["project_summary"]["session_labels"], ["ses-01"])
        self.assertEqual(body["project_summary"]["modality_labels"], ["func"])
        self.assertTrue(body["project_summary"]["has_dataset_description"])
        self.assertFalse(body["project_summary"]["has_participants_tsv"])
        self.assertEqual(captured["name"], "Resolved Name")
        self.assertEqual(captured["last_name"], "Resolved Name")
        self.assertIn(body["current"]["icon"], self.allowed_icons)

    def test_set_current_metadata_only_returns_shallow_summary_without_status(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Resolved Name"}', encoding="utf-8"
        )
        captured = {}

        def get_current_project():
            raise AssertionError("metadata-only activation must not load DataLad status")

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root), "metadata_only": True},
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=lambda *_args: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["current"]["path"], str(self.project_root))
        self.assertEqual(body["current"]["name"], "Resolved Name")
        self.assertEqual(body["current"]["datalad"], {})
        # metadata_only costs one directory read: exact subject count and root
        # file checks, with sessions/modalities taken from project.json.
        summary = body["project_summary"]
        self.assertEqual(summary["scan"], "shallow")
        self.assertEqual(summary["subjects"], 0)
        self.assertEqual(captured["path"], str(self.project_root))

    def test_project_summary_returns_deep_counts_for_current_project(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Resolved Name"}', encoding="utf-8"
        )
        (self.project_root / "sub-01" / "ses-01" / "func").mkdir(parents=True)

        with self.app.test_request_context("/api/projects/summary"):
            session["current_project_path"] = str(self.project_root)
            response = self.handle_project_summary()

        body = response.get_json()
        self.assertTrue(body["success"])
        summary = body["project_summary"]
        self.assertEqual(summary["scan"], "deep")
        self.assertEqual(summary["subjects"], 1)
        self.assertEqual(summary["sessions"], 1)
        self.assertEqual(summary["modality_labels"], ["func"])

    def test_project_summary_without_current_project_errors(self):
        with self.app.test_request_context("/api/projects/summary"):
            response, status_code = self.handle_project_summary()

        self.assertEqual(status_code, 400)
        self.assertFalse(response.get_json()["success"])

    def test_set_current_deferred_datalad_status_keeps_quick_summary(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Resolved Name"}', encoding="utf-8"
        )
        (self.project_root / "sub-01" / "ses-01" / "func").mkdir(parents=True)

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root), "defer_datalad_status": True},
        ):
            response = self.handle_set_current(
                get_current_project=lambda: (_ for _ in ()).throw(
                    AssertionError("deferred status must not query DataLad")
                ),
                set_current_project=lambda *_args: None,
                save_last_project=lambda *_args: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["current"]["datalad"], {})
        self.assertEqual(body["project_summary"]["subjects"], 1)
        self.assertEqual(body["project_summary"]["modalities"], 1)

    def test_set_current_does_not_persist_generated_icon_on_open(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Resolved Name"}', encoding="utf-8"
        )

        captured = {}

        def get_current_project():
            return {
                "path": captured.get("path", ""),
                "name": captured.get("name", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root), "name": "Resolved Name"},
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertIn(body["current"]["icon"], self.allowed_icons)

        project_payload = json.loads(
            (self.project_root / "project.json").read_text(encoding="utf-8")
        )
        self.assertNotIn("icon", project_payload)

    def test_project_path_status_accepts_project_directory(self):
        with self.app.test_request_context(
            "/api/projects/path-status",
            method="POST",
            json={"path": str(self.project_root)},
        ):
            response = self.handle_project_path_status()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertTrue(body["available"])
        self.assertTrue(body["is_dir"])
        self.assertFalse(body["is_empty_dir"])
        self.assertTrue(body["has_non_system_entries"])
        self.assertEqual(
            body["project_json_path"], str(self.project_root / "project.json")
        )

    def test_project_path_status_ignores_system_files_for_empty_directory(self):
        target_root = Path(self.tmp_dir.name) / "empty_target"
        target_root.mkdir(parents=True, exist_ok=True)
        (target_root / "Thumbs.db").write_text("", encoding="utf-8")
        (target_root / ".DS_Store").write_text("", encoding="utf-8")

        with self.app.test_request_context(
            "/api/projects/path-status",
            method="POST",
            json={"path": str(target_root)},
        ):
            response = self.handle_project_path_status()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertTrue(body["exists"])
        self.assertTrue(body["is_dir"])
        self.assertTrue(body["is_empty_dir"])
        self.assertFalse(body["has_non_system_entries"])
        self.assertFalse(body["available"])

    def test_project_path_status_includes_datalad_preflight_state(self):
        target_root = Path(self.tmp_dir.name) / "new_target"

        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: {
                "datalad": "/usr/bin/datalad",
                "git-annex": None,
            }.get(executable),
        ):
            with self.app.test_request_context(
                "/api/projects/path-status",
                method="POST",
                json={"path": str(target_root)},
            ):
                response = self.handle_project_path_status()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertIn("datalad_preflight", body)
        self.assertTrue(body["datalad_preflight"]["available"])
        self.assertFalse(body["datalad_preflight"]["annex_available"])
        self.assertFalse(body["datalad_preflight"]["can_enable"])
        self.assertIn("git-annex", body["datalad_preflight"]["message"])
        self.assertIn(install_command(), body["datalad_preflight"]["message"])

    def test_datalad_preflight_status_reports_machine_availability(self):
        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: {
                "datalad": "/usr/bin/datalad",
                "git-annex": "/usr/bin/git-annex",
            }.get(executable),
        ):
            with self.app.test_request_context(
                "/api/projects/datalad/preflight",
                method="GET",
            ):
                response = self.handle_datalad_preflight_status()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertIn("datalad_preflight", body)
        self.assertTrue(body["datalad_preflight"]["available"])
        self.assertTrue(body["datalad_preflight"]["annex_available"])
        self.assertTrue(body["datalad_preflight"]["can_enable"])
        self.assertIn("DataLad and git-annex", body["datalad_preflight"]["message"])

    def test_datalad_preflight_status_warns_when_windows_symlinks_unsupported(self):
        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: {
                "datalad": "/usr/bin/datalad",
                "git-annex": "/usr/bin/git-annex",
            }.get(executable),
        ), patch.object(
            self.module, "windows_symlinks_supported", return_value=False
        ), patch.object(
            self.module, "windows_long_paths_enabled", return_value=True
        ):
            with self.app.test_request_context(
                "/api/projects/datalad/preflight",
                method="GET",
            ):
                response = self.handle_datalad_preflight_status()

        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertFalse(body["datalad_preflight"]["windows_symlinks_supported"])
        self.assertTrue(body["datalad_preflight"]["windows_long_paths_enabled"])
        self.assertIn("adjusted unlocked", body["datalad_preflight"]["message"])

    def test_datalad_preflight_status_warns_when_windows_long_paths_not_confirmed(self):
        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: {
                "datalad": "/usr/bin/datalad",
                "git-annex": "/usr/bin/git-annex",
            }.get(executable),
        ), patch.object(
            self.module, "windows_symlinks_supported", return_value=True
        ), patch.object(
            self.module, "windows_long_paths_enabled", return_value=False
        ):
            with self.app.test_request_context(
                "/api/projects/datalad/preflight",
                method="GET",
            ):
                response = self.handle_datalad_preflight_status()

        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertFalse(body["datalad_preflight"]["windows_long_paths_enabled"])
        self.assertIn("MAX_PATH", body["datalad_preflight"]["message"])

    def test_datalad_preflight_status_unchanged_off_windows(self):
        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: {
                "datalad": "/usr/bin/datalad",
                "git-annex": "/usr/bin/git-annex",
            }.get(executable),
        ), patch.object(
            self.module, "windows_symlinks_supported", return_value=None
        ), patch.object(
            self.module, "windows_long_paths_enabled", return_value=None
        ):
            with self.app.test_request_context(
                "/api/projects/datalad/preflight",
                method="GET",
            ):
                response = self.handle_datalad_preflight_status()

        resp_obj = response[0] if isinstance(response, tuple) else response
        preflight = resp_obj.get_json()["datalad_preflight"]

        self.assertIsNone(preflight["windows_symlinks_supported"])
        self.assertIsNone(preflight["windows_long_paths_enabled"])
        self.assertEqual(
            preflight["message"],
            "DataLad and git-annex are available for project setup.",
        )

    def test_remote_source_status_marks_openneuro_remote_disabled_without_datalad(self):
        manager = _ProjectManagerStub()

        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: None,
        ):
            with self.app.test_request_context(
                "/api/projects/remote-source-status",
                method="POST",
                json={"remote_url": "https://github.com/OpenNeuroDatasets/ds003612.git"},
            ):
                response = self.handle_remote_source_status(manager)

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertTrue(body["remote_source"]["requires_datalad"])
        self.assertTrue(body["remote_source"]["disabled"])
        self.assertFalse(body["remote_source"]["datalad_preflight"]["can_enable"])

    def test_remote_source_status_keeps_generic_git_enabled_without_datalad(self):
        manager = _ProjectManagerStub()

        with patch.object(
            self.module.shutil,
            "which",
            side_effect=lambda executable: None,
        ):
            with self.app.test_request_context(
                "/api/projects/remote-source-status",
                method="POST",
                json={"remote_url": "https://github.com/example/dataset.git"},
            ):
                response = self.handle_remote_source_status(manager)

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertFalse(body["remote_source"]["requires_datalad"])
        self.assertFalse(body["remote_source"]["disabled"])

    def test_create_project_forwards_datalad_opt_out(self):
        manager = _ProjectManagerStub()
        captured = {}

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        target_path = Path(self.tmp_dir.name) / "created_project"
        with self.app.test_request_context(
            "/api/projects/create",
            method="POST",
            json={"path": str(target_path), "name": "created_project", "use_datalad": False},
        ):
            response = self.module.handle_create_project(
                project_manager=manager,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(manager.create_calls[0][1]["use_datalad"], False)

    def test_create_project_writes_the_dataset_name_not_the_folder_name(self):
        from src.project_manager import ProjectManager

        target_path = Path(self.tmp_dir.name) / "studylife"
        with self.app.test_request_context(
            "/api/projects/create",
            method="POST",
            json={"path": str(target_path), "name": "studylife", "title": "StudyLife: a winter term"},
        ):
            response = self.module.handle_create_project(
                project_manager=ProjectManager(),
                set_current_project=lambda path, name=None: None,
                save_last_project=lambda path, name=None: None,
            )

        self.assertTrue(response.get_json()["success"])
        description = json.loads((target_path / "dataset_description.json").read_text(encoding="utf-8"))
        self.assertEqual(description["Name"], "StudyLife: a winter term")
        self.assertIn('title: "StudyLife: a winter term"', (target_path / "CITATION.cff").read_text(encoding="utf-8"))
        project = json.loads((target_path / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(project["Basics"]["Name"], "StudyLife: a winter term")

    def test_init_on_bids_forwards_datalad_default_off(self):
        manager = _ProjectManagerStub()
        captured = {}

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        target_path = Path(self.tmp_dir.name) / "existing_bids"
        target_path.mkdir(parents=True, exist_ok=True)
        with self.app.test_request_context(
            "/api/projects/init-on-bids",
            method="POST",
            json={"path": str(target_path), "name": "existing_bids"},
        ):
            response = self.module.handle_init_on_bids(
                project_manager=manager,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(manager.init_calls[0][1]["use_datalad"], False)

    def test_init_on_bids_streams_progress_to_job_log_when_job_id_given(self):
        """A client-supplied job_id lets the browser poll live progress lines
        while the (potentially long-running) init-on-bids request is still in
        flight - see handle_init_on_bids_log."""
        manager = _ProjectManagerStub()
        target_path = Path(self.tmp_dir.name) / "existing_bids"
        target_path.mkdir(parents=True, exist_ok=True)
        job_id = "test-job-123"

        with self.app.test_request_context(
            "/api/projects/init-on-bids",
            method="POST",
            json={"path": str(target_path), "name": "existing_bids", "job_id": job_id},
        ):
            response = self.module.handle_init_on_bids(
                project_manager=manager,
                set_current_project=lambda *a, **k: None,
                save_last_project=lambda *a, **k: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])

        with self.app.test_request_context(
            f"/api/projects/init-on-bids-log/{job_id}", method="GET"
        ):
            log_response = self.module.handle_init_on_bids_log(job_id)

        log_body = log_response.get_json()
        self.assertTrue(log_body["done"])
        self.assertTrue(
            any(entry["message"] == "stub init started" for entry in log_body["logs"])
        )

    def test_init_on_bids_log_returns_404_for_unknown_job(self):
        with self.app.test_request_context(
            "/api/projects/init-on-bids-log/does-not-exist", method="GET"
        ):
            response = self.module.handle_init_on_bids_log("does-not-exist")

        self.assertEqual(response[1], 404)

    def test_init_on_bids_triggers_auto_environment_enrichment_by_default(self):
        manager = _ProjectManagerStub()
        target_path = Path(self.tmp_dir.name) / "existing_bids_mri"
        (target_path / "rawdata" / "sub-01" / "ses-01" / "anat").mkdir(parents=True, exist_ok=True)
        (target_path / "rawdata" / "sub-01" / "ses-01" / "anat" / "sub-01_ses-01_T1w.json").write_text(
            json.dumps({"AcquisitionDateTime": "2026-02-26T14:30:00", "InstitutionName": "Graz"}),
            encoding="utf-8",
        )

        with patch(
            "src.web.blueprints.conversion_environment_handlers.threading.Thread"
        ) as mock_thread:
            with self.app.test_request_context(
                "/api/projects/init-on-bids",
                method="POST",
                json={"path": str(target_path), "name": "existing_bids_mri"},
            ):
                response = self.module.handle_init_on_bids(
                    project_manager=manager,
                    set_current_project=lambda *a, **k: None,
                    save_last_project=lambda *a, **k: None,
                )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertTrue(manager.init_calls[0][1]["auto_environment_enrichment"])
        self.assertIsNotNone(body.get("environment_enrichment_job_id"))
        mock_thread.assert_called_once()

    def test_init_on_bids_skips_auto_environment_enrichment_when_opted_out(self):
        manager = _ProjectManagerStub()
        target_path = Path(self.tmp_dir.name) / "existing_bids_no_enrich"
        (target_path / "rawdata" / "sub-01" / "ses-01" / "anat").mkdir(parents=True, exist_ok=True)
        (target_path / "rawdata" / "sub-01" / "ses-01" / "anat" / "sub-01_ses-01_T1w.json").write_text(
            json.dumps({"AcquisitionDateTime": "2026-02-26T14:30:00", "InstitutionName": "Graz"}),
            encoding="utf-8",
        )

        with patch(
            "src.web.blueprints.conversion_environment_handlers.threading.Thread"
        ) as mock_thread:
            with self.app.test_request_context(
                "/api/projects/init-on-bids",
                method="POST",
                json={
                    "path": str(target_path),
                    "name": "existing_bids_no_enrich",
                    "auto_environment_enrichment": False,
                },
            ):
                response = self.module.handle_init_on_bids(
                    project_manager=manager,
                    set_current_project=lambda *a, **k: None,
                    save_last_project=lambda *a, **k: None,
                )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertFalse(manager.init_calls[0][1]["auto_environment_enrichment"])
        self.assertNotIn("environment_enrichment_job_id", body)
        mock_thread.assert_not_called()

    def test_init_on_bids_forwards_remote_clone_config(self):
        manager = _ProjectManagerStub()

        target_path = Path(self.tmp_dir.name) / "remote_bids"
        with self.app.test_request_context(
            "/api/projects/init-on-bids",
            method="POST",
            json={
                "path": str(target_path),
                "name": "remote_bids",
                "remote_url": "https://github.com/OpenNeuroDatasets/ds003612.git",
                "source_type": "remote",
                "use_datalad": False,
            },
        ):
            response = self.module.handle_init_on_bids(
                project_manager=manager,
                set_current_project=lambda path, name=None: None,
                save_last_project=lambda path, name=None: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(
            manager.init_calls[0][1]["remote_url"],
            "https://github.com/OpenNeuroDatasets/ds003612.git",
        )
        self.assertEqual(manager.init_calls[0][1]["source_type"], "remote")

    def test_init_on_bids_accepts_remote_clone_destination_without_bids_root(self):
        manager = _ProjectManagerStub()

        clone_path = Path(self.tmp_dir.name) / "remote_clone_destination"
        with self.app.test_request_context(
            "/api/projects/init-on-bids",
            method="POST",
            json={
                "clone_path": str(clone_path),
                "name": "remote_bids",
                "remote_url": "https://github.com/OpenNeuroDatasets/ds003612.git",
                "source_type": "remote",
                "use_datalad": False,
            },
        ):
            response = self.module.handle_init_on_bids(
                project_manager=manager,
                set_current_project=lambda path, name=None: None,
                save_last_project=lambda path, name=None: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(manager.init_calls[0][0], str(clone_path))

    def test_init_on_bids_remote_request_ignores_datalad_toggle(self):
        manager = _ProjectManagerStub()

        clone_path = Path(self.tmp_dir.name) / "remote_clone_destination"
        with self.app.test_request_context(
            "/api/projects/init-on-bids",
            method="POST",
            json={
                "clone_path": str(clone_path),
                "name": "remote_bids",
                "remote_url": "https://github.com/OpenNeuroDatasets/ds003612.git",
                "source_type": "remote",
                "use_datalad": True,
            },
        ):
            response = self.module.handle_init_on_bids(
                project_manager=manager,
                set_current_project=lambda path, name=None: None,
                save_last_project=lambda path, name=None: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertFalse(manager.init_calls[0][1]["use_datalad"])

    def test_init_on_bids_rejects_remote_source_without_clone_destination(self):
        manager = _ProjectManagerStub()

        with self.app.test_request_context(
            "/api/projects/init-on-bids",
            method="POST",
            json={
                "name": "remote_bids",
                "remote_url": "https://github.com/OpenNeuroDatasets/ds003612.git",
                "source_type": "remote",
                "use_datalad": False,
            },
        ):
            response = self.module.handle_init_on_bids(
                project_manager=manager,
                set_current_project=lambda path, name=None: None,
                save_last_project=lambda path, name=None: None,
            )

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 400)
        self.assertFalse(body["success"])
        self.assertIn("Clone destination", body["error"])

    def test_create_project_response_includes_current_project_datalad_state(self):
        manager = _ProjectManagerStub()
        manager.get_datalad_status = lambda path: {
            "enabled": True,
            "available": True,
            "can_save": True,
            "message": "Current project is tracked by DataLad.",
            "path": str(path),
        }

        target_path = Path(self.tmp_dir.name) / "created_project"
        with self.app.test_request_context(
            "/api/projects/create",
            method="POST",
            json={"path": str(target_path), "name": "created_project", "use_datalad": True},
        ):
            response = self.module.handle_create_project(
                project_manager=manager,
                set_current_project=lambda path, name=None: None,
                save_last_project=lambda path, name=None: None,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertTrue(body["current_project"]["datalad"]["enabled"])

    def test_projects_get_current_project_includes_datalad_status(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")
        (self.project_root / ".prismrc.json").write_text(
            json.dumps(
                {
                    "projectPreferences": {
                        "datalad": {
                            "setup_intent": "declined",
                            "ask_on_open": False,
                        }
                    }
                }
            ),
            encoding="utf-8",
        )

        with self.app.test_request_context("/projects"):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            session["current_project_icon"] = "🧪"
            original_manager = projects_module._project_manager
            try:
                class _DataladManager:
                    def get_datalad_status(self, path, *, fast: bool = False):
                        return {
                            "enabled": True,
                            "available": True,
                            "can_save": True,
                            "message": "Current project is tracked by DataLad.",
                            "path": str(path),
                        }

                projects_module._project_manager = _DataladManager()
                current = projects_module.get_current_project()
            finally:
                projects_module._project_manager = original_manager

        self.assertTrue(current["datalad"]["enabled"])
        self.assertEqual(current["datalad"]["setup_intent"], "declined")
        self.assertFalse(current["datalad"]["ask_on_open"])

    def test_projects_get_current_project_uses_fast_datalad_status(self):
        """get_current_project must not run the slow per-subdataset annex scan.

        This is called on every page load and project switch; passing
        fast=True is what keeps loading a project with many nested
        subdatasets quick.
        """
        projects_module = importlib.import_module("src.web.blueprints.projects")

        with self.app.test_request_context("/projects"):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            original_manager = projects_module._project_manager
            calls = []

            class _DataladManager:
                def get_datalad_status(self, path, *, fast: bool = False):
                    calls.append(fast)
                    return {"enabled": False, "available": False, "can_save": False}

            try:
                projects_module._project_manager = _DataladManager()
                projects_module.get_current_project()
            finally:
                projects_module._project_manager = original_manager

        self.assertEqual(calls, [True])


    def test_projects_save_datalad_snapshot_route_returns_current_project(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")

        with self.app.test_request_context(
            "/api/projects/datalad/save",
            method="POST",
            json={"message": "Checkpoint metadata updates"},
        ):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            session["current_project_icon"] = "🧪"
            original_manager = projects_module._project_manager
            try:
                class _DataladManager:
                    def get_datalad_status(self, path, *, fast: bool = False):
                        return {
                            "enabled": True,
                            "available": True,
                            "can_save": True,
                            "message": "Current project is tracked by DataLad.",
                            "path": str(path),
                        }

                    def save_datalad_snapshot(self, path, *, message, allow_invalid=False):
                        return {
                            "success": True,
                            "message": f'Saved with message "{message}".',
                            "allow_invalid": allow_invalid,
                            "datalad": self.get_datalad_status(path),
                        }

                projects_module._project_manager = _DataladManager()
                response = projects_module.save_datalad_snapshot()
            finally:
                projects_module._project_manager = original_manager

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertIs(body["allow_invalid"], False)
        self.assertEqual(body["current_project"]["path"], str(self.project_root))

    def test_projects_save_route_passes_allow_invalid_to_the_backend(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")
        seen = {}

        class _Manager:
            def get_datalad_status(self, path, *, fast: bool = False):
                return {"enabled": True, "available": True, "can_save": True, "path": str(path), "message": ""}

            def save_datalad_snapshot(self, path, *, message, allow_invalid=False):
                seen["allow_invalid"] = allow_invalid
                return {"success": True, "message": "ok"}

        with self.app.test_request_context(
            "/api/projects/datalad/save", method="POST", json={"allow_invalid": True}
        ):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            original_manager = projects_module._project_manager
            try:
                projects_module._project_manager = _Manager()
                projects_module.save_datalad_snapshot()
            finally:
                projects_module._project_manager = original_manager

        self.assertIs(seen["allow_invalid"], True)

    def test_projects_enable_datalad_route_returns_current_project(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")

        with self.app.test_request_context(
            "/api/projects/datalad/enable",
            method="POST",
            json={
                "message": "Enable DataLad for PRISM project",
                "confirmed": True,
            },
        ):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            session["current_project_icon"] = "🧪"
            original_manager = projects_module._project_manager
            try:
                class _DataladManager:
                    def get_datalad_status(self, path, *, fast: bool = False):
                        return {
                            "enabled": True,
                            "available": True,
                            "can_save": True,
                            "message": "Current project is tracked by DataLad.",
                            "path": str(path),
                        }

                    def enable_datalad_for_project(self, path, *, message):
                        return {
                            "success": True,
                            "message": f'Enabled with message "{message}".',
                            "datalad": self.get_datalad_status(path),
                        }

                projects_module._project_manager = _DataladManager()
                response = projects_module.enable_datalad_for_project()
            finally:
                projects_module._project_manager = original_manager

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["current_project"]["path"], str(self.project_root))

    def test_projects_enable_datalad_route_requires_confirmation(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")

        with self.app.test_request_context(
            "/api/projects/datalad/enable",
            method="POST",
            json={"message": "Enable DataLad for PRISM project"},
        ):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            session["current_project_icon"] = "🧪"
            response = projects_module.enable_datalad_for_project()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 400)
        self.assertFalse(body["success"])
        self.assertIn("explicit confirmation", body["error"])

    def test_projects_set_current_project_autosaves_previous_datalad_dataset_on_switch(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")

        with self.app.test_request_context("/api/projects/current", method="POST"):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            session["current_project_icon"] = "🧪"
            original_manager = projects_module._project_manager
            original_activate = projects_module.activate_project_session
            try:
                autosave_calls = []
                activated_paths = []

                class _DataladManager:
                    def autosave_datalad_snapshot(self, path, *, reason):
                        autosave_calls.append((path, reason))
                        return {"success": True, "attempted": True, "message": "ok"}

                projects_module._project_manager = _DataladManager()
                projects_module.activate_project_session = lambda path: activated_paths.append(path)

                autosave_result = projects_module.set_current_project(
                    str(self.project_root_alt),
                    "Alt Dataset",
                )
            finally:
                projects_module._project_manager = original_manager
                projects_module.activate_project_session = original_activate

        self.assertEqual(
            autosave_calls,
            [(str(self.project_root), f"project_switch next_project={self.project_root_alt}")],
        )
        self.assertEqual(autosave_result["success"], True)
        self.assertEqual(activated_paths, [str(self.project_root_alt)])

    def test_projects_set_current_project_skips_autosave_when_project_unchanged(self):
        projects_module = importlib.import_module("src.web.blueprints.projects")

        with self.app.test_request_context("/api/projects/current", method="POST"):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "demo_project"
            original_manager = projects_module._project_manager
            original_activate = projects_module.activate_project_session
            try:
                autosave_calls = []
                activated_paths = []

                class _DataladManager:
                    def autosave_datalad_snapshot(self, path, *, reason):
                        autosave_calls.append((path, reason))
                        return {"success": True, "attempted": True, "message": "ok"}

                projects_module._project_manager = _DataladManager()
                projects_module.activate_project_session = lambda path: activated_paths.append(path)

                projects_module.set_current_project(str(self.project_root), "demo_project")
            finally:
                projects_module._project_manager = original_manager
                projects_module.activate_project_session = original_activate

        self.assertEqual(autosave_calls, [])
        self.assertEqual(activated_paths, [str(self.project_root)])

    def test_project_state_flow_load_switch_create_mode_and_recent_reload(self):
        (self.project_root / "project.json").write_text(
            '{"name": "Primary Dataset"}',
            encoding="utf-8",
        )
        saved_last = []

        def get_current_project():
            return {
                "path": session.get("current_project_path", ""),
                "name": session.get("current_project_name", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            session["current_project_path"] = path or ""
            session["current_project_name"] = name or ""

        def save_last_project(path: str | None, name: str | None):
            saved_last.append((path, name))

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root)},
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )
        self.assertEqual(response.get_json()["current"]["name"], "Primary Dataset")

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root_alt), "name": "stale"},
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )
        self.assertEqual(
            response.get_json()["current"]["path"], str(self.project_root_alt)
        )
        self.assertEqual(response.get_json()["current"]["name"], "Alt Dataset")

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": ""},
        ):
            session["current_project_path"] = str(self.project_root_alt)
            session["current_project_name"] = "Alt Dataset"
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )
        self.assertEqual(response.get_json()["current"], {"path": "", "name": ""})
        self.assertEqual(saved_last[-1], (None, None))

        recent_payload = [
            {"name": "Alt Dataset", "path": str(self.project_root_alt)},
            {"name": "Primary Dataset", "path": str(self.project_root)},
        ]
        with patch.object(
            self.module, "_save_recent_projects", return_value=recent_payload
        ) as mock_save:
            with self.app.test_request_context(
                "/api/projects/recent",
                method="POST",
                json={"projects": recent_payload},
            ):
                response = self.handle_set_recent_projects()
        self.assertTrue(response.get_json()["success"])
        self.assertEqual(response.get_json()["projects"], recent_payload)
        mock_save.assert_called_once_with(recent_payload)

        with patch.object(
            self.module, "_load_recent_projects", return_value=recent_payload
        ) as mock_load:
            with self.app.test_request_context(
                "/api/projects/recent",
                method="GET",
            ):
                response = self.handle_get_recent_projects()
        self.assertTrue(response.get_json()["success"])
        self.assertEqual(response.get_json()["projects"], recent_payload)
        mock_load.assert_called_once()

    def test_set_current_clear_closes_project_session(self):
        captured: dict[str, str | None] = {}
        closed_reasons: list[str] = []
        autosaved: list[tuple[str | None, str]] = []

        def get_current_project():
            return {
                "path": session.get("current_project_path", ""),
                "name": session.get("current_project_name", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        def close_project_session(*, reason: str = "session_closed"):
            closed_reasons.append(reason)

        def autosave_current_project(path: str | None, *, reason: str):
            autosaved.append((path, reason))

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": ""},
        ):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "Demo"
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
                close_project_session=close_project_session,
                autosave_current_project=autosave_current_project,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["current"], {"path": "", "name": ""})
        self.assertEqual(captured.get("last_path"), None)
        self.assertEqual(captured.get("last_name"), None)
        self.assertEqual(autosaved, [(str(self.project_root), "project_cleared")])
        self.assertEqual(closed_reasons, ["project_cleared"])

    def test_set_current_clear_includes_autosave_failure_payload(self):
        captured: dict[str, str | None] = {}

        def get_current_project():
            return {
                "path": session.get("current_project_path", ""),
                "name": session.get("current_project_name", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        def autosave_current_project(path: str | None, *, reason: str):
            return {
                "success": False,
                "attempted": True,
                "skipped": False,
                "reason": reason,
                "path": str(path or ""),
                "error": "DataLad auto-save failed.",
                "message": "DataLad auto-save failed.",
            }

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": ""},
        ):
            session["current_project_path"] = str(self.project_root)
            session["current_project_name"] = "Demo"
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
                autosave_current_project=autosave_current_project,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["current"], {"path": "", "name": ""})
        self.assertIn("autosave_previous", body)
        self.assertFalse(body["autosave_previous"]["success"])
        self.assertTrue(body["autosave_previous"]["attempted"])
        self.assertEqual(body["autosave_previous"]["reason"], "project_cleared")

    def test_set_current_switch_includes_autosave_previous_payload(self):
        captured: dict[str, str | None] = {}

        def get_current_project():
            return {
                "path": captured.get("path", ""),
                "name": captured.get("name", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name
            return {
                "success": False,
                "attempted": True,
                "skipped": False,
                "reason": "project_switch",
                "path": str(self.project_root),
                "error": "DataLad auto-save failed.",
                "message": "DataLad auto-save failed.",
            }

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={"path": str(self.project_root_alt), "name": "Alt Dataset"},
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["current"]["path"], str(self.project_root_alt))
        self.assertIn("autosave_previous", body)
        self.assertFalse(body["autosave_previous"]["success"])
        self.assertTrue(body["autosave_previous"]["attempted"])

    def test_set_current_respects_valid_icon_override(self):
        requested_icon = "🧠"
        captured = {}

        def get_current_project():
            return {
                "path": captured.get("path", ""),
                "name": captured.get("name", ""),
                "icon": captured.get("icon", ""),
            }

        def set_current_project(path: str, name: str | None = None):
            captured["path"] = path
            captured["name"] = name

        def save_last_project(path: str | None, name: str | None):
            captured["last_path"] = path
            captured["last_name"] = name

        with self.app.test_request_context(
            "/api/projects/current",
            method="POST",
            json={
                "path": str(self.project_root),
                "name": "Icon Override",
                "icon": requested_icon,
            },
        ):
            response = self.handle_set_current(
                get_current_project=get_current_project,
                set_current_project=set_current_project,
                save_last_project=save_last_project,
            )

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(body["current"]["icon"], requested_icon)

        project_payload = json.loads(
            (self.project_root / "project.json").read_text(encoding="utf-8")
        )
        self.assertEqual(project_payload.get("icon"), requested_icon)

    def test_recruitment_location_search_returns_normalized_results(self):
        mocked_payload = {
            "results": [
                {
                    "name": "Graz",
                    "admin1": "Styria",
                    "country": "Austria",
                    "latitude": 47.0707,
                    "longitude": 15.4395,
                    "timezone": "Europe/Vienna",
                }
            ]
        }

        with patch.object(self.module.requests, "get") as mock_get:
            mock_get.return_value.json.return_value = mocked_payload
            mock_get.return_value.raise_for_status.return_value = None

            with self.app.test_request_context(
                "/api/projects/recruitment-location-search?q=graz",
                method="GET",
            ):
                response = self.handle_recruitment_location_search()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(len(body["results"]), 1)
        self.assertEqual(body["results"][0]["display_name"], "Graz, Styria, Austria")

    def test_recruitment_location_search_handles_provider_error(self):
        with patch.object(self.module.requests, "get") as mock_get:
            mock_get.side_effect = self.module.requests.RequestException(
                "provider down"
            )

            with self.app.test_request_context(
                "/api/projects/recruitment-location-search?q=graz",
                method="GET",
            ):
                response = self.handle_recruitment_location_search()

        status_code = response[1] if isinstance(response, tuple) else 200
        resp_obj = response[0] if isinstance(response, tuple) else response
        body = resp_obj.get_json()

        self.assertEqual(status_code, 502)
        self.assertFalse(body["success"])
        self.assertIn("provider down", body["error"])


if __name__ == "__main__":
    unittest.main()


def test_project_names_that_break_folders_are_refused(tmp_path):
    from src.project_manager import ProjectManager

    for name in ("CON", "nul", "x\n"):
        result = ProjectManager().create_project(str(tmp_path / name), {"name": name})
        assert not result["success"], repr(name)
        assert list(tmp_path.iterdir()) == []  # not exists(): "nul" always does on Windows


def test_the_create_route_refuses_a_relative_location():
    """A relative path would be created wherever Studio happens to run."""
    handlers = importlib.import_module("src.web.blueprints.projects_lifecycle_handlers")
    manager = _ProjectManagerStub()
    app = Flask(__name__)

    with app.test_request_context(json={"path": "relative/x", "name": "x"}):
        response, status = handlers.handle_create_project(manager, lambda *a: None, lambda *a: None)

    assert status == 400 and "full path" in response.get_json()["error"] and not manager.create_calls


def test_the_create_route_expands_the_home_folder():
    handlers = importlib.import_module("src.web.blueprints.projects_lifecycle_handlers")
    manager = _ProjectManagerStub()
    app = Flask(__name__)
    app.secret_key = "t"

    with app.test_request_context(json={"path": "~/demo", "name": "demo"}):
        handlers.handle_create_project(manager, lambda *a: None, lambda *a: None)

    assert [path for path, _config in manager.create_calls] == [str(Path.home() / "demo")]
