from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.subject_code_rewriter import SubjectCodeRewriter


def test_subject_code_rewriter_rewrites_existing_names_and_json_links(tmp_path):
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-1293167" / "ses-01" / "func"
    fmap_dir = project_root / "sub-1293167" / "ses-01" / "fmap"
    func_dir.mkdir(parents=True)
    fmap_dir.mkdir(parents=True)

    bold_file = func_dir / "sub-1293167_ses-01_task-rest_bold.nii.gz"
    bold_file.write_bytes(b"nii")

    fmap_json = fmap_dir / "sub-1293167_ses-01_dir-ap_epi.json"
    fmap_json.write_text(
        json.dumps(
            {
                "IntendedFor": [
                    "sub-1293167/ses-01/func/sub-1293167_ses-01_task-rest_bold.nii.gz"
                ],
                "Description": "link to sub-1293167",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    participants_tsv = project_root / "participants.tsv"
    participants_tsv.write_text(
        "participant_id\tage\nsub-1293167\t30\n", encoding="utf-8"
    )

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(mode="last3")

    assert preview["mapping"]["sub-1293167"] == "sub-167"
    assert preview["directory_rename_count"] >= 1
    assert preview["file_rename_count"] >= 2
    assert preview["text_update_count"] >= 2
    assert not preview["conflicts"]

    result = rewriter.apply(mode="last3")
    assert result["directory_rename_count"] >= 1
    assert result["file_rename_count"] >= 2

    assert not (project_root / "sub-1293167").exists()
    assert (project_root / "sub-167" / "ses-01" / "func").exists()
    assert (
        project_root
        / "sub-167"
        / "ses-01"
        / "func"
        / "sub-167_ses-01_task-rest_bold.nii.gz"
    ).exists()
    assert (
        project_root
        / "sub-167"
        / "ses-01"
        / "fmap"
        / "sub-167_ses-01_dir-ap_epi.json"
    ).exists()

    rewritten_json = (
        project_root
        / "sub-167"
        / "ses-01"
        / "fmap"
        / "sub-167_ses-01_dir-ap_epi.json"
    ).read_text(encoding="utf-8")
    assert "sub-167/ses-01/func/sub-167_ses-01_task-rest_bold.nii.gz" in rewritten_json
    assert "sub-1293167" not in rewritten_json

    rewritten_participants = participants_tsv.read_text(encoding="utf-8")
    assert "sub-167" in rewritten_participants
    assert "sub-1293167" not in rewritten_participants


def test_subject_code_rewriter_explicit_mapping_survives_example_subject_already_renamed(
    tmp_path,
):
    """Regression guard: when a multi-subject batch runs each subject as its
    own subprocess (one DataLad run per subject), the example subject used
    to derive the rule may already have been renamed away by an earlier
    subject's subprocess by the time a later subject's subprocess starts.
    Re-deriving the rule from a literal example_subject string would then
    fail with 'example subject was not found'. explicit_mapping must bypass
    that re-derivation entirely."""
    project_root = tmp_path / "project"
    (project_root / "sub-134003").mkdir(parents=True)
    (project_root / "sub-134004" / "ses-01").mkdir(parents=True)
    (
        project_root
        / "sub-134004"
        / "ses-01"
        / "sub-134004_ses-01_task-rest_bold.nii.gz"
    ).write_bytes(b"nii")

    # Simulate sub-134003 having already been renamed to sub-003 by an
    # earlier subprocess in the same batch.
    (project_root / "sub-134003").rename(project_root / "sub-003")

    rewriter = SubjectCodeRewriter(project_root)

    # Re-deriving via the literal (now-stale) example subject fails, exactly
    # like the bug report.
    with pytest.raises(ValueError, match="example subject ID was not found"):
        rewriter.apply(
            mode="example_keep",
            example_subject="sub-134003",
            keep_fragment="003",
            subjects=["sub-134004"],
        )

    # The pre-resolved mapping (computed once, before any subject in the
    # batch was renamed) must apply cleanly regardless.
    result = rewriter.apply(
        mode="example_keep",
        subjects=["sub-134004"],
        explicit_mapping={"sub-134004": "sub-004"},
    )

    assert result["directory_rename_count"] >= 1
    assert (project_root / "sub-004" / "ses-01").exists()
    assert not (project_root / "sub-134004").exists()


def test_subject_code_rewriter_detects_collisions(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-1293167").mkdir(parents=True)
    (project_root / "sub-999167").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(mode="last3")

    assert preview["mapping"]["sub-1293167"] == "sub-167"
    assert preview["mapping"]["sub-999167"] == "sub-167"
    assert preview["conflicts"]
    assert "sub-1293167" in preview["subject_token_sources"]
    assert "sub-999167" in preview["subject_token_sources"]
    assert preview["subject_token_sources"]["sub-1293167"]
    assert preview["subject_token_sources"]["sub-999167"]

    with pytest.raises(ValueError):
        rewriter.apply(mode="last3")


def test_subject_code_rewriter_allows_many_to_one_when_paths_are_unique(tmp_path):
    project_root = tmp_path / "project"
    first_func = project_root / "sub-1293167" / "ses-01" / "func"
    second_func = project_root / "sub-999167" / "ses-02" / "func"
    first_func.mkdir(parents=True)
    second_func.mkdir(parents=True)

    (first_func / "sub-1293167_ses-01_task-rest_bold.json").write_text(
        "{}", encoding="utf-8"
    )
    (second_func / "sub-999167_ses-02_task-rest_bold.json").write_text(
        "{}", encoding="utf-8"
    )

    participants_tsv = project_root / "participants.tsv"
    participants_tsv.write_text(
        "participant_id\tage\nsub-1293167\t30\nsub-999167\t31\n",
        encoding="utf-8",
    )

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(mode="last3", allow_many_to_one=True)

    assert preview["mapping"]["sub-1293167"] == "sub-167"
    assert preview["mapping"]["sub-999167"] == "sub-167"
    assert preview["allow_many_to_one"] is True
    assert preview["conflicts"] == []

    result = rewriter.apply(mode="last3", allow_many_to_one=True)
    assert result["mapping_count"] == 2
    assert (
        project_root
        / "sub-167"
        / "ses-01"
        / "func"
        / "sub-167_ses-01_task-rest_bold.json"
    ).exists()
    assert (
        project_root
        / "sub-167"
        / "ses-02"
        / "func"
        / "sub-167_ses-02_task-rest_bold.json"
    ).exists()
    assert not (project_root / "sub-1293167").exists()
    assert not (project_root / "sub-999167").exists()

    rewritten_participants = participants_tsv.read_text(encoding="utf-8")
    assert "sub-167" in rewritten_participants
    assert "sub-1293167" not in rewritten_participants
    assert "sub-999167" not in rewritten_participants


def test_subject_code_rewriter_many_to_one_blocks_file_path_collisions(tmp_path):
    project_root = tmp_path / "project"
    first_func = project_root / "sub-1293167" / "ses-01" / "func"
    second_func = project_root / "sub-999167" / "ses-01" / "func"
    first_func.mkdir(parents=True)
    second_func.mkdir(parents=True)

    (first_func / "sub-1293167_ses-01_task-rest_bold.json").write_text(
        "{}", encoding="utf-8"
    )
    (second_func / "sub-999167_ses-01_task-rest_bold.json").write_text(
        "{}", encoding="utf-8"
    )

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(mode="last3", allow_many_to_one=True)

    assert any(
        "Final file path collision after harmonization" in message
        for message in preview["conflicts"]
    )

    with pytest.raises(ValueError, match="Final file path collision after harmonization"):
        rewriter.apply(mode="last3", allow_many_to_one=True)


def test_subject_code_rewriter_noop_when_no_rewrite_needed(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-167" / "ses-01" / "func").mkdir(parents=True)
    (project_root / "sub-167" / "ses-01" / "func" / "sub-167_ses-01_task-rest_bold.json").write_text(
        "{}", encoding="utf-8"
    )

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(mode="last3")

    assert preview["mapping_count"] == 0
    assert preview["directory_rename_count"] == 0
    assert preview["file_rename_count"] == 0
    assert preview["text_update_count"] == 0
    assert preview["conflicts"] == []


def test_subject_code_rewriter_example_keep_preview_and_apply(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-1291003" / "ses-01" / "func").mkdir(parents=True)
    (project_root / "sub-7777002" / "ses-01" / "func").mkdir(parents=True)

    file_one = (
        project_root
        / "sub-1291003"
        / "ses-01"
        / "func"
        / "sub-1291003_ses-01_task-rest_bold.json"
    )
    file_one.write_text('{"participant_id": "sub-1291003"}', encoding="utf-8")

    file_two = (
        project_root
        / "sub-7777002"
        / "ses-01"
        / "func"
        / "sub-7777002_ses-01_task-rest_bold.json"
    )
    file_two.write_text('{"participant_id": "sub-7777002"}', encoding="utf-8")

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-1291003",
        keep_fragment="003",
    )

    assert preview["mode"] == "example_keep"
    assert preview["rule"]["strategy"] == "suffix"
    assert preview["mapping"]["sub-1291003"] == "sub-003"
    assert preview["mapping"]["sub-7777002"] == "sub-002"

    result = rewriter.apply(
        mode="example_keep",
        example_subject="sub-1291003",
        keep_fragment="003",
    )
    assert result["mapping_count"] == 2
    assert (project_root / "sub-003").exists()
    assert (project_root / "sub-002").exists()


def test_subject_code_rewriter_example_keep_rejects_ambiguous_example(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-103103" / "ses-01" / "func").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)

    with pytest.raises(ValueError, match="Pattern is not unique"):
        rewriter.preview(
            mode="example_keep",
            example_subject="sub-103103",
            keep_fragment="103",
        )


def test_subject_code_rewriter_list_root_subject_ids_only(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-101").mkdir(parents=True)
    (project_root / "sub-202").mkdir(parents=True)
    (project_root / "sourcedata").mkdir(parents=True)
    (project_root / "sourcedata" / "sub-999").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    assert rewriter.list_root_subject_ids() == ["sub-101", "sub-202"]


def test_subject_code_rewriter_preview_cap_results_controls_truncation(tmp_path):
    """Regression guard: the [:200] cap exists for UI display only. A
    multi-subject batch (each subject run as its own subprocess) uses the
    *complete* text_update_files/file_renames/directory_renames lists to
    decide which files need a DataLad unlock before that subject's run —
    capping them silently dropped subjects past entry #200, leaving their
    annexed text files locked and the wrapped command crashing with
    PermissionError."""
    project_root = tmp_path / "project"
    subject_count = 205
    for index in range(subject_count):
        subject_id = f"sub-{900000 + index}"
        scans_dir = project_root / subject_id / "ses-1"
        scans_dir.mkdir(parents=True)
        (scans_dir / f"{subject_id}_ses-1_scans.tsv").write_text(
            f"filename\n{subject_id}_ses-1_task-rest_bold.nii.gz\n"
        )

    rewriter = SubjectCodeRewriter(project_root)

    capped = rewriter.preview(mode="last3")
    assert len(capped["text_update_files"]) == 200
    assert capped["text_update_count"] == subject_count  # the count itself was never capped

    uncapped = rewriter.preview(mode="last3", cap_results=False)
    assert len(uncapped["text_update_files"]) == subject_count
    assert len(uncapped["file_renames"]) >= subject_count
    assert len(uncapped["directory_renames"]) == subject_count


def test_subject_code_rewriter_case_only_rename_is_not_a_conflict(tmp_path):
    """Regression guard: on case-insensitive filesystems (macOS/Windows),
    Path.exists() returns True for a target directory that only differs in
    case from the source, since they're the same directory on disk. A pure
    case-change subject rename (sub-ABC -> sub-abc) must not be misreported
    as a collision, and with allow_many_to_one=True must not be routed into
    _merge_directories against itself."""
    project_root = tmp_path / "project"
    func_dir = project_root / "sub-ABC" / "ses-01" / "func"
    func_dir.mkdir(parents=True)
    (func_dir / "sub-ABC_ses-01_task-rest_bold.json").write_text(
        "{}", encoding="utf-8"
    )

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        explicit_mapping={"sub-ABC": "sub-abc"},
        allow_many_to_one=True,
    )

    assert preview["conflicts"] == []

    result = rewriter.apply(
        explicit_mapping={"sub-ABC": "sub-abc"},
        allow_many_to_one=True,
    )

    assert result["mapping_count"] == 1
    assert (
        project_root / "sub-abc" / "ses-01" / "func" / "sub-abc_ses-01_task-rest_bold.json"
    ).exists()


def test_subject_code_rewriter_example_keep_slice_anchors_on_text_not_position(
    tmp_path,
):
    """Regression guard: the 'slice' strategy (kept fragment is in the
    middle of the example ID) must anchor on the literal prefix/suffix text
    surrounding the kept fragment, not on fixed character positions derived
    from the example's length. Otherwise subject IDs that are shorter or
    longer than the example resolve to the wrong substring or fail outright."""
    project_root = tmp_path / "project"
    (project_root / "sub-AB1234XY" / "ses-01" / "func").mkdir(parents=True)
    (project_root / "sub-AB12XY" / "ses-01" / "func").mkdir(parents=True)
    (project_root / "sub-AB123456XY" / "ses-01" / "func").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-AB1234XY",
        keep_fragment="1234",
    )

    assert preview["rule"]["strategy"] == "slice"
    assert preview["mapping"]["sub-AB1234XY"] == "sub-1234"
    # Shorter ID: anchors "AB"/"XY" still strip correctly even though the
    # positional start/end from the example would have been wrong.
    assert preview["mapping"]["sub-AB12XY"] == "sub-12"
    # Longer ID: same anchors, longer kept middle fragment.
    assert preview["mapping"]["sub-AB123456XY"] == "sub-123456"
    assert preview["conflicts"] == []

    result = rewriter.apply(
        mode="example_keep",
        example_subject="sub-AB1234XY",
        keep_fragment="1234",
    )
    assert result["mapping_count"] == 3
    assert (project_root / "sub-1234").exists()
    assert (project_root / "sub-12").exists()
    assert (project_root / "sub-123456").exists()


def test_subject_code_rewriter_example_keep_add_only_prepend(tmp_path):
    """Reverse direction of stripping: no keep_fragment, just prepend text
    to every existing subject ID (e.g. sub-001 -> sub-DEMO001)."""
    project_root = tmp_path / "project"
    (project_root / "sub-001" / "ses-01" / "func").mkdir(parents=True)
    (project_root / "sub-002" / "ses-01" / "func").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-001",
        add_text="DEMO",
        add_position="prepend",
    )

    assert preview["mapping"]["sub-001"] == "sub-DEMO001"
    assert preview["mapping"]["sub-002"] == "sub-DEMO002"

    result = rewriter.apply(
        mode="example_keep",
        example_subject="sub-001",
        add_text="DEMO",
        add_position="prepend",
    )
    assert result["mapping_count"] == 2
    assert (project_root / "sub-DEMO001").exists()
    assert (project_root / "sub-DEMO002").exists()


def test_subject_code_rewriter_example_keep_add_only_append(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-001").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-001",
        add_text="PILOT",
        add_position="append",
    )

    assert preview["mapping"]["sub-001"] == "sub-001PILOT"


def test_subject_code_rewriter_example_keep_strip_and_add_combined(tmp_path):
    """Strip and add can be combined in one pass: keep '003' from
    sub-1291003, then prepend 'DEMO' -> sub-DEMO003."""
    project_root = tmp_path / "project"
    (project_root / "sub-1291003").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-1291003",
        keep_fragment="003",
        add_text="DEMO",
        add_position="prepend",
    )

    assert preview["mapping"]["sub-1291003"] == "sub-DEMO003"


def test_subject_code_rewriter_example_keep_requires_keep_or_add(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-001").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    with pytest.raises(ValueError, match="part to keep and/or a part to add"):
        rewriter.preview(mode="example_keep", example_subject="sub-001")


def test_subject_code_rewriter_example_keep_add_text_rejects_invalid_chars(tmp_path):
    project_root = tmp_path / "project"
    (project_root / "sub-001").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    with pytest.raises(ValueError, match="Text to add can only contain"):
        rewriter.preview(
            mode="example_keep",
            example_subject="sub-001",
            add_text="DEMO_1",
            add_position="prepend",
        )


def test_subject_code_rewriter_example_keep_slice_and_add_combined(tmp_path):
    """add_text must also compose with the 'slice' strategy (kept fragment
    anchored in the middle of the example ID), not just full/prefix/suffix."""
    project_root = tmp_path / "project"
    (project_root / "sub-AB1234XY").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-AB1234XY",
        keep_fragment="1234",
        add_text="DEMO",
        add_position="prepend",
    )

    assert preview["rule"]["strategy"] == "slice"
    assert preview["mapping"]["sub-AB1234XY"] == "sub-DEMO1234"


def test_subject_code_rewriter_example_keep_add_text_collision_is_detected(tmp_path):
    """A collision introduced downstream of a strip+add rule (two subjects
    whose kept suffix matches, so add_text produces the same final ID for
    both) must still surface through the existing generic collision path."""
    project_root = tmp_path / "project"
    (project_root / "sub-1291003").mkdir(parents=True)
    (project_root / "sub-7777003").mkdir(parents=True)

    rewriter = SubjectCodeRewriter(project_root)
    preview = rewriter.preview(
        mode="example_keep",
        example_subject="sub-1291003",
        keep_fragment="003",
        add_text="DEMO",
        add_position="prepend",
    )

    assert preview["mapping"]["sub-1291003"] == "sub-DEMO003"
    assert preview["mapping"]["sub-7777003"] == "sub-DEMO003"
    assert preview["conflicts"]

    with pytest.raises(ValueError):
        rewriter.apply(
            mode="example_keep",
            example_subject="sub-1291003",
            keep_fragment="003",
            add_text="DEMO",
            add_position="prepend",
        )


def test_subject_rewrite_renames_broken_symlink_binary_files(tmp_path):
    """Regression guard: DataLad-tracked .nii.gz/.edf files are normally
    symlinks into .git/annex/objects/. Before content has been fetched
    (`datalad get`), those symlinks are broken — Path.is_file() and
    Path.exists() both return False for them. The rewriter must still
    discover and rename them (renaming a symlink doesn't require its
    target to exist), not silently skip them and leave a stale subject ID
    in the filename while the parent directory gets renamed around it."""
    project_root = tmp_path / "project"
    anat_dir = project_root / "sub-01" / "anat"
    anat_dir.mkdir(parents=True)

    real_text_file = anat_dir / "sub-01_T1w.json"
    real_text_file.write_text("{}", encoding="utf-8")

    broken_symlink = anat_dir / "sub-01_T1w.nii.gz"
    broken_symlink.symlink_to(project_root / ".git" / "annex" / "objects" / "missing.nii.gz")
    assert not broken_symlink.exists()  # confirms the symlink is genuinely broken
    assert broken_symlink.is_symlink()

    rewriter = SubjectCodeRewriter(project_root)
    result = rewriter.apply(explicit_mapping={"sub-01": "sub-101"})

    assert result["conflicts"] == []
    renamed_symlink = project_root / "sub-101" / "anat" / "sub-101_T1w.nii.gz"
    assert renamed_symlink.is_symlink()
    assert not (project_root / "sub-101" / "anat" / "sub-01_T1w.nii.gz").exists()
    assert not (project_root / "sub-101" / "anat" / "sub-01_T1w.nii.gz").is_symlink()


def test_the_rename_subjects_command_can_add_text_like_studio(tmp_path):
    from src.cli.commands.dataset import cmd_dataset_rename_subjects
    from src.cli.parser import build_prism_tools_parsers

    (tmp_path / "sub-01" / "survey").mkdir(parents=True)
    (tmp_path / "sub-01" / "survey" / "sub-01_task-x_survey.tsv").write_text("a\n1\n")
    parser, _ = build_prism_tools_parsers(Path(__file__).resolve().parents[1] / "app")
    cmd_dataset_rename_subjects(parser.parse_args([
        "dataset", "rename-subjects", "--project", str(tmp_path), "--mode", "example_keep", "--example-subject", "sub-01",
        "--keep-fragment", "01", "--add-text", "AT", "--add-position", "prepend", "--yes",
    ]))
    assert (tmp_path / "sub-AT01" / "survey" / "sub-AT01_task-x_survey.tsv").is_file()
