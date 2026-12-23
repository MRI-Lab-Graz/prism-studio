"""--where <column>=<value>: select subjects by any participants.tsv column."""

from pathlib import Path

import pytest

from src.participant_filter import select_subjects
from src.recipes_surveys import compute_survey_recipes

PARTICIPANTS = (
    "participant_id\tcohort\tsite\n"
    "sub-001\t2026\tgraz\n"
    "sub-002\t2026\tvienna\n"
    "sub-158\t2027\tgraz\n"
)


def _project(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "project"
    recipe_dir = tmp_path / "recipes"
    recipe_dir.mkdir()
    (recipe_dir / "recipe-test.json").write_text(
        '{"Kind": "survey", "RecipeVersion": "1.0", "Survey": {"TaskName": "test"},'
        ' "Scores": [{"Name": "Total", "Method": "sum", "Items": ["Q1"]}]}',
        encoding="utf-8",
    )
    (root).mkdir()
    (root / "participants.tsv").write_text(PARTICIPANTS, encoding="utf-8")
    for sub, ses in (("sub-001", "ses-1"), ("sub-002", "ses-1"), ("sub-158", "ses-1")):
        d = root / sub / ses / "survey"
        d.mkdir(parents=True)
        (d / f"{sub}_{ses}_task-test_survey.tsv").write_text("Q1\n5\n", encoding="utf-8")
    return root, recipe_dir


def test_no_terms_selects_everyone(tmp_path: Path) -> None:
    root, _ = _project(tmp_path)
    assert select_subjects(root, None) is None
    assert select_subjects(root, []) is None


def test_single_term(tmp_path: Path) -> None:
    root, _ = _project(tmp_path)
    assert select_subjects(root, ["cohort=2026"]) == {"sub-001", "sub-002"}


def test_values_are_or_terms_are_and(tmp_path: Path) -> None:
    root, _ = _project(tmp_path)
    assert select_subjects(root, ["cohort=2026,2027"]) == {"sub-001", "sub-002", "sub-158"}
    assert select_subjects(root, ["cohort=2026,2027", "site=graz"]) == {"sub-001", "sub-158"}


def test_values_are_exact_strings(tmp_path: Path) -> None:
    root, _ = _project(tmp_path)
    assert select_subjects(root, ["cohort=02026"]) == set()


def test_unknown_column_names_the_available_ones(tmp_path: Path) -> None:
    root, _ = _project(tmp_path)
    with pytest.raises(ValueError, match="no column 'year'.*cohort, site"):
        select_subjects(root, ["year=2026"])


def test_malformed_term(tmp_path: Path) -> None:
    root, _ = _project(tmp_path)
    with pytest.raises(ValueError, match="column=value"):
        select_subjects(root, ["cohort"])


def test_recipes_only_score_selected_subjects(tmp_path: Path) -> None:
    root, recipe_dir = _project(tmp_path)
    result = compute_survey_recipes(
        prism_root=root,
        repo_root=tmp_path,
        recipe_dir=recipe_dir,
        out_format="csv",
        where=["cohort=2027"],
    )
    text = "".join(
        p.read_text(encoding="utf-8")
        for p in Path(result.out_root).rglob("*.csv")
    )
    assert "sub-158" in text
    assert "sub-001" not in text and "sub-002" not in text


def test_recipes_where_without_match_is_an_error(tmp_path: Path) -> None:
    root, recipe_dir = _project(tmp_path)
    with pytest.raises(ValueError, match="cohort=1999"):
        compute_survey_recipes(
            prism_root=root,
            repo_root=tmp_path,
            recipe_dir=recipe_dir,
            out_format="csv",
            where=["cohort=1999"],
        )


APP_ROOT = Path(__file__).resolve().parents[1] / "app"

_OPTIONS = {
    "cohort": {"kind": "number", "values": ["2026", "2027"], "min": 2026, "max": 2027},
    "site": {"kind": "values", "values": ["graz", "vienna"], "labels": {}},
}


def test_cli_flag_is_repeatable_on_surveys_and_biometrics() -> None:
    import sys

    sys.path.insert(0, str(APP_ROOT))
    from src.cli.parser import build_prism_tools_parsers

    parser, _ = build_prism_tools_parsers(APP_ROOT.resolve())
    for kind in ("surveys", "biometrics"):
        args = parser.parse_args(
            ["recipes", kind, "--prism", "/x", "--where", "cohort=2026", "--where", "site=graz"]
        )
        assert args.where == ["cohort=2026", "site=graz"]
        assert parser.parse_args(["recipes", kind, "--prism", "/x"]).where is None


def test_cli_job_passes_where_to_the_core(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(APP_ROOT))
    from src.cli.commands.recipes import run_recipes_job

    root, recipe_dir = _project(tmp_path)
    result = run_recipes_job(
        prism_root=root,
        repo_root=tmp_path,
        recipe_dir=str(recipe_dir),
        recipe_filter=None,
        sessions_filter=None,
        where=["cohort=2027"],
        out_format="csv",
        modality="survey",
        lang="en",
        layout="long",
    )
    text = "".join(p.read_text(encoding="utf-8") for p in Path(result.out_root).rglob("*.csv"))
    assert "sub-158" in text and "sub-001" not in text


def test_where_options_lists_columns_with_their_values(tmp_path: Path) -> None:
    from src.participant_filter import where_options

    root, _ = _project(tmp_path)
    assert where_options(root) == _OPTIONS


def test_where_options_without_participants_is_empty(tmp_path: Path) -> None:
    from src.participant_filter import where_options

    assert where_options(tmp_path) == {}


def test_cli_and_studio_offer_the_same_where_options(tmp_path: Path, capsys) -> None:
    """THE RULE: `recipes where-options` decides; the Studio route returns the same JSON."""
    import importlib
    import json

    from flask import Flask

    import src.cli.commands.recipes as commands
    from src.cli.parser import build_prism_tools_parsers

    root, _ = _project(tmp_path)
    parser, _ = build_prism_tools_parsers(Path(__file__).resolve().parents[1])
    commands.cmd_recipes_where_options(parser.parse_args(["recipes", "where-options", "--prism", str(root)]))
    cli = json.loads(capsys.readouterr().out)

    handlers = importlib.import_module("src.web.blueprints.tools_pages_handlers")
    app = Flask(__name__, root_path=str(Path(__file__).resolve().parents[1] / "app"))
    with app.app_context():
        response, status = handlers.handle_api_recipes_where_options(str(root))
    assert status == 200
    assert cli == response.get_json() == {"options": _OPTIONS}


def test_boilerplate_run_writes_the_text_without_a_warning(tmp_path: Path, capsys) -> None:
    """`recipes surveys --boilerplate` once also called a function that does not exist and always warned."""
    from types import SimpleNamespace

    from src.cli.commands.recipes import cmd_recipes_surveys

    root, recipe_dir = _project(tmp_path)
    cmd_recipes_surveys(SimpleNamespace(
        prism=str(root), repo=str(tmp_path), recipes=str(recipe_dir), survey=None, sessions=None,
        format="csv", lang="en", layout="long", anonymized=False, mask_questions=False,
        id_length=8, random_ids=False, boilerplate=True, where=["cohort=2026"],
    ))
    out = capsys.readouterr().out
    assert "Could not generate methods boilerplate" not in out
    assert list(root.rglob("methods_boilerplate.md"))


def _measured(tmp_path: Path) -> Path:
    (tmp_path / "participants.tsv").write_text(
        "participant_id\tage\tgroup\n"
        "sub-01\t9\t1\nsub-02\t20\t2\nsub-03\t31\t3\nsub-04\tn/a\t1\nsub-05\t\t2\n",
        encoding="utf-8",
    )
    (tmp_path / "participants.json").write_text(
        '{"age": {"Units": "years"}, "group": {"Levels": {"1": "control", "2": "ballet", "3": "contemporary"}}}',
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.parametrize(
    "terms,expected",
    [
        (["age<20"], {"sub-01"}),
        (["age<=20"], {"sub-01", "sub-02"}),
        (["age>20"], {"sub-03"}),
        (["age>=20"], {"sub-02", "sub-03"}),
        (["age>=10", "age<=31"], {"sub-02", "sub-03"}),
        (["age > 8.5", "group=2,3"], {"sub-02", "sub-03"}),
    ],
)
def test_comparisons_compare_numbers_and_never_match_missing(tmp_path: Path, terms, expected) -> None:
    assert select_subjects(_measured(tmp_path), terms) == expected


@pytest.mark.parametrize("term,message", [
    ("group<3", "not a number column"),
    ("age<young", "needs one number"),
    ("age<1,2", "needs one number"),
    ("age<", "column=value"),
])
def test_a_comparison_that_means_nothing_is_an_error(tmp_path: Path, term, message) -> None:
    with pytest.raises(ValueError, match=message):
        select_subjects(_measured(tmp_path), [term])


def test_where_options_tell_numbers_from_coded_groups(tmp_path: Path) -> None:
    from src.participant_filter import where_options

    options = where_options(_measured(tmp_path))

    assert options["age"] == {"kind": "number", "values": ["9", "20", "31", "n/a"], "min": 9, "max": 31}
    assert options["group"] == {
        "kind": "values", "values": ["1", "2", "3"],
        "labels": {"1": "control", "2": "ballet", "3": "contemporary"},
    }


def test_a_hopelessly_nested_participants_json_is_ignored(tmp_path: Path) -> None:
    from src.participant_filter import where_options

    root = _measured(tmp_path)
    (root / "participants.json").write_text("[" * 100000, encoding="utf-8")

    assert where_options(root)["group"]["kind"] == "number"  # no Levels known, so the codes are plain numbers


def test_a_broken_recipe_stops_the_scoring_instead_of_being_left_out(tmp_path: Path) -> None:
    root, recipe_dir = _project(tmp_path)
    (recipe_dir / "recipe-broken.json").write_text("{ not json", encoding="utf-8")

    with pytest.raises(ValueError, match="recipe-broken.json"):
        compute_survey_recipes(prism_root=root, repo_root=tmp_path, recipe_dir=recipe_dir)


def test_an_infinite_value_counts_as_missing(tmp_path: Path) -> None:
    from src.recipes_formula_engine import _parse_numeric_cell

    assert [_parse_numeric_cell(v) for v in ("inf", "-inf", "1e999", "2")] == [None, None, None, 2.0]
