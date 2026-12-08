"""A CSV/Excel table has no LimeSurvey token: its responses are recognised by their answers."""

from src.converters.survey import convert_survey_file_to_prism_dataset
from tests.lsa_fixtures import make_library

HEADER = "participant_id,MTESTSQ001,MTESTSQ002,MTESTSQ003\n"
ROWS = ["a,1,2,3", "b,4,5,1"]


def _csv(tmp_path, rows, name="in.csv"):
    path = tmp_path / name
    path.write_text(HEADER + "\n".join(rows) + "\n")
    return path


def _convert(tmp_path, rows, **kwargs):
    return convert_survey_file_to_prism_dataset(
        input_path=_csv(tmp_path, rows),
        library_dir=(tmp_path / "lib") if (tmp_path / "lib").exists() else make_library(tmp_path),
        output_root=tmp_path / "out",
        id_column="participant_id",
        **kwargs,
    )


def test_the_same_table_imported_twice_is_skipped_the_second_time(tmp_path):
    _convert(tmp_path, ROWS)
    marked = list((tmp_path / "out").glob("sub-*/ses-*/survey/*_survey.tsv"))
    for p in marked:
        p.write_text("SENTINEL")

    result = _convert(tmp_path, ROWS, skip_existing=True)

    assert all(p.read_text() == "SENTINEL" for p in marked)
    assert result.existing_summary["already_imported"] == 2
    assert result.existing_summary["new"] == 0


def test_the_same_answers_under_another_id_are_reported_as_a_suspected_copy(tmp_path):
    _convert(tmp_path, ROWS)

    result = _convert(tmp_path, ["c,1,2,3", "d,5,5,5"], skip_existing=True)

    assert result.existing_summary["new"] == 2  # still imported: coincidence is possible
    assert result.existing_summary["suspected_copies"] == [
        {"subject": "sub-c", "session": "ses-1", "same_as": "sub-a", "same_as_session": "ses-1", "similarity": 1.0}
    ]
    assert any("same answers" in w for w in result.conversion_warnings)
