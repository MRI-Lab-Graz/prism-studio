from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

from flask import Flask

from src import recipe_builder as rb


def _build_app_and_handlers():
    app_root = Path(__file__).resolve().parents[1] / "app"
    if str(app_root) not in sys.path:
        sys.path.insert(0, str(app_root))

    handlers = importlib.import_module(
        "src.web.blueprints.tools_recipe_builder_handlers"
    )
    app = Flask(__name__, root_path=str(app_root))
    return app, handlers


def _import_recipe_modules():
    app_root = Path(__file__).resolve().parents[1] / "app"
    src_root = app_root / "src"
    if str(src_root) not in sys.path:
        sys.path.insert(0, str(src_root))

    recipe_validation = importlib.import_module("recipe_validation")
    recipes_surveys = importlib.import_module("recipes_surveys")
    return recipe_validation, recipes_surveys


def _write_recipe_builder_template(
    dataset_path: Path, task_name: str, modality: str = "survey"
) -> Path:
    library_dir = dataset_path / "code" / "library" / modality
    library_dir.mkdir(parents=True, exist_ok=True)
    template_filename = (
        f"survey-{task_name}.json"
        if modality == "survey"
        else f"biometrics-{task_name}.json"
    )
    template_path = library_dir / template_filename
    study_payload = (
        {"TaskName": task_name}
        if modality == "survey"
        else {"BiometricName": task_name}
    )
    template_path.write_text(
        json.dumps({"Study": study_payload}),
        encoding="utf-8",
    )
    return template_path


def test_recipe_builder_items_include_item_descriptions(tmp_path):
    app, handlers = _build_app_and_handlers()

    library_dir = tmp_path / "code" / "library" / "survey"
    library_dir.mkdir(parents=True)
    template_path = library_dir / "survey-ads.json"
    template_path.write_text(
        json.dumps(
            {
                "Technical": {"Language": "en"},
                "Study": {"Name": "ADS"},
                "Questions": {
                    "ADS01": {
                        "Description": {
                            "en": "I felt sad.",
                            "de": "Ich war traurig.",
                        },
                        "Reversed": True,
                        "MinValue": 0,
                        "MaxValue": 3,
                    },
                    "ADS02": {
                        "Description": "I had trouble sleeping.",
                        "Levels": {
                            "0": {"en": "Never"},
                            "1": {"en": "Sometimes"},
                            "2": {"en": "Often"},
                            "3": {"en": "Always"},
                        },
                    },
                    "ADS04": {
                        "Description": "Range is missing.",
                    },
                    "ADS03": {
                        "Description": "Excluded item.",
                        "_exclude": True,
                        "MinValue": 0,
                        "MaxValue": 3,
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    with app.test_request_context("/api/recipe-builder/items"):
        response, status_code = handlers.handle_api_recipe_builder_items(
            str(tmp_path), "ads"
        )

    assert status_code == 200
    data = response.get_json()
    assert data["items"] == ["ADS01", "ADS02", "ADS04"]
    assert data["item_descriptions"] == {
        "ADS01": "I felt sad.",
        "ADS02": "I had trouble sleeping.",
        "ADS04": "Range is missing.",
    }
    assert data["item_descriptions_i18n"] == {
        "ADS01": {
            "en": "I felt sad.",
            "de": "Ich war traurig.",
        },
        "ADS02": {
            "default": "I had trouble sleeping.",
        },
        "ADS04": {
            "default": "Range is missing.",
        },
    }
    assert data["item_description_languages"] == ["de", "en"]
    assert data["template_language"] == "en"
    assert data["template_reversed_items"] == ["ADS01"]
    assert data["items_missing_ranges"] == ["ADS04"]


def test_recipe_builder_save_rejects_invalid_recipe_method(tmp_path):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ads")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_total",
                "Method": "median",
                "Items": ["ADS01", "ADS02"],
            }
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 400
    data = response.get_json()
    assert data["error"] == "Recipe validation failed"
    assert any("Method must be one of" in err for err in data["validation_errors"])
    assert not (tmp_path / "code" / "recipes" / "survey" / "recipe-ads.json").exists()


def test_recipe_builder_save_accepts_versioned_scores_without_top_level_scores(
    tmp_path,
):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ads")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "VersionedScores": {
            "vas": [
                {
                    "Name": "ads_total_vas",
                    "Method": "mean",
                    "Items": ["ADS01", "ADS02"],
                }
            ]
        },
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 200
    data = response.get_json()
    assert data["saved"] is True

    saved_path = tmp_path / "code" / "recipes" / "survey" / "recipe-ads.json"
    assert saved_path.exists()
    assert json.loads(saved_path.read_text(encoding="utf-8")) == recipe


def test_recipe_builder_save_ignores_legacy_root_recipe_folder(tmp_path):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ads")

    legacy_path = tmp_path / "recipe" / "survey" / "recipe-ads.json"
    legacy_path.parent.mkdir(parents=True)
    legacy_path.write_text('{"location": "legacy-root"}', encoding="utf-8")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_total",
                "Method": "mean",
                "Items": ["ADS01", "ADS02"],
            }
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 200
    data = response.get_json()
    assert data["saved"] is True

    saved_path = tmp_path / "code" / "recipes" / "survey" / "recipe-ads.json"
    assert saved_path.exists()
    assert json.loads(saved_path.read_text(encoding="utf-8")) == recipe
    assert json.loads(legacy_path.read_text(encoding="utf-8")) == {
        "location": "legacy-root"
    }


def test_recipe_builder_save_rejects_task_missing_from_target_dataset(tmp_path):
    app, handlers = _build_app_and_handlers()

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "missing-task-zz9"},
        "Scores": [
            {
                "Name": "missing_task_total",
                "Method": "mean",
                "Items": ["ADS01", "ADS02"],
            }
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 400
    data = response.get_json()
    assert (
        data["error"]
        == "Survey template not found in the target project or official library"
    )
    assert not (
        tmp_path / "code" / "recipes" / "survey" / "recipe-missing-task-zz9.json"
    ).exists()


def test_recipe_builder_surveys_extracts_underscored_task_from_bids_filename(
    tmp_path,
):
    app, handlers = _build_app_and_handlers()

    library_dir = tmp_path / "code" / "library" / "survey"
    library_dir.mkdir(parents=True, exist_ok=True)
    (library_dir / "task-ads_form_survey.json").write_text(
        json.dumps({"Study": {"TaskName": "ads_form"}}),
        encoding="utf-8",
    )

    with app.test_request_context("/api/recipe-builder/surveys"):
        response, status_code = handlers.handle_api_recipe_builder_surveys(
            str(tmp_path),
            include_global=False,
            modality="survey",
        )

    assert status_code == 200
    data = response.get_json()
    assert data["modality"] == "survey"
    assert len(data["surveys"]) == 1
    assert data["surveys"][0]["task"] == "ads_form"


def test_recipe_builder_save_allows_underscored_task_name(tmp_path):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ads_form")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads_form"},
        "Scores": [
            {
                "Name": "ads_form_total",
                "Method": "mean",
                "Items": ["ADS01", "ADS02"],
            }
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 200
    data = response.get_json()
    assert data["saved"] is True

    saved_path = tmp_path / "code" / "recipes" / "survey" / "recipe-ads_form.json"
    assert saved_path.exists()
    assert json.loads(saved_path.read_text(encoding="utf-8")) == recipe


def test_recipe_builder_surveys_supports_biometrics_modality(tmp_path):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ukk", modality="biometrics")

    with app.test_request_context("/api/recipe-builder/surveys"):
        response, status_code = handlers.handle_api_recipe_builder_surveys(
            str(tmp_path),
            include_global=False,
            modality="biometrics",
        )

    assert status_code == 200
    data = response.get_json()
    assert data["modality"] == "biometrics"
    assert data["surveys"] == [
        {
            "task": "ukk",
            "label": "ukk",
            "file": "code/library/biometrics/biometrics-ukk.json",
            "source": "project",
        }
    ]


def test_recipe_builder_save_writes_biometrics_recipes_to_biometrics_folder(tmp_path):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ukk", modality="biometrics")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "biometrics",
        "Biometrics": {"BiometricName": "ukk"},
        "Scores": [
            {
                "Name": "ukk_total",
                "Method": "mean",
                "Items": ["distance", "time"],
            }
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "modality": "biometrics", "recipe": recipe}
        )

    assert status_code == 200
    data = response.get_json()
    assert data["saved"] is True

    saved_path = tmp_path / "code" / "recipes" / "biometrics" / "recipe-ukk.json"
    assert saved_path.exists()
    assert json.loads(saved_path.read_text(encoding="utf-8")) == recipe


def test_validate_recipe_accepts_versioned_scores_without_top_level_scores():
    recipe_validation, _ = _import_recipe_modules()

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "VersionedScores": {
            "vas": [
                {
                    "Name": "ads_total_vas",
                    "Method": "mean",
                    "Items": ["ADS01", "ADS02"],
                }
            ]
        },
    }

    assert recipe_validation.validate_recipe(recipe) == []


def test_unknown_score_method_does_not_fall_back_to_sum():
    _, recipes_surveys = _import_recipe_modules()

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_total",
                "Method": "median",
                "Items": ["ADS01", "ADS02", "ADS03"],
            }
        ],
    }

    header, out_rows = recipes_surveys._apply_survey_derivative_recipe_to_rows(
        recipe,
        [{"ADS01": "1", "ADS02": "2", "ADS03": "3"}],
    )

    assert header == ["ads_total"]
    assert out_rows == [{"ads_total": "n/a"}]


def test_min_valid_threshold_outputs_na_when_not_enough_items():
    _, recipes_surveys = _import_recipe_modules()

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_total",
                "Method": "sum",
                "Items": ["ADS01", "ADS02", "ADS03", "ADS04"],
                "MinValid": 3,
            }
        ],
    }

    header, out_rows = recipes_surveys._apply_survey_derivative_recipe_to_rows(
        recipe,
        [{"ADS01": "1", "ADS02": "2", "ADS03": "n/a", "ADS04": ""}],
    )

    assert header == ["ads_total"]
    assert out_rows == [{"ads_total": "n/a"}]


def test_min_valid_threshold_computes_when_enough_items():
    _, recipes_surveys = _import_recipe_modules()

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_mean",
                "Method": "mean",
                "Items": ["ADS01", "ADS02", "ADS03", "ADS04"],
                "MinValid": 2,
            }
        ],
    }

    header, out_rows = recipes_surveys._apply_survey_derivative_recipe_to_rows(
        recipe,
        [{"ADS01": "1", "ADS02": "3", "ADS03": "n/a", "ADS04": ""}],
    )

    assert header == ["ads_mean"]
    assert out_rows == [{"ads_mean": "2"}]


def test_validate_recipe_rejects_invalid_min_valid():
    recipe_validation, _ = _import_recipe_modules()

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_total",
                "Method": "sum",
                "Items": ["ADS01", "ADS02"],
                "MinValid": 3,
            }
        ],
    }

    errors = recipe_validation.validate_recipe(recipe)
    assert any("MinValid" in err for err in errors)


def test_recipe_builder_detects_ranges_from_contiguous_numeric_levels(tmp_path):
    app, handlers = _build_app_and_handlers()

    template_path = tmp_path / "survey-bfi.json"
    template_path.write_text(
        json.dumps(
            {
                "Study": {"Name": "BFI"},
                "BFI01": {
                    "Levels": {
                        "0": {"en": "Strongly disagree"},
                        "1": {"en": "Disagree"},
                        "2": {"en": "Neither"},
                        "3": {"en": "Agree"},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    with app.app_context():
        assert rb.detect_scale_ranges(str(template_path), modality="survey") == {
            "": {"min": 0, "max": 3}
        }
        assert rb.extract_item_ranges_from_template(
            str(template_path),
            modality="survey",
        ) == {
            "BFI01": {"": {"min": 0, "max": 3}}
        }


def test_recipe_builder_load_rejects_task_with_path_separators(tmp_path):
    """`load` must validate `task` the same way `save` already does.

    `save` restricts task names to [a-zA-Z0-9_-] (tools_recipe_builder_handlers
    .py's handle_api_recipe_builder_save) before it ever touches disk; `load`
    built its candidate paths from the raw, unsanitized `task` instead. In
    practice `f"recipe-{task}.json"` glues any leading "../" onto the
    "recipe-" prefix, producing a literal "recipe-.." directory that must
    physically exist for a real stat-based traversal to work -- so this
    isn't an arbitrary-file-read the way an unsanitized path normally would
    be. It's still inconsistent, unsanitized input reaching a filesystem
    path, so `load` should reject it exactly like `save` does rather than
    quietly return `{"recipe": None}` for a malformed task.
    """
    app, handlers = _build_app_and_handlers()

    with app.test_request_context("/api/recipe-builder/load"):
        response, status_code = handlers.handle_api_recipe_builder_load(
            dataset_path=str(tmp_path),
            task="../../etc/passwd",
        )

    assert status_code == 400
    data = response.get_json()
    assert "error" in data


def test_recipe_builder_save_surfaces_min_valid_warning(tmp_path):
    """A saved recipe with a risky sum-without-MinValid should still save,
    but the response should carry a warning so the author can see it."""
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "wb")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "wb"},
        "Scores": [
            {"Name": "wb_total", "Method": "sum", "Items": ["WB01", "WB02"], "Missing": "ignore"},
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 200
    data = response.get_json()
    assert data["saved"] is True
    assert len(data.get("warnings") or []) == 1
    assert "wb_total" in data["warnings"][0]


def test_recipe_builder_surveys_include_official_library_from_app_root(
    tmp_path, monkeypatch
):
    """The GUI resolves the official library from the Flask app root and must
    hand it to src.recipe_builder explicitly (the backend has no Flask)."""
    import src.config as config

    # isolate from the developer's own configured global library
    monkeypatch.setattr(config, "_get_user_app_settings_dir", lambda: tmp_path)
    _app, handlers = _build_app_and_handlers()
    app_root = tmp_path / "app"
    official_dir = app_root / "official" / "library" / "survey"
    official_dir.mkdir(parents=True)
    (official_dir / "survey-offtask.json").write_text(
        json.dumps({"Study": {"TaskName": "offtask"}}), encoding="utf-8"
    )
    project = tmp_path / "project"
    project.mkdir()

    app = Flask(__name__, root_path=str(app_root))
    with app.test_request_context("/api/recipe-builder/surveys"):
        response, status_code = handlers.handle_api_recipe_builder_surveys(
            str(project), include_global=True, modality="survey"
        )

    assert status_code == 200
    assert [s["task"] for s in response.get_json()["surveys"]] == ["offtask"]


def test_recipe_builder_global_root_prefers_configured_library(tmp_path, monkeypatch):
    import src.config as config

    app, handlers = _build_app_and_handlers()
    custom = tmp_path / "custom_library"
    (custom / "survey").mkdir(parents=True)
    monkeypatch.setattr(
        config,
        "load_app_settings",
        lambda app_root=None: config.AppSettings(
            global_template_library_path=str(custom)
        ),
    )

    with app.test_request_context():
        assert handlers._global_library_root() == custom.resolve()


def test_recipe_builder_save_keeps_score_label(tmp_path):
    app, handlers = _build_app_and_handlers()
    _write_recipe_builder_template(tmp_path, "ads")

    recipe = {
        "RecipeVersion": "1.0",
        "Kind": "survey",
        "Survey": {"TaskName": "ads"},
        "Scores": [
            {
                "Name": "ads_total",
                "Method": "mean",
                "Items": ["ADS01", "ADS02"],
                "Label": {"en": "Total", "de": "Summe"},
            }
        ],
    }

    with app.test_request_context("/api/recipe-builder/save"):
        response, status_code = handlers.handle_api_recipe_builder_save(
            {"dataset_path": str(tmp_path), "recipe": recipe}
        )

    assert status_code == 200
    saved_path = tmp_path / "code" / "recipes" / "survey" / "recipe-ads.json"
    saved = json.loads(saved_path.read_text(encoding="utf-8"))
    assert saved["Scores"][0]["Label"] == {"en": "Total", "de": "Summe"}
