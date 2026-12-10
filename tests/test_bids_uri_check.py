"""A `bids::` value in any table must point to something in the dataset."""

import pytest

from src.runner import validate_dataset


def _dataset(tmp_path, table="sub-01/ses-1/survey/sub-01_ses-1_task-interview_survey.tsv", value=""):
    (tmp_path / "dataset_description.json").write_text('{"Name": "x", "BIDSVersion": "1.9.0"}')
    path = tmp_path / table
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"q01\ttranscript\n3\t{value}\n", encoding="utf-8")
    return str(tmp_path)


def _uri_issues(root):
    issues, _ = validate_dataset(root, run_bids=False)
    return [i for i in issues if "referenced file(s) not found" in i[1]]


def test_missing_target_is_one_warning(tmp_path):
    root = _dataset(tmp_path, value="bids::sourcedata/interviews/sub-01.txt")
    (issue,) = _uri_issues(root)
    assert issue[0] == "WARNING"
    assert "sub-01_ses-1_task-interview_survey.tsv" in issue[1]
    assert "bids::sourcedata/interviews/sub-01.txt" in issue[1]


def test_existing_target_is_silent(tmp_path):
    root = _dataset(tmp_path, value="bids::sourcedata/sub-01.txt")
    (tmp_path / "sourcedata").mkdir()
    (tmp_path / "sourcedata" / "sub-01.txt").write_text("hello")
    assert _uri_issues(root) == []


def test_annexed_file_without_content_counts_as_present(tmp_path):
    root = _dataset(tmp_path, value="bids::sourcedata/sub-01.wav")
    (tmp_path / "sourcedata").mkdir()
    try:
        (tmp_path / "sourcedata" / "sub-01.wav").symlink_to("../.git/annex/objects/not-fetched")
    except OSError:
        pytest.skip("no symlink permission (Windows without Developer Mode)")
    assert _uri_issues(root) == []


def test_root_tables_are_checked_too(tmp_path):
    root = _dataset(tmp_path, table="participants.tsv", value="bids::sourcedata/gone.pdf")
    assert len(_uri_issues(root)) == 1


def test_path_outside_the_dataset_is_never_accepted(tmp_path):
    inside = tmp_path / "proj"
    inside.mkdir()
    (tmp_path / "secret.txt").write_text("x")
    root = _dataset(inside, value="bids::../secret.txt")
    assert len(_uri_issues(root)) == 1


def test_tables_in_sourcedata_are_not_checked(tmp_path):
    root = _dataset(tmp_path, table="sourcedata/raw.tsv", value="bids::nowhere.txt")
    assert _uri_issues(root) == []


@pytest.mark.parametrize("answer", ['"I left', '"two\nlines"'])
def test_quotes_in_a_free_text_answer_do_not_hide_references(tmp_path, answer):
    root = _dataset(tmp_path, value="bids::sourcedata/a.txt")
    table = tmp_path / "sub-01/ses-1/survey/sub-01_ses-1_task-interview_survey.tsv"
    table.write_text(f'q01\ttranscript\n{answer}\tbids::sourcedata/a.txt\n3\t"bids::sourcedata/b.txt"\n', encoding="utf-8")
    (issue,) = _uri_issues(root)
    assert "bids::sourcedata/a.txt, bids::sourcedata/b.txt" in issue[1]
