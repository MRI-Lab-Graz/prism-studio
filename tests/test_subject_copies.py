"""Subjects whose participants row and survey answers copy another subject's, only the ID changed."""

from pathlib import Path

from src.subject_copies import find_subject_copies

ITEMS = [f"Q{i}" for i in range(1, 13)]
ANSWERS = [1, 2, 3, 1, 2, 3, 1, 2, 3, 1, 2, 3]
DEMO = {"age": "23", "sex": "f", "education": "BA", "handedness": "r"}


def _project(tmp_path: Path, subjects: dict, demo_columns=("age", "sex", "education", "handedness")) -> Path:
    """subjects: {sub: (demographics dict, survey answers, session)}"""
    rows = ["participant_id\t" + "\t".join(demo_columns)]
    for sub, (demo, answers, session) in subjects.items():
        rows.append(f"{sub}\t" + "\t".join(str(demo.get(c, "n/a")) for c in demo_columns))
        folder = tmp_path / sub / (f"ses-{session}" if session else "") / "survey"
        folder.mkdir(parents=True)
        stem = f"{sub}_ses-{session}_task-pss" if session else f"{sub}_task-pss"
        header = "\t".join(ITEMS[: len(answers)])
        (folder / f"{stem}_survey.tsv").write_text(header + "\n" + "\t".join(map(str, answers)) + "\n")
    (tmp_path / "participants.tsv").write_text("\n".join(rows) + "\n")
    return tmp_path


def _pairs(tmp_path, subjects, **kw):
    return find_subject_copies(_project(tmp_path, subjects, **kw))["pairs"]


def test_only_the_id_changed_is_found_across_participants_and_survey(tmp_path):
    [pair] = _pairs(tmp_path, {"sub-x": (DEMO, ANSWERS, "1"), "sub-y": (DEMO, ANSWERS, "1")})
    message = pair.pop("message")
    assert pair == {"subject": "sub-y", "same_as": "sub-x", "similarity": 1.0, "shared": 16,
                    "compared": ["participants", "ses-1_task-pss"]}
    assert message.startswith("sub-y copies sub-x: 100% of 16 shared answers agree (participants, ses-1_task-pss).")


def test_demographics_and_a_short_survey_count_together_towards_the_minimum(tmp_path):
    # 6 survey answers + 4 demographic fields: neither alone reaches 10 shared answers
    pairs = _pairs(tmp_path, {"sub-x": (DEMO, ANSWERS[:6], None), "sub-y": (DEMO, ANSWERS[:6], None)})
    assert [(p["subject"], p["shared"]) for p in pairs] == [("sub-y", 10)]


def test_a_near_copy_is_reported_with_its_similarity(tmp_path):
    changed = ANSWERS[:-1] + [9]
    pairs = _pairs(tmp_path, {"sub-x": (DEMO, ANSWERS, "1"), "sub-y": (DEMO, changed, "1")})
    assert [(p["same_as"], p["similarity"]) for p in pairs] == [("sub-x", 0.94)]


def test_different_people_are_not_reported(tmp_path):
    other = {"age": "31", "sex": "m", "education": "MA", "handedness": "l"}
    assert _pairs(tmp_path, {"sub-x": (DEMO, ANSWERS, "1"), "sub-y": (other, [3, 1, 2] * 4, "1")}) == []


def test_one_subject_with_the_same_answers_in_two_sessions_is_not_a_copy(tmp_path):
    root = _project(tmp_path, {"sub-x": (DEMO, ANSWERS, "1")})
    twin = root / "sub-x" / "ses-2" / "survey"
    twin.mkdir(parents=True)
    (twin / "sub-x_ses-2_task-pss_survey.tsv").write_text("\t".join(ITEMS) + "\n" + "\t".join(map(str, ANSWERS)) + "\n")
    assert find_subject_copies(root)["pairs"] == []


def test_sessions_are_compared_only_with_the_same_session(tmp_path):
    root = _project(tmp_path, {"sub-x": (DEMO, ANSWERS, "1"), "sub-y": ({}, ANSWERS, "2")}, demo_columns=())
    assert find_subject_copies(root)["pairs"] == []


def test_a_project_without_data_has_no_copies(tmp_path):
    assert find_subject_copies(tmp_path) == {"subjects": 0, "pairs": []}
