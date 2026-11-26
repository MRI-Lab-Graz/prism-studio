"""Review findings on the LimeSurvey restoring."""

import json
import zipfile

import pandas as pd

from src.limesurvey_codes import original_answer_code
from src.participants_levels import limesurvey_template_levels
from src.web.blueprints.conversion_participants_mapping import (
    _resolve_additional_preview_columns,
)
from test_participants_lsa_names import MAPPING, _convert as _convert_lsa, _lsa


def test_a_numeric_scale_does_not_accept_a_made_up_export_code():
    # "1" is taken by "-1", so the export numbers "1" as "11": a typo must not pass
    levels = dict.fromkeys(["-2", "-1", "0", "1", "2"], "")
    assert original_answer_code("11", levels) is None
    assert original_answer_code("1", levels) == "1"


def test_declared_limesurvey_data_never_labels_numeric_or_empty_columns(tmp_path):
    df = pd.DataFrame({"education_level": ["1", "2"], "handedness": [None, None]})
    assert limesurvey_template_levels(tmp_path / "a.csv", df=df, declared=True) == {}


def test_bare_project_levels_do_not_block_restoring(tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    (project / "participants.json").write_text(
        json.dumps({"gender": {"Levels": {"man": "man", "nonry": "nonry"}}})
    )
    source = tmp_path / "a.csv"
    source.write_text("token,gender\n01,nonry\n02,man\n")
    df = pd.DataFrame({"gender": ["nonry", "man"]})
    levels = limesurvey_template_levels(source, project, df=df, declared=True)
    assert "nonbinary" in levels["gender"]


def test_studio_preview_finds_a_saved_short_name(tmp_path):
    (tmp_path / "participants_mapping.json").write_text(
        json.dumps(
            {"mappings": {"edu": {"source_column": "educationlevel", "standard_variable": "edu"}}}
        )
    )
    df = pd.DataFrame(columns=["token", "education_level"])
    assert _resolve_additional_preview_columns(
        df, tmp_path, set(), "", limesurvey=True
    ) == ["education_level"]


def test_project_template_names_are_the_same_in_cli_auto_mapping(tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    (project / "participants.json").write_text(
        json.dumps({"stress_group": {"Description": "Stress group"}})
    )
    header, _ = _convert_lsa(_lsa(tmp_path / "a.lsa", ("stressgroup",)), project)
    assert header == ["participant_id", "stress_group"]


def test_a_saved_short_id_name_still_works(tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    mapping = json.loads(json.dumps(MAPPING))
    mapping["mappings"]["participant_id"]["source_column"] = "myid"
    (project / "participants.json").write_text(
        json.dumps({"my_id": {"Description": "Own ID"}})
    )
    (project / "participants_mapping.json").write_text(json.dumps(mapping))
    header, _ = _convert_lsa(
        _lsa(tmp_path / "a.lsa", ("myid", "educationlevel")), project
    )
    assert header == ["participant_id", "education_level"]


def test_an_archive_with_entity_tricks_is_not_expanded(tmp_path):
    source = tmp_path / "a.lsa"
    with zipfile.ZipFile(source, "w") as z:
        z.writestr(
            "s.lss",
            '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "">]><document><questions><rows>'
            "<row><qid>1</qid><gid>1</gid><parent_qid>0</parent_qid><type>L</type>"
            "<title>gender</title></row></rows></questions><answers><rows><row><qid>1</qid>"
            "<code>man</code><answer>Man&a;</answer><language>en</language></row>"
            "</rows></answers></document>",
        )
    assert limesurvey_template_levels(source) == {}
