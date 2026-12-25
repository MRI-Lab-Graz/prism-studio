"""Anonymization-related prism_tools command handlers."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from src.anonymizer import create_participant_mapping, project_mapping_path
from src.project_export import (
    anonymization_notes,
    anonymize_filename,
    collect_participant_ids,
    is_private_file,
    leaves_project,
    names_a_participant,
    refuse_destination_inside_project,
    shareable_bytes,
)

_NOT_SHARED = {".git", ".datalad", "sourcedata"}


def cmd_anonymize(args):
    """Anonymize a dataset's tables and metadata for sharing."""
    dataset_path = Path(args.dataset).resolve()
    output_path = (
        Path(args.output).resolve()
        if args.output
        else dataset_path.parent / f"{dataset_path.name}_anonymized"
    )
    if not dataset_path.exists() or not dataset_path.is_dir():
        print(f"Error: Dataset path not found: {dataset_path}")
        sys.exit(1)
    try:
        refuse_destination_inside_project(dataset_path, output_path)
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    mapping_file = Path(args.mapping).resolve() if args.mapping else project_mapping_path(dataset_path)
    if mapping_file.is_relative_to(output_path):
        print(f"Error: the mapping identifies everyone, so it cannot be stored in the shared folder: {mapping_file}")
        sys.exit(1)

    print(f"Anonymizing dataset: {dataset_path}")
    print(f"Output will be saved to: {output_path}")
    print()

    participant_ids = collect_participant_ids(dataset_path)
    if not participant_ids:
        print("Error: No participants found in dataset")
        sys.exit(1)
    print(f"Found {len(participant_ids)} participants")

    earlier_key = output_path / "code" / "anonymization_map.json"  # where this command kept it before
    if earlier_key.is_file() and not mapping_file.exists():
        mapping_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(earlier_key, mapping_file)

    participant_mapping = create_participant_mapping(
        list(participant_ids),
        mapping_file,
        id_length=args.id_length,
        deterministic=not args.random,
    )
    print(f"✓ Mapping saved to: {mapping_file}")
    print("  ⚠️  KEEP THIS FILE SECURE! It allows re-identification.")
    if earlier_key.is_file():
        print(f"  ⚠️  Delete {earlier_key} before you share the folder: it is the key of an earlier run.")
    print()

    print("Anonymizing tables and metadata files...")
    naming: list[str] = []
    for source in sorted(dataset_path.rglob("*")):
        rel_path = source.relative_to(dataset_path)
        if (
            source.suffix not in {".tsv", ".json"}
            or not source.is_file()
            or rel_path.parts[0] in _NOT_SHARED
            or is_private_file(rel_path.parts)
            or source == mapping_file
            or leaves_project(source, dataset_path)
        ):
            continue
        try:
            content = shareable_bytes(
                source, participant_mapping, mask_questions=bool(getattr(args, "mask_questions", False))
            )
        except ValueError as exc:
            print(f"Error: {exc}. The output is incomplete.")
            sys.exit(1)
        new_rel_path = Path(*(anonymize_filename(part, participant_mapping) for part in rel_path.parts))
        if names_a_participant(content, source, participant_mapping):
            naming.append(new_rel_path.as_posix())
        output_file = output_path / new_rel_path
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_bytes(content)
        print(f"  ✓ {rel_path} → {new_rel_path}")
    for note in anonymization_notes({"files_still_naming_participants": naming}):
        print(note)

    print()
    print("=" * 70)
    print("✅ Anonymization complete!")
    print(f"   Anonymized dataset: {output_path}")
    print(f"   Mapping file: {mapping_file}")
    print()
    print("⚠️  IMPORTANT:")
    print("   - Keep the mapping file secure and separate from shared data")
    print("   - The mapping allows re-identification of participants")
    print("   - Review the output before sharing to ensure anonymization")
    print("=" * 70)
