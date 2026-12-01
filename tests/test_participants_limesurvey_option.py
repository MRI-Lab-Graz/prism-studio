"""--limesurvey: a CSV/Excel file exported by LimeSurvey is treated like a .lsa."""

import argparse
import json
from pathlib import Path

import pandas as pd
import pytest

from src.cli.commands.participants import cmd_participants_convert
from src.cli.parser import build_prism_tools_parsers
from src.web.blueprints.conversion_participants_convert import (
    _write_participants_outputs,
)
from src.web.blueprints.conversion_participants_io import (
    _read_participants_input_table,
)

APP = Path(__file__).resolve().parents[1] / "app"
ROWS = [["01", "nonry", "2", "x"], ["02", "tran1", "na", "R"]]
COLUMNS = ["token", "gender", "educationlevel", "handedness"]


def _source(path):
    frame = pd.DataFrame(ROWS, columns=COLUMNS)
    if path.suffix == ".xlsx":
        frame.to_excel(path, index=False)
    else:
        frame.to_csv(path, index=False)
    return path


def _convert(source, project, **options):
    cmd_participants_convert(
        argparse.Namespace(
            mode="file",
            input=str(source),
            project=str(project),
            id_column="token",
            separator="auto",
            sheet=0,
            force=False,
            json=False,
            **options,
        )
    )
    table = [
        line.split("\t")
        for line in (project / "participants.tsv").read_text().splitlines()
    ]
    return table, json.loads((project / "participants.json").read_text())


@pytest.mark.parametrize("suffix", [".csv", ".xlsx"])
def test_option_restores_names_codes_and_options(tmp_path, suffix):
    table, sidecar = _convert(
        _source(tmp_path / f"a{suffix}"), tmp_path / "p", limesurvey=True
    )
    columns = dict(zip(table[0], zip(*table[1:])))
    assert columns["gender"] == ("nonbinary", "trans_woman")
    assert columns["education_level"] == ("2", "n/a")
    # "x" is no template code, so handedness is not given the template's options
    assert columns["handedness"] == ("x", "R")
    assert "A" not in sidecar["handedness"].get("Levels", {})
    assert "trans_man" in sidecar["gender"]["Levels"]
    assert sidecar["education_level"]["Term"] == "prism:education-level"


def test_a_column_with_an_own_value_is_not_recoded(tmp_path):
    source = tmp_path / "a.csv"
    source.write_text("token,gender\n01,tran1\n02,mine\n")
    table, _ = _convert(source, tmp_path / "p", limesurvey=True)
    assert [row[1] for row in table[1:]] == ["tran1", "mine"]


def test_without_the_option_a_csv_stays_as_it_is(tmp_path):
    table, _ = _convert(_source(tmp_path / "a.csv"), tmp_path / "p")
    columns = dict(zip(table[0], zip(*table[1:])))
    assert columns["gender"] == ("nonry", "tran1")
    assert "educationlevel" in columns


def test_studio_reads_the_same_table(tmp_path):
    df = _read_participants_input_table(
        input_path=_source(tmp_path / "a.csv"),
        suffix=".csv",
        sheet_arg=0,
        separator_option="auto",
        limesurvey=True,
    )
    assert list(df["gender"]) == ["nonbinary", "trans_woman"]
    assert "education_level" in df.columns


@pytest.mark.parametrize("command", ["preview", "convert", "merge", "detect-id"])
def test_every_file_command_has_the_flag(command):
    parser, _ = build_prism_tools_parsers(APP)
    args = parser.parse_args(
        ["participants", command, "--input", "a.csv", "--limesurvey"]
        + (["--project", "p"] if command == "merge" else [])
    )
    assert args.limesurvey is True


def test_cli_and_studio_write_the_same_files(tmp_path):
    source = _source(tmp_path / "a.csv")
    cli_table, cli = _convert(source, tmp_path / "cli", limesurvey=True)
    studio = tmp_path / "studio"
    studio.mkdir()
    columns = ["gender", "education_level", "handedness"]
    mappings = {c: {"source_column": c, "standard_variable": c} for c in columns}
    mappings["participant_id"] = {"source_column": "token", "standard_variable": "participant_id"}
    _write_participants_outputs(
        project_root=studio,
        input_path=source,
        mapping={"version": "1.0", "mappings": mappings},
        converter_separator="auto",
        sheet_arg=0,
        participants_tsv=studio / "participants.tsv",
        participants_json=studio / "participants.json",
        neurobagel_schema={},
        existing_files=[],
        log_msg=lambda *_: None,
        limesurvey=True,
    )
    written = (studio / "participants.tsv").read_text().splitlines()
    assert sorted(zip(*[line.split("\t") for line in written])) == sorted(zip(*cli_table))
    sidecar = json.loads((studio / "participants.json").read_text())
    for column in columns:
        for key in ("Levels", "Term"):
            assert sidecar[column].get(key) == cli[column].get(key)


def test_studio_offers_the_option_and_sends_it():
    html = (APP / "templates" / "converter_participants.html").read_text(encoding="utf-8")
    script = (APP / "static" / "js" / "modules" / "converter" / "participants.js").read_text(encoding="utf-8")
    assert 'id="participantsLimesurvey"' in html
    assert script.count("appendLimesurveyFlag(formData)") >= 3  # import, detect-id, definition
