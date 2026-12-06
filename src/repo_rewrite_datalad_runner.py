from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from src.bids_entity_parser import BidsEntityParser
from src.bids_entity_rewriter import BidsEntityRewriter
from src.datalad_doctor import install_hint
from src.datalad_execution import (
    is_datalad_dataset,
    paths_have_uncommitted_changes,
    resolve_datalad_executable,
    run_datalad_get_paths,
    run_datalad_save,
    run_datalad_unlock,
)
from src.run_renumberer import RunRenumberer
from src.session_code_rewriter import SessionCodeRewriter
from src.subject_code_rewriter import SubjectCodeRewriter
from src.undo_log import UndoLog


def _fetch_all_content_before_rewrite(
    root: Path,
    *,
    subject_groups: list[str],
    rename_sources: list[str],
    text_update_sources: list[str],
    datalad_executable: str,
    add_log: Callable[[str, str], None],
) -> set[str]:
    """Fetch every subject's content *before* any subject's rename/save
    begins, instead of discovering one at a time (mid-batch) that some
    subject's data was never actually downloaded. Returns the set of subject
    groups whose content could not be fetched from any known remote, so the
    caller can skip them up front rather than leaving a partially-renamed
    dataset behind.

    Checked one subject group at a time (mirroring the main loop's own
    per-group get) rather than batched into one big `datalad get` call, so
    one subject's unfetchable content can never cause an unrelated subject
    to be skipped.
    """
    unavailable_subjects: set[str] = set()

    for subject_group in subject_groups:
        group_get_paths = [
            path_text
            for path_text in rename_sources
            if subject_group == "dataset-root"
            or _extract_subject_from_path(path_text) == subject_group
        ]
        group_content_paths = [
            path_text
            for path_text in text_update_sources
            if subject_group == "dataset-root"
            or _extract_subject_from_path(path_text) == subject_group
        ]

        for paths, recursive, no_data in (
            (group_get_paths, True, True),
            (group_content_paths, False, False),
        ):
            if not paths:
                continue
            result = run_datalad_get_paths(
                root,
                paths=paths,
                datalad_executable=datalad_executable,
                recursive=recursive,
                no_data=no_data,
            )
            if not result.get("success"):
                unavailable_subjects.add(subject_group)
                add_log(
                    f"[{subject_group}] Pre-flight fetch failed; this subject "
                    f"will be skipped: {result.get('message') or 'Unknown DataLad error.'}",
                    "warning",
                )
                break

    if unavailable_subjects:
        add_log(
            f"{len(unavailable_subjects)} subject group(s) will be skipped "
            "because their content is not available from any known remote "
            f"(not even the original source): {', '.join(sorted(unavailable_subjects))}.",
            "error",
        )

    return unavailable_subjects


class TrackedRewriteError(ValueError):
    """Raised when a DataLad-tracked rewrite mutation fails partway through.

    Carries the log entries accumulated before the failure so the UI can show
    exactly which subject group and step (get/unlock/save) failed.
    """

    def __init__(self, message: str, log: list[dict[str, str]]):
        super().__init__(message)
        self.log = log


class RewriteCancelledError(RuntimeError):
    """Raised when a caller-supplied is_cancelled() callback returns True
    between subject groups, so a long batch can be aborted cleanly between
    DataLad commits rather than only at the very end."""


class MutationNotFullySavedError(ValueError):
    """Raised when a group's files were actually renamed on disk but the
    result could not be fully committed via DataLad -- as opposed to a
    precondition failure (get/unlock) where nothing was touched yet.

    Callers must not treat this the same as a plain "left unchanged"
    failure: the worktree is now dirty for this group and needs explicit
    attention (retry the save, or run `datalad save` manually) rather than
    being silently folded into the batch's generic failure list.
    """


def _extract_subject_from_path(path_text: str) -> str | None:
    return BidsEntityParser.extract_subject_from_path(path_text)


def _apply_mutation_locally_with_datalad_save(
    *,
    project_root: Path,
    run_message: str,
    get_paths: list[str],
    content_paths: list[str],
    save_paths: list[str] | None,
    apply_fn: Callable[[], dict[str, Any]],
    subdataset_root: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply a mutation directly in-process, backed by DataLad get/unlock
    beforehand and a plain `datalad save` afterward.

    This deliberately avoids `datalad run`: its clean-working-tree
    precondition (which an unlock step itself can violate) and its
    `{placeholder}`-style command templating (which collides with literal
    curly braces in any embedded Python dict/set literal) turned out to be
    repeated, hard-to-diagnose failure points on real multi-subject
    datasets. `datalad save` has neither constraint — it just commits
    whatever the in-process mutation actually changed.

    save_paths scopes the final save to the paths this mutation actually
    touches (its rename sources/destinations and any rewritten text files).
    Callers looping over many subjects/items must pass this: an unscoped
    `datalad save -r` walks *every* registered subdataset on *every* call,
    which turns an O(n) batch into O(n^2) once the dataset has many nested
    subdatasets (each subject's save re-scanning every other subject).
    Pending changes from *before* this mutation are the caller's
    responsibility (a one-time autosave before the whole batch, not
    repeated per mutation).
    """
    root = Path(project_root)
    if not is_datalad_dataset(root):
        return apply_fn(), {"tracked": False, "used_run": False}

    datalad_executable = resolve_datalad_executable()
    if not datalad_executable:
        raise ValueError(
            "This project is tracked by DataLad and mutation changes require "
            f"DataLad. {install_hint()}."
        )

    get_result: dict[str, Any] = {"attempted": False, "success": True, "message": "", "command": ""}
    if get_paths:
        get_result = run_datalad_get_paths(
            root,
            paths=get_paths,
            datalad_executable=datalad_executable,
            recursive=True,
            no_data=True,
        )
        if not get_result.get("success"):
            raise ValueError(
                str(get_result.get("message") or "DataLad get failed before mutation.")
            )

    # `content_paths` are files the mutation will read+rewrite in place
    # (e.g. updating subject IDs inside a .tsv/.json). Those need full
    # content present locally (not just `-n` presence) and need to be
    # unlocked, since annexed files are normally read-only symlinks.
    content_get_result: dict[str, Any] = {"attempted": False, "success": True, "message": "", "command": ""}
    unlock_result: dict[str, Any] = {"attempted": False, "success": True, "message": "", "command": ""}
    if content_paths:
        content_get_result = run_datalad_get_paths(
            root,
            paths=content_paths,
            datalad_executable=datalad_executable,
            recursive=False,
            no_data=False,
        )
        if not content_get_result.get("success"):
            raise ValueError(
                str(
                    content_get_result.get("message")
                    or "DataLad get (content) failed before mutation."
                )
            )

        unlock_result = run_datalad_unlock(
            root,
            paths=content_paths,
            datalad_executable=datalad_executable,
        )

        # `datalad unlock` is treated as best-effort (it's a harmless no-op
        # for files that aren't annexed), so its own exit code can't be
        # trusted to tell us whether the file actually became writable.
        # Check the real, ground-truth condition instead of trusting the
        # tool's report.
        still_locked = [
            path_text
            for path_text in content_paths
            if (root / path_text).exists() and not os.access(root / path_text, os.W_OK)
        ]
        if still_locked:
            raise ValueError(
                "These files are still read-only after 'datalad unlock' and "
                "the mutation would fail trying to write to them: "
                f"{', '.join(still_locked)}. DataLad unlock said: "
                f"{unlock_result.get('message') or '(no message)'}"
            )

    try:
        payload = apply_fn()
    except Exception as exc:
        # apply_fn() renames files one at a time (see
        # SubjectCodeRewriter.apply / BidsEntityRewriter.apply); a failure
        # partway through can leave some files already renamed on disk.
        # Checked *before* the emergency save (below), since a successful
        # save would make the tree clean again and hide the very thing
        # we're trying to detect.
        mutated = paths_have_uncommitted_changes(root, paths=save_paths)
        emergency_save = run_datalad_save(
            root,
            message=f"{run_message} (partial apply -- emergency save)",
            datalad_executable=datalad_executable,
            recursive=True,
            paths=save_paths,
        )
        if mutated:
            saved_note = (
                "Partial on-disk changes were captured via an emergency "
                "'datalad save'."
                if emergency_save.get("success")
                else "An emergency 'datalad save' ALSO failed "
                f"({emergency_save.get('message') or 'unknown error'}) -- "
                "these changes are still uncommitted."
            )
            raise MutationNotFullySavedError(
                f"Mutation raised partway through ({exc}). {saved_note} "
                "This group's rename is INCOMPLETE and needs manual review."
            ) from exc
        raise ValueError(str(exc)) from exc

    if subdataset_root is not None:
        # The renamed subject is its own dataset: commit inside it only. The caller records the
        # new state in the superproject once for the whole batch (see apply_subject_rewrite).
        save_result = run_datalad_save(
            subdataset_root,
            message=run_message,
            datalad_executable=datalad_executable,
            recursive=True,
        )
    else:
        save_result = run_datalad_save(
            root,
            message=run_message,
            datalad_executable=datalad_executable,
            recursive=True,
            paths=save_paths,
        )
    if not save_result.get("success"):
        raise MutationNotFullySavedError(
            "Rename was applied on disk but 'datalad save' failed "
            "afterward, so these changes are NOT committed and the "
            "worktree is dirty: "
            f"{save_result.get('message') or 'Unknown DataLad error.'}"
        )

    mutation_result = {
        "tracked": True,
        "used_run": False,
        "executable": datalad_executable,
        "get": get_result,
        "content_get": content_get_result,
        "unlock": unlock_result,
        "save": save_result,
    }
    return payload, mutation_result


def _record_subject_rewrite_undo(root: Path, mapping: dict[str, str]) -> None:
    if not mapping:
        return
    # A many-to-one merge (two old subjects mapped to the same new id) loses
    # which original files came from which old subject once merged -- a
    # plain old->new reversal would silently keep only one of them. Rather
    # than record a lossy/broken undo, skip recording one at all for merges.
    if len(set(mapping.values())) != len(mapping):
        return
    reverse_mapping = {new: old for old, new in mapping.items()}
    UndoLog(root).record(
        kind="subject_rewrite",
        description=f"Renamed {len(mapping)} subject ID(s)",
        payload={"reverse_mapping": reverse_mapping},
    )


def apply_subject_rewrite(
    project_root: Path,
    *,
    mode: str,
    example_subject: str | None,
    keep_fragment: str | None,
    allow_many_to_one: bool,
    add_text: str | None = None,
    add_position: str | None = None,
    explicit_mapping: dict[str, str] | None = None,
    on_log: Callable[[str, str], None] | None = None,
    on_subject_progress: Callable[[int, int], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    root = Path(project_root)
    rewriter = SubjectCodeRewriter(root)
    log: list[dict[str, str]] = []

    def add_log(message: str, level: str = "info") -> None:
        log.append({"message": message, "level": level})
        if on_log is not None:
            try:
                on_log(message, level)
            except Exception:
                pass

    # cap_results=False: this preview drives internal orchestration (which
    # files get a DataLad get/unlock before each subject's mutation), not a
    # UI display, so it must see the complete lists rather than the first 200.
    preview = rewriter.preview(
        mode=mode,
        example_subject=example_subject,
        keep_fragment=keep_fragment,
        add_text=add_text,
        add_position=add_position,
        allow_many_to_one=allow_many_to_one,
        explicit_mapping=explicit_mapping,
        cap_results=False,
    )

    should_use_datalad = (
        is_datalad_dataset(root)
        and (
            int(preview.get("file_rename_count") or 0) > 0
            or int(preview.get("directory_rename_count") or 0) > 0
        )
    )
    if not should_use_datalad:
        result = rewriter.apply(
            mode=mode,
            example_subject=example_subject,
            keep_fragment=keep_fragment,
            add_text=add_text,
            add_position=add_position,
            allow_many_to_one=allow_many_to_one,
            explicit_mapping=explicit_mapping,
        )
        if isinstance(result, dict):
            add_log(
                "Project is not tracked by DataLad (or no renames were needed); "
                "applied directly.",
                "info",
            )
            result.setdefault("log", log)
            # explicit_mapping means this call is itself a replay (e.g. an
            # undo), not a fresh user edit -- logging it would let undo
            # chain into "undo the undo" and clutter history with entries
            # the user never asked for.
            if explicit_mapping is None:
                _record_subject_rewrite_undo(root, dict(result.get("mapping") or {}))
        return result

    rename_sources = sorted(
        {
            str(item.get("from") or "").strip()
            for item in list(preview.get("file_renames") or [])
            if isinstance(item, dict) and str(item.get("from") or "").strip()
        }
        | {
            str(item.get("from") or "").strip()
            for item in list(preview.get("directory_renames") or [])
            if isinstance(item, dict) and str(item.get("from") or "").strip()
        }
    )
    text_update_sources = sorted(
        {
            str(path_text).strip()
            for path_text in list(preview.get("text_update_files") or [])
            if str(path_text or "").strip()
        }
    )
    # Resolved once, against the dataset's pre-rename state, and reused
    # verbatim for every subject group's mutation — re-deriving the mapping
    # from example_subject/keep_fragment after an earlier subject in the
    # same batch has already been renamed would fail because the example
    # subject no longer exists under its old name.
    full_mapping = dict(preview.get("mapping") or {})
    subject_groups = sorted(
        {
            subject
            for subject in (
                _extract_subject_from_path(path_text)
                for path_text in rename_sources
            )
            if subject
        }
    )
    if not subject_groups:
        subject_groups = sorted(
            {
                str(key)
                for key in full_mapping.keys()
                if BidsEntityParser.is_subject_dir(str(key))
            }
        )
    if not subject_groups:
        subject_groups = ["dataset-root"]

    add_log(
        f"Found {len(subject_groups)} subject group(s) requiring rename. "
        "Project is tracked by DataLad; each group will be applied and "
        "saved as its own DataLad commit.",
        "step",
    )

    failed_groups: list[dict[str, str]] = []
    datalad_executable = resolve_datalad_executable()
    if datalad_executable:
        # One-time, dataset-wide save of whatever was already pending before
        # this batch started. Deliberately *not* repeated per subject below:
        # each subject's own scoped save only commits paths under that
        # subject, so any truly stray pre-existing change elsewhere needs
        # exactly one full-dataset save to catch it, not 133.
        autosave_result = run_datalad_save(
            root,
            message="PRISM: autosave pending changes before subject ID rewrite",
            datalad_executable=datalad_executable,
        )
        if not autosave_result.get("success"):
            raise ValueError(
                str(
                    autosave_result.get("message")
                    or "DataLad autosave failed before subject rewrite."
                )
            )
        add_log(
            "Verifying all affected content is actually downloaded before "
            "renaming anything...",
            "step",
        )
        unavailable_subjects = _fetch_all_content_before_rewrite(
            root,
            subject_groups=subject_groups,
            rename_sources=rename_sources,
            text_update_sources=text_update_sources,
            datalad_executable=datalad_executable,
            add_log=add_log,
        )
        if unavailable_subjects:
            subject_groups = [
                subject for subject in subject_groups if subject not in unavailable_subjects
            ]
            for subject in sorted(unavailable_subjects):
                failed_groups.append({
                    "subject": subject,
                    "error": (
                        "Content is not available from any known remote; "
                        "skipped before any rename was attempted."
                    ),
                })

    aggregate_mapping: dict[str, str] = {}
    aggregate_file_renames: list[dict[str, str]] = []
    aggregate_directory_renames: list[dict[str, str]] = []
    aggregate_text_update_files: list[str] = []
    aggregate_conflicts: list[str] = []
    group_details: list[dict[str, Any]] = []
    file_rename_seen: set[tuple[str, str]] = set()
    directory_rename_seen: set[tuple[str, str]] = set()
    text_update_seen: set[str] = set()
    conflict_seen: set[str] = set()
    total_mapping = 0
    total_file_renames = 0
    total_directory_renames = 0

    # Subjects that are their own datasets commit inside themselves; the superproject then records
    # all of them in ONE save (flush_deferred_save) instead of one commit per subject.
    deferred_paths: set[str] = set()
    deferred_subjects = 0

    def flush_deferred_save(*, raise_on_fail: bool) -> None:
        nonlocal deferred_subjects
        if not deferred_paths:
            return
        paths, subjects = sorted(deferred_paths), deferred_subjects
        deferred_paths.clear()
        deferred_subjects = 0
        result = run_datalad_save(
            root,
            message="PRISM: Rewrite subject IDs",
            datalad_executable=datalad_executable,
            recursive=False,
            paths=paths,
        )
        if result.get("success"):
            add_log(f"Recorded {subjects} renamed subject dataset(s) in the project.", "info")
            return
        message = (
            "Subject datasets were renamed and committed, but saving the project afterwards failed, "
            "so the project is NOT committed and the worktree is dirty (run 'datalad save' in the "
            f"project to finish): {result.get('message') or 'Unknown DataLad error.'}"
        )
        add_log(message, "error")
        if raise_on_fail:
            raise TrackedRewriteError(message, log)

    total_subject_groups = len(subject_groups)
    try:
        for group_index, subject_group in enumerate(subject_groups):
            if is_cancelled is not None and is_cancelled():
                add_log(
                    f"Cancelled by user after {group_index} of {total_subject_groups} "
                    "subject group(s).",
                    "warning",
                )
                raise RewriteCancelledError(
                    f"Cancelled after {group_index} of {total_subject_groups} subject group(s)."
                )

            subjects_arg = None if subject_group == "dataset-root" else [subject_group]
            explicit_mapping_for_group = (
                full_mapping
                if subject_group == "dataset-root"
                else (
                    {subject_group: full_mapping[subject_group]}
                    if subject_group in full_mapping
                    else {}
                )
            )

            get_paths = sorted(
                {
                    path_text
                    for path_text in rename_sources
                    if subject_group == "dataset-root"
                    or _extract_subject_from_path(path_text) == subject_group
                }
            )
            preflighted = bool(get_paths)  # the pre-flight fetched exactly these paths
            if not get_paths:
                get_paths = ["."]

            content_paths = sorted(
                {
                    path_text
                    for path_text in text_update_sources
                    if subject_group == "dataset-root"
                    or _extract_subject_from_path(path_text) == subject_group
                }
            )
            # Scope the save to this subject's own paths (old + new name, plus
            # any rewritten text files) so it doesn't re-walk every other
            # subject's already-nested subdataset -- see
            # _apply_mutation_locally_with_datalad_save's save_paths docstring.
            save_paths = sorted(
                set(get_paths)
                | set(content_paths)
                | (
                    {full_mapping[subject_group]}
                    if subject_group != "dataset-root" and subject_group in full_mapping
                    else set()
                )
            )

            run_message = (
                f"PRISM: Rewrite subject IDs ({subject_group})"
                if subject_group != "dataset-root"
                else "PRISM: Rewrite subject IDs"
            )
            new_subject = full_mapping.get(subject_group)
            is_nested_dataset = (
                subject_group != "dataset-root"
                and bool(new_subject)
                and new_subject != subject_group
                and (root / subject_group / ".git").exists()
                and not (root / new_subject).exists()
            )
            add_log(
                f"[{subject_group}] Fetching content, unlocking annexed text "
                "files, applying rename, and saving via DataLad...",
                "step",
            )
            try:
                payload, mutation_result = _apply_mutation_locally_with_datalad_save(
                    project_root=root,
                    run_message=run_message,
                    # The pre-flight above already ran `get -n` for these paths (a group it could not fetch is
                    # skipped), so it is not repeated here.
                    get_paths=[] if preflighted else get_paths,
                    content_paths=content_paths,
                    save_paths=save_paths,
                    apply_fn=lambda: rewriter.apply(
                        mode=mode,
                        allow_many_to_one=allow_many_to_one,
                        subjects=subjects_arg,
                        explicit_mapping=explicit_mapping_for_group,
                    ),
                    subdataset_root=(root / new_subject) if is_nested_dataset else None,
                )
            except MutationNotFullySavedError as exc:
                # Unlike a precondition failure (get/unlock), this group's files
                # were actually renamed on disk and are now uncommitted. Don't
                # keep going and pile more unsaved renames on top of an already
                # dirty worktree -- stop the batch here so the user sees exactly
                # which group needs manual attention.
                add_log(f"[{subject_group}] {exc}", "error")
                succeeded_subjects = ", ".join(d["subject"] for d in group_details) or "(none)"
                remaining = total_subject_groups - group_index - 1
                add_log(
                    f"Stopping batch: {len(group_details)} of {total_subject_groups} "
                    f"subject group(s) succeeded and were saved ({succeeded_subjects}); "
                    f"[{subject_group}] was renamed on disk but NOT fully saved and "
                    f"needs manual 'datalad save'; {remaining} remaining group(s) "
                    "were not attempted.",
                    "error",
                )
                raise TrackedRewriteError(str(exc), log) from exc
            except Exception as exc:
                # Don't abort the whole batch on one bad subject group (e.g. a
                # real-world dataset with inconsistently-nested DataLad
                # subdatasets where one subject's presence check fails for
                # reasons unrelated to the rename itself). These failures happen
                # before any on-disk mutation, so subjects already renamed stay
                # renamed; record this one as failed and keep going so the rest
                # of the batch isn't held hostage by it.
                add_log(f"[{subject_group}] {exc}", "error")
                failed_groups.append({"subject": subject_group, "error": str(exc)})
                continue

            if is_nested_dataset:
                inside = (subject_group, new_subject)
                deferred_paths.update(
                    {subject_group, new_subject}
                    # what this group also changed outside its own dataset (sourcedata/, derivatives/, ...): its
                # top folder, because the new names are not in save_paths
                | {Path(p).parts[0] for p in save_paths if p != "." and Path(p).parts[0] not in inside}
                )
                deferred_subjects += 1

            for step_name in ("get", "content_get", "unlock", "save"):
                step_info = (
                    mutation_result.get(step_name)
                    if isinstance(mutation_result, dict)
                    else None
                )
                if isinstance(step_info, dict) and step_info.get("message"):
                    add_log(f"[{subject_group}] {step_info['message']}", "info")

            if on_subject_progress is not None:
                try:
                    on_subject_progress(group_index + 1, total_subject_groups)
                except Exception:
                    pass

            total_mapping += int(payload.get("mapping_count") or 0)
            total_file_renames += int(payload.get("file_rename_count") or 0)
            total_directory_renames += int(payload.get("directory_rename_count") or 0)
            aggregate_mapping.update(dict(payload.get("mapping") or {}))

            for rename in list(payload.get("file_renames") or []):
                if not isinstance(rename, dict):
                    continue
                from_path = str(rename.get("from") or "")
                to_path = str(rename.get("to") or "")
                key = (from_path, to_path)
                if key in file_rename_seen:
                    continue
                file_rename_seen.add(key)
                aggregate_file_renames.append({"from": from_path, "to": to_path})

            for rename in list(payload.get("directory_renames") or []):
                if not isinstance(rename, dict):
                    continue
                from_path = str(rename.get("from") or "")
                to_path = str(rename.get("to") or "")
                key = (from_path, to_path)
                if key in directory_rename_seen:
                    continue
                directory_rename_seen.add(key)
                aggregate_directory_renames.append({"from": from_path, "to": to_path})

            for text_file in list(payload.get("text_update_files") or []):
                normalized = str(text_file)
                if normalized in text_update_seen:
                    continue
                text_update_seen.add(normalized)
                aggregate_text_update_files.append(normalized)

            for conflict in list(payload.get("conflicts") or []):
                normalized = str(conflict)
                if normalized in conflict_seen:
                    continue
                conflict_seen.add(normalized)
                aggregate_conflicts.append(normalized)

            group_details.append(
                {
                    "subject": subject_group,
                    "get": mutation_result.get("get") if isinstance(mutation_result, dict) else None,
                    "save": mutation_result.get("save") if isinstance(mutation_result, dict) else None,
                }
            )
    except BaseException:  # an unexpected stop must not leave renamed subject datasets unrecorded
        flush_deferred_save(raise_on_fail=False)
        raise

    flush_deferred_save(raise_on_fail=not failed_groups)

    if failed_groups:
        succeeded_subjects = ", ".join(d["subject"] for d in group_details) or "(none)"
        failed_text = "; ".join(
            f"{d['subject']} ({d['error']})" for d in failed_groups
        )
        add_log(
            f"Rename partially completed: {len(group_details)} of "
            f"{total_subject_groups} subject group(s) succeeded "
            f"({succeeded_subjects}); {len(failed_groups)} failed: {failed_text}",
            "error",
        )
        raise TrackedRewriteError(
            f"{len(group_details)} of {total_subject_groups} subject "
            f"group(s) were renamed successfully and saved; "
            f"{len(failed_groups)} failed and were left unchanged: "
            f"{failed_text}",
            log,
        )

    add_log(
        f"Rename complete: {total_mapping} subject mapping(s), "
        f"{total_directory_renames} folder rename(s), {total_file_renames} "
        f"filename rename(s) across {len(group_details)} DataLad save(s).",
        "success",
    )

    if explicit_mapping is None:
        _record_subject_rewrite_undo(root, dict(aggregate_mapping))

    return {
        "mode": preview.get("mode") or mode,
        "rule": preview.get("rule"),
        "allow_many_to_one": bool(preview.get("allow_many_to_one") or allow_many_to_one),
        "subjects": [s for s in subject_groups if s != "dataset-root"],
        "applied": True,
        "subject_examples": list(preview.get("subject_examples") or [])[:200],
        "subject_token_sources": dict(preview.get("subject_token_sources") or {}),
        "mapping": dict(sorted(aggregate_mapping.items())),
        "mapping_count": total_mapping,
        "directory_rename_count": total_directory_renames,
        "file_rename_count": total_file_renames,
        "text_update_count": len(aggregate_text_update_files),
        "directory_renames": aggregate_directory_renames[:200],
        "file_renames": aggregate_file_renames[:200],
        "text_update_files": aggregate_text_update_files[:200],
        "conflicts": aggregate_conflicts,
        "log": log,
        "datalad": {
            "used_run": False,
            "tracked": True,
            "save_per_subject": True,
            "save_count": len(group_details),
            "groups": group_details,
        },
    }


def _record_entity_rewrite_undo(root: Path, renames: list[dict[str, str]]) -> None:
    if not renames:
        return
    reverse_renames = [
        {"from": item["to"], "to": item["from"]}
        for item in renames
        if item.get("from") and item.get("to")
    ]
    if not reverse_renames:
        return
    UndoLog(root).record(
        kind="entity_rewrite",
        description=f"Renamed {len(reverse_renames)} filename part(s)",
        payload={"reverse_renames": reverse_renames},
    )


def _record_session_rewrite_undo(root: Path, mapping: dict[str, str]) -> None:
    if not mapping:
        return
    if len(set(mapping.values())) != len(mapping):
        # Same many-to-one guard as subject rewrite: a merge loses which
        # original files came from which old session once merged.
        return
    reverse_mapping = {new: old for old, new in mapping.items()}
    UndoLog(root).record(
        kind="session_rewrite",
        description=f"Renamed {len(mapping)} session ID(s)",
        payload={"reverse_mapping": reverse_mapping},
    )


def apply_session_rewrite(
    project_root: Path,
    *,
    mode: str = "example_keep",
    example_session: str | None = None,
    keep_fragment: str | None = None,
    allow_many_to_one: bool = False,
    add_text: str | None = None,
    add_position: str | None = None,
    explicit_mapping: dict[str, str] | None = None,
    on_log: Callable[[str, str], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Like apply_subject_rewrite, but for session labels (ses-XXX).

    DataLad-tracked projects get ONE dataset-wide get/unlock/save instead
    of subject_rewrite's per-subject-group commits: a session's rename
    mapping is keyed by session token, not by subject, so it can't be
    sliced per subject group the way subject_rewrite's mapping can (one
    session label spans many subjects). A single atomic commit for the
    whole session rewrite is simpler and still correct, just coarser-
    grained DataLad history than subject rewrite's per-subject commits.
    """
    root = Path(project_root)
    rewriter = SessionCodeRewriter(root)
    log: list[dict[str, str]] = []

    def add_log(message: str, level: str = "info") -> None:
        log.append({"message": message, "level": level})
        if on_log is not None:
            try:
                on_log(message, level)
            except Exception:
                pass

    preview = rewriter.preview(
        mode=mode,
        example_session=example_session,
        keep_fragment=keep_fragment,
        add_text=add_text,
        add_position=add_position,
        allow_many_to_one=allow_many_to_one,
        explicit_mapping=explicit_mapping,
        cap_results=False,
    )

    should_use_datalad = (
        is_datalad_dataset(root)
        and (
            int(preview.get("file_rename_count") or 0) > 0
            or int(preview.get("directory_rename_count") or 0) > 0
        )
    )
    if not should_use_datalad:
        result = rewriter.apply(
            mode=mode,
            example_session=example_session,
            keep_fragment=keep_fragment,
            add_text=add_text,
            add_position=add_position,
            allow_many_to_one=allow_many_to_one,
            explicit_mapping=explicit_mapping,
        )
        if isinstance(result, dict):
            add_log(
                "Project is not tracked by DataLad (or no renames were needed); "
                "applied directly.",
                "info",
            )
            result.setdefault("log", log)
            if explicit_mapping is None:
                _record_session_rewrite_undo(root, dict(result.get("mapping") or {}))
        return result

    if is_cancelled is not None and is_cancelled():
        raise RewriteCancelledError("Cancelled before the session rewrite started.")

    rename_sources = sorted(
        {
            str(item.get("from") or "").strip()
            for item in list(preview.get("file_renames") or [])
            if isinstance(item, dict) and str(item.get("from") or "").strip()
        }
        | {
            str(item.get("from") or "").strip()
            for item in list(preview.get("directory_renames") or [])
            if isinstance(item, dict) and str(item.get("from") or "").strip()
        }
    )
    text_update_sources = sorted(
        {
            str(path_text).strip()
            for path_text in list(preview.get("text_update_files") or [])
            if str(path_text or "").strip()
        }
    )
    full_mapping = dict(preview.get("mapping") or {})

    add_log(
        "Project is tracked by DataLad; applying the session rewrite as one "
        "commit.",
        "step",
    )

    datalad_executable = resolve_datalad_executable()
    if datalad_executable:
        autosave_result = run_datalad_save(
            root,
            message="PRISM: autosave pending changes before session ID rewrite",
            datalad_executable=datalad_executable,
        )
        if not autosave_result.get("success"):
            raise ValueError(
                str(
                    autosave_result.get("message")
                    or "DataLad autosave failed before session rewrite."
                )
            )
        add_log(
            "Verifying all affected content is actually downloaded before "
            "renaming anything...",
            "step",
        )
        unavailable = _fetch_all_content_before_rewrite(
            root,
            subject_groups=["dataset-root"],
            rename_sources=rename_sources,
            text_update_sources=text_update_sources,
            datalad_executable=datalad_executable,
            add_log=add_log,
        )
        if unavailable:
            raise ValueError(
                "Content is not available from any known remote for: "
                + ", ".join(sorted(unavailable))
            )

    get_paths = rename_sources or ["."]
    save_paths = sorted(set(rename_sources) | set(text_update_sources) | set(full_mapping.values()))

    payload, mutation_result = _apply_mutation_locally_with_datalad_save(
        project_root=root,
        run_message="PRISM: Rewrite session IDs",
        get_paths=get_paths,
        content_paths=text_update_sources,
        save_paths=save_paths,
        apply_fn=lambda: rewriter.apply(
            mode=mode,
            allow_many_to_one=allow_many_to_one,
            explicit_mapping=full_mapping,
        ),
    )

    for step_name in ("get", "content_get", "unlock", "save"):
        step_info = mutation_result.get(step_name) if isinstance(mutation_result, dict) else None
        if isinstance(step_info, dict) and step_info.get("message"):
            add_log(step_info["message"], "info")

    add_log(
        f"Rename complete: {payload.get('mapping_count', 0)} session mapping(s), "
        f"{payload.get('directory_rename_count', 0)} folder rename(s), "
        f"{payload.get('file_rename_count', 0)} filename rename(s).",
        "success",
    )

    if explicit_mapping is None:
        _record_session_rewrite_undo(root, dict(payload.get("mapping") or {}))

    payload = dict(payload)
    payload["log"] = log
    payload["datalad"] = {
        "used_run": False,
        "tracked": True,
        "get": mutation_result.get("get") if isinstance(mutation_result, dict) else None,
        "save": mutation_result.get("save") if isinstance(mutation_result, dict) else None,
    }
    return payload


def apply_entity_rewrite(
    project_root: Path,
    *,
    modality: str,
    entity: str,
    operation: str,
    current_value: str | None,
    replacement: str | None,
    explicit_renames: list[dict[str, str]] | None = None,
    on_log: Callable[[str, str], None] | None = None,
    on_subject_progress: Callable[[int, int], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    root = Path(project_root)
    rewriter = BidsEntityRewriter(root)
    log: list[dict[str, str]] = []

    def add_log(message: str, level: str = "info") -> None:
        log.append({"message": message, "level": level})
        if on_log is not None:
            try:
                on_log(message, level)
            except Exception:
                pass

    # cap_results=False: this preview drives internal orchestration (which
    # files get a DataLad get/unlock before each subject's mutation), not a
    # UI display, so it must see the complete lists rather than the first 200.
    preview = rewriter.preview(
        modality=modality,
        entity=entity,
        current_value=current_value,
        operation=operation,
        replacement=replacement,
        explicit_renames=explicit_renames,
        cap_results=False,
    )

    should_use_datalad = (
        is_datalad_dataset(root)
        and int(preview.get("rename_count") or 0) > 0
    )
    if not should_use_datalad:
        result = rewriter.apply(
            modality=modality,
            entity=entity,
            current_value=current_value,
            operation=operation,
            replacement=replacement,
            explicit_renames=explicit_renames,
        )
        if isinstance(result, dict):
            add_log(
                "Project is not tracked by DataLad (or no renames were needed); "
                "applied directly.",
                "info",
            )
            result.setdefault("log", log)
            if explicit_renames is None:
                _record_entity_rewrite_undo(root, list(result.get("renames") or []))
        return result

    rename_sources = sorted(
        {
            str(item.get("from") or "").strip()
            for item in list(preview.get("renames") or [])
            if isinstance(item, dict) and str(item.get("from") or "").strip()
        }
    )
    text_update_sources = sorted(
        {
            str(path_text).strip()
            for path_text in list(preview.get("text_update_files") or [])
            if str(path_text or "").strip()
        }
    )
    # Resolved once, against the dataset's pre-rename state, and reused
    # verbatim for every subject group's mutation — re-deriving file renames
    # from modality/entity/current_value after an earlier subject in the
    # same batch has already been renamed could change the set of distinct
    # values left for this entity (e.g. ambiguity errors, or the requested
    # current_value no longer existing).
    full_renames = [
        {"from": str(item.get("from") or ""), "to": str(item.get("to") or "")}
        for item in list(preview.get("renames") or [])
        if isinstance(item, dict) and item.get("from") and item.get("to")
    ]
    subject_groups = sorted(
        {
            subject
            for subject in (
                _extract_subject_from_path(path_text)
                for path_text in rename_sources
            )
            if subject
        }
    )
    if not subject_groups:
        subject_groups = ["dataset-root"]

    add_log(
        f"Found {len(subject_groups)} subject group(s) requiring rename. "
        "Project is tracked by DataLad; each group will be applied and "
        "saved as its own DataLad commit.",
        "step",
    )

    failed_groups: list[dict[str, str]] = []
    datalad_executable = resolve_datalad_executable()
    if datalad_executable:
        # One-time, dataset-wide save of whatever was already pending before
        # this batch started -- see apply_subject_rewrite's identical step
        # for why this isn't repeated per subject group below.
        autosave_result = run_datalad_save(
            root,
            message="PRISM: autosave pending changes before entity rewrite",
            datalad_executable=datalad_executable,
        )
        if not autosave_result.get("success"):
            raise ValueError(
                str(
                    autosave_result.get("message")
                    or "DataLad autosave failed before entity rewrite."
                )
            )
        add_log(
            "Verifying all affected content is actually downloaded before "
            "renaming anything...",
            "step",
        )
        unavailable_subjects = _fetch_all_content_before_rewrite(
            root,
            subject_groups=subject_groups,
            rename_sources=rename_sources,
            text_update_sources=text_update_sources,
            datalad_executable=datalad_executable,
            add_log=add_log,
        )
        if unavailable_subjects:
            subject_groups = [
                subject for subject in subject_groups if subject not in unavailable_subjects
            ]
            for subject in sorted(unavailable_subjects):
                failed_groups.append({
                    "subject": subject,
                    "error": (
                        "Content is not available from any known remote; "
                        "skipped before any rename was attempted."
                    ),
                })

    aggregate_renames: list[dict[str, str]] = []
    aggregate_text_update_files: list[str] = []
    aggregate_conflicts: list[str] = []
    group_details: list[dict[str, Any]] = []
    rename_seen: set[tuple[str, str]] = set()
    text_update_seen: set[str] = set()
    conflict_seen: set[str] = set()
    total_rename_count = 0

    total_subject_groups = len(subject_groups)
    for group_index, subject_group in enumerate(subject_groups):
        if is_cancelled is not None and is_cancelled():
            add_log(
                f"Cancelled by user after {group_index} of {total_subject_groups} "
                "subject group(s).",
                "warning",
            )
            raise RewriteCancelledError(
                f"Cancelled after {group_index} of {total_subject_groups} subject group(s)."
            )

        subjects_arg = None if subject_group == "dataset-root" else [subject_group]
        explicit_renames_for_group = [
            item
            for item in full_renames
            if subject_group == "dataset-root"
            or _extract_subject_from_path(item["from"]) == subject_group
        ]

        get_paths = sorted(
            {
                path_text
                for path_text in rename_sources
                if subject_group == "dataset-root"
                or _extract_subject_from_path(path_text) == subject_group
            }
        )
        if not get_paths:
            get_paths = ["."]

        content_paths = sorted(
            {
                path_text
                for path_text in text_update_sources
                if subject_group == "dataset-root"
                or _extract_subject_from_path(path_text) == subject_group
            }
        )
        # Scope the save to this group's own paths (rename sources +
        # destinations, plus any rewritten text files) so it doesn't re-walk
        # every other subject's already-nested subdataset -- see
        # _apply_mutation_locally_with_datalad_save's save_paths docstring.
        save_paths = sorted(
            set(get_paths)
            | set(content_paths)
            | {
                str(item.get("to") or "").strip()
                for item in explicit_renames_for_group
                if str(item.get("to") or "").strip()
            }
        )

        run_message = (
            f"PRISM: Rewrite BIDS filename entity ({subject_group})"
            if subject_group != "dataset-root"
            else "PRISM: Rewrite BIDS filename entity"
        )
        add_log(
            f"[{subject_group}] Fetching content, unlocking annexed text "
            "files, applying rename, and saving via DataLad...",
            "step",
        )
        try:
            payload, mutation_result = _apply_mutation_locally_with_datalad_save(
                project_root=root,
                run_message=run_message,
                get_paths=get_paths,
                content_paths=content_paths,
                save_paths=save_paths,
                apply_fn=lambda: rewriter.apply(
                    modality=modality,
                    entity=entity,
                    current_value=current_value,
                    operation=operation,
                    replacement=replacement,
                    subjects=subjects_arg,
                    explicit_renames=explicit_renames_for_group,
                ),
            )
        except MutationNotFullySavedError as exc:
            # Same reasoning as apply_subject_rewrite: this group's files
            # were actually renamed on disk and are now uncommitted, so
            # continuing would only pile more unsaved renames on top of an
            # already dirty worktree. Stop the batch here instead.
            add_log(f"[{subject_group}] {exc}", "error")
            succeeded_subjects = ", ".join(d["subject"] for d in group_details) or "(none)"
            remaining = total_subject_groups - group_index - 1
            add_log(
                f"Stopping batch: {len(group_details)} of {total_subject_groups} "
                f"subject group(s) succeeded and were saved ({succeeded_subjects}); "
                f"[{subject_group}] was renamed on disk but NOT fully saved and "
                f"needs manual 'datalad save'; {remaining} remaining group(s) "
                "were not attempted.",
                "error",
            )
            raise TrackedRewriteError(str(exc), log) from exc
        except Exception as exc:
            # Same reasoning as apply_subject_rewrite: don't abort the whole
            # batch on one subject group's failure (e.g. an inconsistently
            # nested DataLad subdataset). These failures happen before any
            # on-disk mutation. Record it and keep going so the rest of the
            # batch isn't held hostage by an unrelated subject.
            add_log(f"[{subject_group}] {exc}", "error")
            failed_groups.append({"subject": subject_group, "error": str(exc)})
            continue

        for step_name in ("get", "content_get", "unlock", "save"):
            step_info = (
                mutation_result.get(step_name)
                if isinstance(mutation_result, dict)
                else None
            )
            if isinstance(step_info, dict) and step_info.get("message"):
                add_log(f"[{subject_group}] {step_info['message']}", "info")

        if on_subject_progress is not None:
            try:
                on_subject_progress(group_index + 1, total_subject_groups)
            except Exception:
                pass

        total_rename_count += int(payload.get("rename_count") or 0)

        for rename in list(payload.get("renames") or []):
            if not isinstance(rename, dict):
                continue
            from_path = str(rename.get("from") or "")
            to_path = str(rename.get("to") or "")
            key = (from_path, to_path)
            if key in rename_seen:
                continue
            rename_seen.add(key)
            aggregate_renames.append({"from": from_path, "to": to_path})

        for text_file in list(payload.get("text_update_files") or []):
            normalized = str(text_file)
            if normalized in text_update_seen:
                continue
            text_update_seen.add(normalized)
            aggregate_text_update_files.append(normalized)

        for conflict in list(payload.get("conflicts") or []):
            normalized = str(conflict)
            if normalized in conflict_seen:
                continue
            conflict_seen.add(normalized)
            aggregate_conflicts.append(normalized)

        group_details.append(
            {
                "subject": subject_group,
                "get": mutation_result.get("get") if isinstance(mutation_result, dict) else None,
                "save": mutation_result.get("save") if isinstance(mutation_result, dict) else None,
            }
        )

    if failed_groups:
        succeeded_subjects = ", ".join(d["subject"] for d in group_details) or "(none)"
        failed_text = "; ".join(
            f"{d['subject']} ({d['error']})" for d in failed_groups
        )
        add_log(
            f"Rename partially completed: {len(group_details)} of "
            f"{total_subject_groups} subject group(s) succeeded "
            f"({succeeded_subjects}); {len(failed_groups)} failed: {failed_text}",
            "error",
        )
        raise TrackedRewriteError(
            f"{len(group_details)} of {total_subject_groups} subject "
            f"group(s) were renamed successfully and saved; "
            f"{len(failed_groups)} failed and were left unchanged: "
            f"{failed_text}",
            log,
        )

    add_log(
        f"Rename complete: {total_rename_count} filename rename(s) across "
        f"{len(group_details)} DataLad save(s).",
        "success",
    )

    if explicit_renames is None:
        _record_entity_rewrite_undo(root, list(aggregate_renames))

    return {
        "modality": preview.get("modality") or modality,
        "entity": preview.get("entity") or entity,
        "current_value": preview.get("current_value") or (current_value or ""),
        "operation": preview.get("operation") or operation,
        "replacement": preview.get("replacement") or (replacement or ""),
        "available_modalities": list(preview.get("available_modalities") or []),
        "available_entities": list(preview.get("available_entities") or []),
        "subjects": [s for s in subject_groups if s != "dataset-root"],
        "applied": True,
        "rename_count": total_rename_count,
        "text_update_count": len(aggregate_text_update_files),
        "renames": aggregate_renames[:200],
        "text_update_files": aggregate_text_update_files[:200],
        "conflicts": aggregate_conflicts,
        "log": log,
        "datalad": {
            "used_run": False,
            "tracked": True,
            "save_per_subject": True,
            "save_count": len(group_details),
            "groups": group_details,
        },
    }


def _apply_explicit_renames_two_phase(
    root: Path,
    renames: list[dict[str, str]],
    *,
    on_log: Callable[[str, str], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Apply a batch of explicit renames that may contain chains, via an
    intermediate temp name, through apply_entity_rewrite (so DataLad
    get/unlock/save still happens correctly for each phase).

    A rename batch that closes a numbering gap (e.g. run values
    [01,03,04] -> [01,02,03]) is a rename *chain*: 04->03 while 03 is also
    moving to 02. Applied in one pass, correctness depends entirely on
    processing order -- ascending old-value order is safe for closing a
    gap, but replaying the same batch reversed (as undo does) needs
    descending order instead. Rather than track which direction requires
    which order, route every rename through a guaranteed-unused temp name
    first: phase 1 can't collide (temp names are novel), and by phase 2
    every original has already vacated its slot, so no target can still be
    occupied either -- correct regardless of direction or ordering.

    Costs one extra DataLad commit (the temp-name intermediate state) when
    the project is tracked; accepted as a correctness-over-cosmetics
    tradeoff rather than re-deriving per-chain-safe ordering here.
    """
    if not renames:
        return {"applied": True, "rename_count": 0, "renames": [], "log": []}

    temp_suffix = ".prism_rewrite_tmp"
    to_temp = [{"from": item["from"], "to": f"{item['from']}{temp_suffix}"} for item in renames]
    apply_entity_rewrite(
        root,
        modality="",
        entity="",
        operation="rename",
        current_value=None,
        replacement=None,
        explicit_renames=to_temp,
        on_log=on_log,
        is_cancelled=is_cancelled,
    )

    from_temp = [{"from": f"{item['from']}{temp_suffix}", "to": item["to"]} for item in renames]
    return apply_entity_rewrite(
        root,
        modality="",
        entity="",
        operation="rename",
        current_value=None,
        replacement=None,
        explicit_renames=from_temp,
        on_log=on_log,
        is_cancelled=is_cancelled,
    )


def apply_run_renumbering(
    project_root: Path,
    *,
    on_log: Callable[[str, str], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Detect and close gaps in run-XX sequences across the whole project.

    Computes the renames (see RunRenumberer), then delegates the actual
    mutation to apply_entity_rewrite's explicit_renames path (via the
    two-phase helper above, since gap-closing batches can be rename
    chains) -- reusing its DataLad handling rather than a second
    implementation. Records its own undo entry since explicit_renames
    calls don't auto-record (that path is also used for undo replay
    itself; recording there would let undo chain into "undo the undo").
    """
    root = Path(project_root)
    renumberer = RunRenumberer(root)
    preview = renumberer.preview()
    renames = [rename for group in preview["groups"] for rename in group["renames"]]

    if not renames:
        return {
            "applied": True,
            "rename_count": 0,
            "groups": preview["groups"],
            "skipped_groups": preview["skipped_groups"],
            "log": [],
        }

    result = _apply_explicit_renames_two_phase(
        root, renames, on_log=on_log, is_cancelled=is_cancelled
    )

    reverse_renames = [{"from": item["to"], "to": item["from"]} for item in renames]
    UndoLog(root).record(
        kind="run_renumber",
        description=f"Renumbered runs in {len(preview['groups'])} group(s)",
        payload={"reverse_renames": reverse_renames},
    )

    result = dict(result)
    result["groups"] = preview["groups"]
    result["skipped_groups"] = preview["skipped_groups"]
    return result


def undo_last_operation(
    project_root: Path,
    *,
    on_log: Callable[[str, str], None] | None = None,
    on_subject_progress: Callable[[int, int], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Reverse the most recent undoable File Management operation.

    Reverses by replaying the same apply function with the mapping/renames
    inverted, rather than tracking file contents -- it reuses the exact
    same tested rename/collision/DataLad-save logic that performed the
    original operation, instead of a second, parallel file-mutation path.
    """
    root = Path(project_root)
    undo_log = UndoLog(root)
    entry = undo_log.peek_last()
    if entry is None:
        raise ValueError("Nothing to undo.")

    kind = entry.get("kind")
    payload = entry.get("payload") or {}

    if kind == "subject_rewrite":
        result = apply_subject_rewrite(
            root,
            mode="example_keep",
            example_subject=None,
            keep_fragment=None,
            allow_many_to_one=False,
            explicit_mapping=dict(payload.get("reverse_mapping") or {}),
            on_log=on_log,
            on_subject_progress=on_subject_progress,
            is_cancelled=is_cancelled,
        )
    elif kind == "entity_rewrite":
        result = apply_entity_rewrite(
            root,
            modality="",
            entity="",
            operation="rename",
            current_value=None,
            replacement=None,
            explicit_renames=list(payload.get("reverse_renames") or []),
            on_log=on_log,
            on_subject_progress=on_subject_progress,
            is_cancelled=is_cancelled,
        )
    elif kind == "session_rewrite":
        result = apply_session_rewrite(
            root,
            explicit_mapping=dict(payload.get("reverse_mapping") or {}),
            on_log=on_log,
            is_cancelled=is_cancelled,
        )
    elif kind == "run_renumber":
        result = _apply_explicit_renames_two_phase(
            root,
            list(payload.get("reverse_renames") or []),
            on_log=on_log,
            is_cancelled=is_cancelled,
        )
    else:
        raise ValueError(f"Cannot undo operation of unknown kind: {kind}")

    undo_log.pop_last()
    return result
