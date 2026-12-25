"""Recipe results that a new run would replace: Studio asks first, the command wants ``--force``."""

from __future__ import annotations

from pathlib import Path

from src.runtime_dependencies import has_pyreadstat_write_support


def normalize_output_format(out_format: str | None) -> str:
    normalized = str(out_format or "").strip().lower()
    if normalized in {"save", "spss"}:
        return "sav"
    return normalized


def find_existing_recipe_outputs(
    *,
    derivatives_dir: Path,
    out_format: str,
    merge_all: bool,
    modality: str,
    pyreadstat_available: bool,
) -> list[Path]:
    out_format = normalize_output_format(out_format)

    if not derivatives_dir.exists():
        return []
    if out_format == "flat":  # these two formats ignore merge_all
        return sorted(derivatives_dir.glob(f"*{modality}_scores.tsv"))
    if out_format == "prism":
        return sorted(derivatives_dir.glob(f"*/sub-*/*/{modality}/*_desc-scores_{modality}.tsv"))

    if merge_all:
        out_stem = f"combined_{modality}"
        expected_names: set[str] = set()

        if out_format == "csv":
            expected_names.update(
                {
                    f"{out_stem}.csv",
                    f"{out_stem}_codebook.json",
                    f"{out_stem}_codebook.tsv",
                }
            )
        elif out_format == "xlsx":
            expected_names.add(f"{out_stem}.xlsx")
        elif out_format == "sav":
            expected_names.update(
                {
                    f"{out_stem}.sav",
                    f"{out_stem}_codebook.json",
                    f"{out_stem}_codebook.tsv",
                }
            )
            if not pyreadstat_available:
                expected_names.add(f"{out_stem}.csv")
        else:
            expected_names.add(f"{out_stem}.csv")

        return [
            derivatives_dir / name
            for name in sorted(expected_names)
            if (derivatives_dir / name).exists()
        ]

    existing_files: list[Path] = []
    format_exts = {
        "csv": [".csv"],
        "xlsx": [".xlsx"],
        "sav": [".sav"],
    }
    codebook_suffixes = {
        "csv": ["_codebook.json", "_codebook.tsv"],
        "xlsx": [],
        "sav": ["_codebook.json"],
    }

    exts = format_exts.get(out_format, [".csv"])
    suffixes = codebook_suffixes.get(out_format, [])

    if out_format == "sav" and not pyreadstat_available:
        exts = list(set(exts + [".csv"]))
        suffixes = list(set(suffixes + ["_codebook.json", "_codebook.tsv"]))

    for ext in exts:
        existing_files.extend(derivatives_dir.glob(f"*{ext}"))
    for suffix in suffixes:
        existing_files.extend(derivatives_dir.glob(f"*{suffix}"))

    return existing_files


def existing_outputs_message(
    project_root: Path, *, modality: str, layout: str, lang: str, anonymized: bool, out_format: str, merge_all: bool
) -> tuple[str, list[Path]]:
    """What the user is told, and the files; ``("", [])`` when nothing would be replaced."""
    folder = Path("survey" if modality == "survey" else "biometrics", f"{layout}_{lang}{'_anon' if anonymized else ''}")
    files = find_existing_recipe_outputs(
        derivatives_dir=project_root / "derivatives" / folder, out_format=out_format, merge_all=merge_all,
        modality=modality, pyreadstat_available=has_pyreadstat_write_support(),
    )
    if not files:
        return "", []
    more = f" (and {len(files) - 10} more)" if len(files) > 10 else ""
    return f"Output files already exist in {folder.as_posix()}/: {', '.join(f.name for f in files[:10])}{more}", files
