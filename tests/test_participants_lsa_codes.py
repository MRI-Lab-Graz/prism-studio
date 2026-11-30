"""LimeSurvey answer codes are 5 characters: export shortens them, import restores them."""

import argparse
import json
import zipfile


from src.limesurvey_codes import ls_answer_codes, original_answer_code
from src.neurobagel import augment_neurobagel_data
from src.participants_converter import load_participant_source
from src.participants_levels import add_template_levels, limesurvey_template_levels

GENDER = ["man", "woman", "nonbinary", "trans_man", "trans_woman", "other", "n/a"]
IN_LIMESURVEY = ["man", "woman", "nonry", "traan", "tran1", "other", "na"]


LABELS = ["Mann", "Frau", "Nicht-binär / Genderqueer", "Trans Mann", "Trans Frau", "Andere", "Keine Angabe"]


def _lsa(path, genders=IN_LIMESURVEY, labels=LABELS):
    """An archive as LimeSurvey writes it for the exported template (German)."""
    head = '<?xml version="1.0" encoding="UTF-8"?><document>'
    rows = "".join(
        f"<row><token><![CDATA[{i:02d}]]></token><gender><![CDATA[{g}]]></gender></row>"
        for i, g in enumerate(genders, 1)
    )
    answers = "".join(
        f"<row><qid>1</qid><code>{c}</code><answer>{t}</answer><language>de</language></row>"
        for c, t in zip(IN_LIMESURVEY, labels)
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "survey_1.lss",
            head + "<questions><rows><row><qid>1</qid><gid>1</gid><parent_qid>0</parent_qid>"
            "<type>L</type><title>gender</title><question>Geschlecht</question>"
            "<language>de</language></row></rows></questions>"
            f"<answers><rows>{answers}</rows></answers></document>",
        )
        z.writestr(
            "survey_1_responses.lsr",
            head + "<LimeSurveyDocType>Responses</LimeSurveyDocType><DBVersion>636</DBVersion>"
            "<languages><language>de</language></languages><responses>"
            "<fields><fieldname>token</fieldname><fieldname>gender</fieldname></fields>"
            f"<rows>{rows}</rows></responses></document>",
        )
    return path


MAPPING = {
    "version": "1.0",
    "mappings": {
        "participant_id": {"source_column": "token", "standard_variable": "participant_id"},
        "gender": {"source_column": "gender", "standard_variable": "gender"},
    },
}


def test_every_gender_code_round_trips():
    codes = ls_answer_codes(GENDER)
    assert list(codes.values()) == IN_LIMESURVEY  # unchanged: surveys already exported
    levels = dict.fromkeys(GENDER, "")
    assert [original_answer_code(v, levels) for v in IN_LIMESURVEY] == GENDER


def test_loader_restores_template_codes_and_says_so(tmp_path):
    df, warnings = load_participant_source(_lsa(tmp_path / "a.lsa"))
    assert list(df["gender"]) == GENDER
    assert any("trans_woman" in w for w in warnings)


def test_an_own_coding_is_left_alone(tmp_path):
    source = _lsa(tmp_path / "a.lsa", ["na"], ["a", "b", "c", "d", "e", "f", "Namibian"])
    df, _ = load_participant_source(source)
    assert list(df["gender"]) == ["na"]
    assert limesurvey_template_levels(source) == {}


def test_all_template_options_are_listed_with_labels(tmp_path):
    source = _lsa(tmp_path / "a.lsa", ["woman"])
    schema = {"gender": {"Levels": {"woman": "woman"}}}
    add_template_levels(schema, limesurvey_template_levels(source))
    assert list(schema["gender"]["Levels"]) == GENDER
    assert schema["gender"]["Levels"]["trans_woman"] == "Transgender woman"


def test_cli_and_studio_write_the_same_values_and_levels(tmp_path):
    from src.cli.commands.participants import cmd_participants_convert
    from src.web.blueprints.conversion_participants_convert import (
        _write_participants_outputs,
    )
    from src.web.blueprints.conversion_participants_io import (
        _read_participants_input_table,
    )

    source = _lsa(tmp_path / "a.lsa")
    cli = tmp_path / "cli"
    cli.mkdir()
    cmd_participants_convert(
        argparse.Namespace(
            mode="file",
            input=str(source),
            project=str(cli),
            id_column="token",
            separator="auto",
            sheet=0,
            force=False,
            json=False,
        )
    )
    studio_df = _read_participants_input_table(
        input_path=source, suffix=".lsa", sheet_arg=0, separator_option="auto"
    )
    assert list(studio_df["gender"]) == GENDER

    studio = tmp_path / "studio"
    studio.mkdir()
    assert [l.split("\t")[1] for l in (cli / "participants.tsv").read_text().splitlines()[1:]] == GENDER
    _write_participants_outputs(
        mapping=MAPPING,
        neurobagel_schema={},
        participants_tsv=studio / "participants.tsv",
        participants_json=studio / "participants.json",
        project_root=studio,
        input_path=source,
        converter_separator="auto",
        sheet_arg=0,
        existing_files=[],
        log_msg=lambda *_: None,
    )
    read = lambda root: json.loads((root / "participants.json").read_text())
    assert read(cli)["gender"]["Levels"] == read(studio)["gender"]["Levels"]
    assert list(read(cli)["gender"]["Levels"]) == GENDER


def test_neurobagel_has_other_for_sex_and_gender_is_not_sex():
    out = augment_neurobagel_data({"properties": {"sex": {}, "gender": {}}})
    columns = out["properties"]
    assert columns["sex"]["levels"]["O"]["uri"] == "snomed:32570681000036106"
    assert columns["gender"].get("standardized_variable") != "biological_sex"


def test_cli_imports_the_columns_studio_imports(tmp_path):
    """LimeSurvey names the column "educationlevel"; the CLI had its own list and dropped it."""
    from src.cli.commands.participants import cmd_participants_convert

    source = tmp_path / "a.csv"
    source.write_text("token,educationlevel,nativelanguage,ADS01\n01,6,de,1\n")
    cmd_participants_convert(
        argparse.Namespace(
            mode="file",
            input=str(source),
            project=str(tmp_path / "p"),
            id_column="token",
            separator="auto",
            sheet=0,
            force=False,
            json=False,
        )
    )
    header = (tmp_path / "p" / "participants.tsv").read_text().splitlines()[0]
    assert header.split("\t") == ["participant_id", "educationlevel", "nativelanguage"]
