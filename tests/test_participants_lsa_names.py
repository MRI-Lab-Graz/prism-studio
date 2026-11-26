"""LimeSurvey shortens question codes; a .lsa import gives template columns their names back."""

import argparse
import json
import zipfile

from src.cli.commands.participants import cmd_participants_convert
from src.participants_converter import load_participant_source
from src.web.blueprints.conversion_participants_convert import (
    _write_participants_outputs,
)

NAMES = ("educationlevel", "countryofresi54", "ownquestion")


def _lsa(path, names=NAMES):
    """LimeSurvey drops "_" from question codes and hashes long ones."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "survey_1_responses.lsr",
            "<document><LimeSurveyDocType>Responses</LimeSurveyDocType><responses><fields>"
            "<fieldname>token</fieldname>"
            + "".join(f"<fieldname>{n}</fieldname>" for n in names)
            + "</fields><rows><row><token>01</token>"
            + "".join(f"<{n}>x</{n}>" for n in names)
            + "</row></rows></responses></document>",
        )
    return path


def _convert(source, project):
    cmd_participants_convert(
        argparse.Namespace(
            mode="file",
            input=str(source),
            project=str(project),
            id_column="token",
            separator="auto",
            sheet=0,
            force=True,
            json=False,
        )
    )
    header = (project / "participants.tsv").read_text().splitlines()[0].split("\t")
    return header, json.loads((project / "participants.json").read_text())


def test_limesurvey_names_get_their_template_names_back(tmp_path):
    df, warnings = load_participant_source(_lsa(tmp_path / "a.lsa"))
    assert list(df.columns) == [
        "token",
        "education_level",
        "country_of_residence",
        "ownquestion",
    ]
    assert any("educationlevel → education_level" in w for w in warnings)


def test_cli_and_studio_write_the_term_of_template_columns(tmp_path):
    source = _lsa(tmp_path / "a.lsa")
    header, cli = _convert(source, tmp_path / "cli")
    assert "education_level" in header
    assert cli["education_level"]["Term"] == "prism:education-level"
    assert "Term" not in cli["participant_id"]

    studio = tmp_path / "studio"
    studio.mkdir()
    _write_participants_outputs(
        project_root=studio,
        input_path=source,
        mapping=json.loads(json.dumps(MAPPING)),
        converter_separator="auto",
        sheet_arg=0,
        participants_tsv=studio / "participants.tsv",
        participants_json=studio / "participants.json",
        neurobagel_schema={},
        existing_files=[],
        log_msg=lambda *_: None,
    )
    sidecar = json.loads((studio / "participants.json").read_text())
    assert sidecar["education_level"]["Term"] == "prism:education-level"


MAPPING = {
    "version": "1.0",
    "mappings": {
        "participant_id": {"source_column": "token", "standard_variable": "participant_id"},
        # a name saved before the columns were renamed
        "education_level": {"source_column": "educationlevel", "standard_variable": "education_level"},
    },
}


def test_a_saved_mapping_may_still_use_the_limesurvey_name(tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    (project / "participants_mapping.json").write_text(json.dumps(MAPPING))
    header, _ = _convert(_lsa(tmp_path / "a.lsa"), project)
    assert header == ["participant_id", "education_level"]
