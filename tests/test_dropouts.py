"""Declared dropouts (the Missing Files table) silence "missing data" warnings."""

import json

from src.runner import validate_dataset

FOUR = ["ses-1", "ses-2", "ses-3", "ses-4"]


def _findings(tmp_path, subjects, rows, sessions_declared=None):
    """subjects: {"sub-01": ["ses-1", ...]} or {"sub-01": ["survey", ...]} without sessions."""
    for subject, entries in subjects.items():
        for entry in entries:
            session, modality = (
                (entry, "survey") if entry.startswith("ses-") else (None, entry)
            )
            folder = (
                tmp_path / subject / session / modality
                if session
                else tmp_path / subject / modality
            )
            folder.mkdir(parents=True, exist_ok=True)
            stem = "_".join(p for p in (subject, session, f"task-{modality}") if p)
            (folder / f"{stem}_{modality}.tsv").write_text("a\n1\n")
    project = {"MissingData": {"MissingFiles": rows}}
    if sessions_declared:
        project["Sessions"] = [{"id": s, "tasks": []} for s in sessions_declared]
    (tmp_path / "project.json").write_text(json.dumps(project))
    (tmp_path / "dataset_description.json").write_text(
        json.dumps({"Name": "t", "BIDSVersion": "1.10.1"})
    )
    issues, _ = validate_dataset(str(tmp_path), run_bids=False, run_prism=True)
    return [
        " | ".join(str(p) for p in i[1:])
        for i in issues
        if str(i[1]).startswith(
            (
                "Session ",
                "Missing survey data",
                "Missing biometrics",
                "Missing task",
                "PRISM60",
            )
        )
    ]


def test_dropout_is_not_expected_from_that_session_on(tmp_path):
    found = _findings(
        tmp_path,
        {"sub-01": FOUR, "sub-02": FOUR[:2], "sub-03": FOUR[:3], "sub-04": FOUR},
        "sub-02 | ses-3 | | participant_withdrew",
    )
    assert not [f for f in found if "sub-02" in f]
    assert any("ses-4 missing" in f and "sub-03" in f for f in found)


def test_other_reasons_silence_only_their_session(tmp_path):
    found = _findings(
        tmp_path,
        {"sub-01": FOUR, "sub-02": ["ses-1"], "sub-03": FOUR},
        "sub-02 | ses-2 | | scanner_defect",
    )
    assert [f for f in found if "sub-02" in f and "ses-3" in f]
    assert not [f for f in found if "ses-2" in f]


def test_data_after_the_withdrawal_is_reported(tmp_path):
    found = _findings(
        tmp_path,
        {"sub-01": FOUR, "sub-02": ["ses-1", "ses-4"]},
        "sub-02 | ses-3 | | participant_withdrew",
    )
    assert any("PRISM604" in f and "sub-02" in f and "ses-4" in f for f in found)


def test_excluded_data_may_stay(tmp_path):
    found = _findings(
        tmp_path,
        {"sub-01": FOUR, "sub-02": FOUR},
        "sub-02 | ses-3 | | excluded_quality",
    )
    assert found == []


def test_names_without_a_declared_order_are_not_guessed(tmp_path):
    names = ["ses-pre", "ses-post", "ses-followup"]
    found = _findings(
        tmp_path,
        {"sub-01": names, "sub-02": ["ses-pre"], "sub-03": names},
        "sub-02 | ses-post | | participant_withdrew",
    )
    assert any("PRISM605" in f for f in found)
    assert any("ses-followup" in f and "sub-02" in f for f in found)
    assert not [f for f in found if "ses-post missing" in f]


def test_declared_sessions_give_the_order(tmp_path):
    names = ["ses-pre", "ses-post", "ses-followup"]
    found = _findings(
        tmp_path,
        {"sub-01": names, "sub-02": ["ses-pre"], "sub-03": names},
        "sub-02 | ses-post | | participant_withdrew",
        sessions_declared=names,
    )
    assert not [f for f in found if "sub-02" in f or "PRISM60" in f]


def test_without_sessions_withdrawal_and_modality_rows_silence_missing_data(tmp_path):
    found = _findings(
        tmp_path,
        {
            "sub-01": ["survey", "biometrics"],
            "sub-02": ["survey"],
            "sub-03": ["survey"],
            "sub-04": ["survey"],
        },
        "sub-02 | | | participant_withdrew\nsub-03 | | biometrics | equipment_failure",
    )
    assert not [f for f in found if "sub-02" in f or "sub-03" in f]
    assert any("Missing biometrics" in f and "sub-04" in f for f in found)


def test_a_stray_session_does_not_break_the_declared_order(tmp_path):
    names = ["ses-pre", "ses-post", "ses-followup"]
    found = _findings(
        tmp_path,
        {"sub-01": names, "sub-02": ["ses-pre"], "sub-03": [*names, "ses-boseline"]},
        "sub-02 | ses-post | | participant_withdrew",
        sessions_declared=names,
    )
    assert not [f for f in found if "PRISM605" in f]
    assert not [
        f for f in found if ("ses-post" in f or "ses-followup" in f) and "sub-02" in f
    ]


def test_a_modality_row_silences_its_tasks_when_other_files_of_it_exist(tmp_path):
    second = tmp_path / "sub-01" / "survey"
    second.mkdir(parents=True)
    (second / "sub-01_task-other_survey.tsv").write_text("a\n1\n")
    found = _findings(
        tmp_path,
        {"sub-01": ["survey"], "sub-02": ["survey"]},
        "sub-02 | | survey | equipment_failure",
    )
    assert not [f for f in found if "sub-02" in f]
