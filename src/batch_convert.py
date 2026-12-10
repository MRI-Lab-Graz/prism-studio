"""Batch conversion utilities for physiological data.

This module provides utilities for batch converting raw data files from a flat folder
structure into PRISM/BIDS-style datasets. The input files must follow the naming convention:

    sub-<id>_ses-<id>_task-<id>.<ext>

Example:
    sub-003_ses-1_task-rest.raw     → physio data

Supported formats:
- Physio: .raw, .vpd (Varioport devices) → converted to .edf + .json
"""

from __future__ import annotations

import json
import io
import filecmp
import re
from datetime import date
import shutil
import tempfile
from contextlib import redirect_stdout
from datetime import datetime
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any, Callable, cast

import numpy as np

from src.run_map import ImportRuns, RunMapError
from src.code_maps import CodeMapError, ProjectCodeMaps, UnknownCodeError, project_map_participants
from src.physio_renamer import PHYSIO_TASK_DESTINATIONS
from src.session_map import SessionMapError, resolve_import_session

# Pattern for BIDS-like filenames: sub-XXX[_ses-YYY][_task-ZZZ][_extra].<ext>
_RUN_IN_NAME = re.compile(r"_run-([A-Za-z0-9]+)(?=_|\.)", re.IGNORECASE)

BIDS_FILENAME_PATTERN = re.compile(
    r"^(?P<sub>sub-[a-zA-Z0-9]+)"
    r"(?:_(?P<ses>ses-[a-zA-Z0-9]+))?"
    r"(?:_(?P<task>task-[a-zA-Z0-9]+))?"
    r"(?P<extra>(?:_[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)?)*)"
    r"\.(?P<ext>[a-zA-Z0-9]+(?:\.gz)?)$",
    re.IGNORECASE,
)

# Modality detection by extension
PHYSIO_EXTENSIONS = {".raw", ".vpd", ".edf"}


class PhysioDestinationError(ValueError):
    """A task-bound physio recording has no (valid) destination folder."""


def physio_target_folder(task: str | None, destination: str | None) -> str:
    """Folder for a physio file: `physio` without a task, else the chosen destination."""
    if not task:
        return "physio"
    if destination not in PHYSIO_TASK_DESTINATIONS:
        raise PhysioDestinationError(
            f"A physio recording with a task needs a destination: one of {', '.join(PHYSIO_TASK_DESTINATIONS)}"
        )
    return destination


GENERIC_EXTENSIONS = {
    ".tsv",
    ".tsv.gz",
    ".csv",
    ".txt",
    ".json",
    ".nii",
    ".nii.gz",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
}


@dataclass
class ConvertedFile:
    """Result of converting a single file."""

    source_path: Path
    output_files: list[Path]
    modality: str
    subject: str
    session: str | None
    task: str | None
    success: bool
    error: str | None = None
    target_folder: str = "physio"
    mapped: bool = False  # participant from a project code map; never rewritten again


@dataclass
class FileConflict:
    """A file conflict when output already exists."""

    output_path: Path
    source_path: Path | None = None
    reason: str = "File already exists"  # "identical" or "different"


@dataclass
class BatchConvertResult:
    """Result of batch conversion."""

    source_folder: Path
    output_folder: Path
    converted: list[ConvertedFile] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)  # (path, reason)
    warnings: list[str] = field(default_factory=list)
    conflicts: list[FileConflict] = field(default_factory=list)  # File conflicts
    existing_files: int = 0  # Count of files that already exist (for dry-run reporting)
    new_files: int = 0  # Count of files that would be created (for dry-run reporting)

    @property
    def success_count(self) -> int:
        return sum(1 for f in self.converted if f.success)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.converted if not f.success)


def describe_conflicts(result: BatchConvertResult, output_folder: Path) -> tuple[str, list[dict]] | None:
    """The refusal Studio and `physio batch-convert` give when the batch would write two different files to one
    place: nothing is saved into a project then. None when there is no conflict."""
    if not result.conflicts:
        return None
    message = (
        f"File conflicts detected: {len(result.conflicts)} files already exist with different content. "
        "Please use different names or delete existing files."
    )
    return message, [{"path": str(c.output_path.relative_to(output_folder)), "reason": c.reason} for c in result.conflicts]


def parse_bids_filename(filename: str) -> dict | None:
    """Parse a BIDS-like filename into its components.

    Args:
        filename: The filename to parse (e.g., "sub-003_ses-1_task-rest.raw")

    Returns:
        Dictionary with keys: sub, ses, task, extra, ext, or None if invalid
    """
    match = BIDS_FILENAME_PATTERN.match(filename)
    if not match:
        return None

    def lower_prefix(part: str | None, prefix: str) -> str | None:
        # BIDS entity keys are lowercase ("SUB-003" would become a second folder next to "sub-003")
        return f"{prefix}{part[len(prefix):]}" if part else part

    return {
        "sub": lower_prefix(match.group("sub"), "sub-"),
        "ses": lower_prefix(match.group("ses"), "ses-"),
        "task": lower_prefix(match.group("task"), "task-"),
        "extra": match.group("extra") or "",
        "ext": match.group("ext").lower(),
    }


def detect_modality(ext: str) -> str | None:
    """Detect the modality based on file extension."""
    ext_lower = ext.lower() if not ext.startswith(".") else ext.lower()
    if not ext_lower.startswith("."):
        ext_lower = f".{ext_lower}"

    if ext_lower in PHYSIO_EXTENSIONS:
        return "physio"
    elif ext_lower in GENERIC_EXTENSIONS:
        return "generic"
    return None


def _files_identical(path1: Path, path2: Path) -> bool:
    """Check if two files have identical content (for binary and text files)."""
    try:
        if not path1.exists() or not path2.exists():
            return False
        return filecmp.cmp(path1, path2, shallow=False)
    except Exception:
        return False


def safe_write_file(
    source_path: Path,
    dest_path: Path,
    *,
    allow_overwrite: bool = True,
) -> tuple[bool, str | None]:
    """Safely write a file, checking for conflicts.

    Args:
        source_path: Path to source file to copy
        dest_path: Path to destination
        allow_overwrite: If False, skip if file exists

    Returns:
        (success: bool, conflict_reason: str | None)
        - (True, None): File written successfully
        - (False, None): Source file not found
        - (False, "identical"): File exists with same content (skipped)
        - (False, "different"): File exists with different content (conflict)
    """
    if not source_path.exists():
        return False, None

    if dest_path.exists():
        # Check if content is identical
        if _files_identical(source_path, dest_path):
            return False, "identical"
        # Content differs
        if not allow_overwrite:
            return False, "different"

    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        return True, None
    except Exception as e:
        return False, f"error: {e}"


def _create_physio_sidecar(
    source_path: Path,
    output_json: Path,
    *,
    task_name: str | None,
    sampling_rate: float | None = None,
    recording_label: str = "ecg",
    extra_meta: dict | None = None,
) -> None:
    """Create a PRISM-compliant JSON sidecar for physio data."""
    extra_meta = extra_meta or {}
    sf_value = sampling_rate or extra_meta.get("SamplingFrequency") or 0.0
    try:
        sampling_frequency = float(sf_value)
    except (TypeError, ValueError):
        sampling_frequency = 0.0

    channel_names: list[str] = []
    channels_value = extra_meta.get("Channels")
    if isinstance(channels_value, list):
        channel_names = [str(ch) for ch in channels_value if str(ch).strip()]
    if not channel_names:
        channel_names = ["signal"]

    def _infer_channel_type(name: str) -> str:
        lower = name.strip().lower()
        if "ecg" in lower or "ekg" in lower:
            return "ECG"
        if "resp" in lower:
            return "RESP"
        if "eda" in lower or "gsr" in lower:
            return "EDA"
        if "ppg" in lower or "puls" in lower:
            return "PPG"
        if "marker" in lower or "trigger" in lower:
            return "TRIGGER"
        return "OTHER"

    channels_block: dict[str, Any] = {}
    for channel in channel_names:
        channels_block[channel] = {
            "Units": "n/a",
            "Type": _infer_channel_type(channel),
            "SamplingFrequencyStored": sampling_frequency,
            "Description": f"Channel {channel}",
        }

    sidecar: dict[str, Any] = {
        "Technical": {
            "SamplingFrequency": sampling_frequency,
            "StartTime": 0.0,
            "Columns": channel_names,
        },
        "Study": {
            "TaskName": (task_name or "").replace("task-", ""),
        },
        "Channels": channels_block,
        "Metadata": {
            "SchemaVersion": "1.2.0",
            "CreationDate": date.today().isoformat(),
            "Creator": "PRISM Batch Converter",
            "SourceFile": source_path.name,
            "ConvertedFrom": (
                "Varioport" if source_path.suffix.lower() in (".raw", ".vpd") else "EDF"
            ),
        },
    }

    if not task_name:
        del sidecar["Study"]  # task-free physio has no task

    if extra_meta.get("RecordingDuration") is not None:
        sidecar.setdefault("Acquisition", {})["AcquisitionDuration"] = extra_meta.get(
            "RecordingDuration"
        )

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(sidecar, f, indent=2, ensure_ascii=False)


def _extract_edf_metadata(edf_path: Path) -> dict:
    """Extract metadata from an EDF file."""
    try:
        import edfio
        from collections import Counter

        edf = edfio.read_edf(edf_path, header_encoding="latin-1")
        channels = list(edf.labels)
        sampling_rates = [signal.sampling_frequency for signal in edf.signals]
        duration = edf.duration
        start_time = edf.starttime

        # Use the most common sampling rate as the default
        common_sr = (
            Counter(sampling_rates).most_common(1)[0][0] if sampling_rates else 0
        )

        return {
            "SamplingFrequency": common_sr,
            "RecordingDuration": duration,
            "StartTime": start_time.strftime("%H:%M:%S"),
            "Channels": channels,
            "AllSamplingRates": sampling_rates,
        }
    except Exception as e:
        print(f"Warning: Could not extract EDF metadata from {edf_path}: {e}")
        return {}


def _extract_recording_label_from_extra(extra: str | None) -> str | None:
    """Extract recording-<label> from parsed extra entities when present."""
    if not extra:
        return None
    match = re.search(r"_recording-([a-zA-Z0-9]+)", str(extra))
    if not match:
        return None
    return match.group(1).lower()


def _build_physio_base_name(
    sub: str,
    ses: str | None,
    task: str | None,
    recording_label: str,
    run: str | None = None,
) -> str:
    parts = [sub]
    if ses:
        parts.append(ses)
    if task:
        parts.append(task)
    if run:
        parts.append(f"run-{run}")
    parts.append(f"recording-{recording_label}")
    parts.append("physio")
    return "_".join(parts)


def _task_label(task: str | None) -> str:
    return (task or "").replace("task-", "")


def _find_physio_sidecar(output_folder: Path, task: str, edf_path: Path) -> Path | None:
    local_sidecar = edf_path.with_suffix(".json")
    if local_sidecar.exists():
        return local_sidecar

    task_clean = task.replace("task-", "")
    stem = edf_path.stem

    recording_label: str | None = None
    canonical_match = re.search(r"_recording-([a-zA-Z0-9]+)_physio$", stem)
    if canonical_match:
        recording_label = canonical_match.group(1).lower()
    else:
        # Legacy fallback (e.g., sub-01_ses-1_task-rest_ecg.edf)
        legacy_match = re.search(r"_task-[^_]+_([a-zA-Z0-9]+)$", stem)
        if legacy_match:
            recording_label = legacy_match.group(1).lower()

    candidate_names = []
    if recording_label:
        candidate_names.append(f"task-{task_clean}_recording-{recording_label}_physio.json")
        candidate_names.append(f"task-{task_clean}_{recording_label}.json")
    candidate_names.append(f"task-{task_clean}_physio.json")

    for candidate_name in candidate_names:
        root_sidecar = output_folder / candidate_name
        if root_sidecar.exists():
            return root_sidecar
    return None


def _detect_r_peaks(ecg_signal: np.ndarray, sampling_rate: float) -> np.ndarray:
    if ecg_signal.size < max(int(sampling_rate * 8), 10) or sampling_rate <= 0:
        return np.array([], dtype=int)

    data = np.asarray(ecg_signal, dtype=float)
    data = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
    data = data - np.median(data)

    std = np.std(data)
    if std <= 0:
        return np.array([], dtype=int)
    normalized = data / std

    diff = np.diff(normalized, prepend=normalized[0])
    energy = diff * diff
    window = max(int(0.12 * sampling_rate), 3)
    kernel = np.ones(window, dtype=float) / float(window)
    envelope = np.convolve(energy, kernel, mode="same")

    threshold = float(np.percentile(envelope, 95))
    refractory = max(int(0.3 * sampling_rate), 1)

    peaks: list[int] = []
    for idx in range(1, envelope.size - 1):
        if (
            envelope[idx] > threshold
            and envelope[idx] > envelope[idx - 1]
            and envelope[idx] >= envelope[idx + 1]
        ):
            if not peaks or (idx - peaks[-1]) >= refractory:
                peaks.append(idx)
            elif envelope[idx] > envelope[peaks[-1]]:
                peaks[-1] = idx

    return np.array(peaks, dtype=int)


def _downsample_xy(
    x: np.ndarray, y: np.ndarray, max_points: int = 1400
) -> tuple[np.ndarray, np.ndarray]:
    if x.size <= max_points:
        return x, y
    stride = max(int(np.ceil(x.size / max_points)), 1)
    return x[::stride], y[::stride]


def _line_svg(
    x: np.ndarray,
    y: np.ndarray,
    *,
    width: int = 900,
    height: int = 240,
    stroke: str = "#0d6efd",
    title: str = "",
    x_label: str = "Time (s)",
    y_label: str = "Amplitude",
    marker_x: np.ndarray | None = None,
    marker_y: np.ndarray | None = None,
) -> str:
    if x.size < 2 or y.size < 2:
        return '<div class="plot-empty">Not enough data to render plot.</div>'

    x_ds, y_ds = _downsample_xy(x, y)
    x_min, x_max = float(np.min(x_ds)), float(np.max(x_ds))
    y_min, y_max = float(np.min(y_ds)), float(np.max(y_ds))

    if x_max <= x_min:
        x_max = x_min + 1.0
    if y_max <= y_min:
        y_max = y_min + 1.0

    pad_x = 55
    pad_y = 20
    axis_label_margin_bottom = 22
    axis_label_margin_left = 28
    inner_w = width - 2 * pad_x
    inner_h = height - 2 * pad_y - axis_label_margin_bottom

    def sx(val: float) -> float:
        return pad_x + ((val - x_min) / (x_max - x_min)) * inner_w

    def sy(val: float) -> float:
        return height - pad_y - ((val - y_min) / (y_max - y_min)) * inner_h

    points = " ".join(
        f"{sx(float(xv)):.2f},{sy(float(yv)):.2f}" for xv, yv in zip(x_ds, y_ds)
    )

    circles = ""
    if (
        marker_x is not None
        and marker_y is not None
        and marker_x.size
        and marker_y.size
    ):
        max_markers = 300
        mx, my = marker_x, marker_y
        if marker_x.size > max_markers:
            mx, my = _downsample_xy(marker_x, marker_y, max_points=max_markers)
        circles = "".join(
            f'<circle cx="{sx(float(xm)):.2f}" cy="{sy(float(ym)):.2f}" r="2" fill="#dc3545" />'
            for xm, ym in zip(mx, my)
        )

    title_svg = (
        f'<text x="{pad_x}" y="14" font-size="12" fill="#495057">{escape(title)}</text>'
    )
    x_label_svg = (
        f'<text x="{pad_x + inner_w / 2:.2f}" y="{height - 4}" '
        'font-size="11" fill="#6c757d" text-anchor="middle">'
        f"{escape(x_label)}</text>"
    )
    y_label_svg = (
        f'<text x="{axis_label_margin_left}" y="{pad_y + inner_h / 2:.2f}" '
        'font-size="11" fill="#6c757d" text-anchor="middle" '
        f'transform="rotate(-90 {axis_label_margin_left} {pad_y + inner_h / 2:.2f})">'
        f"{escape(y_label)}</text>"
    )

    return (
        f'<svg viewBox="0 0 {width} {height}" class="plot-svg" role="img" aria-label="{escape(title)}">'
        f"{title_svg}"
        f"{x_label_svg}"
        f"{y_label_svg}"
        f'<rect x="{pad_x}" y="{pad_y}" width="{inner_w}" height="{inner_h}" fill="#ffffff" stroke="#dee2e6" />'
        f'<polyline fill="none" stroke="{stroke}" stroke-width="1" points="{points}" />'
        f"{circles}"
        "</svg>"
    )


def _hist_svg(
    values: np.ndarray,
    *,
    bins: int = 20,
    width: int = 900,
    height: int = 240,
    title: str = "",
) -> str:
    if values.size == 0:
        return '<div class="plot-empty">Not enough data to render histogram.</div>'

    counts, edges = np.histogram(values, bins=bins)
    max_count = int(np.max(counts)) if counts.size else 1
    if max_count <= 0:
        max_count = 1

    pad_x = 40
    pad_y = 20
    inner_w = width - 2 * pad_x
    inner_h = height - 2 * pad_y

    bar_w = inner_w / max(len(counts), 1)
    rects = []
    for i, count in enumerate(counts):
        h = (count / max_count) * inner_h
        x = pad_x + i * bar_w
        y = height - pad_y - h
        rects.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{max(bar_w - 1, 1):.2f}" height="{h:.2f}" fill="#17a2b8" />'
        )

    title_svg = (
        f'<text x="{pad_x}" y="14" font-size="12" fill="#495057">{escape(title)}</text>'
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" class="plot-svg" role="img" aria-label="{escape(title)}">'
        f"{title_svg}"
        f'<rect x="{pad_x}" y="{pad_y}" width="{inner_w}" height="{inner_h}" fill="#ffffff" stroke="#dee2e6" />'
        f"{''.join(rects)}"
        "</svg>"
    )


def _physio_report_name(converted: ConvertedFile) -> str:
    """sub[_ses][_task]_physio_report.html, leaving out what the file does not have."""
    parts = [converted.subject, converted.session, converted.task]
    return "_".join(p for p in parts if p) + "_physio_report.html"


def _physio_report_dir(output_folder: Path, converted) -> Path:
    """The folder of one recording's report; the derivative it belongs to gets its own dataset_description.json."""
    derivative = output_folder / "derivatives" / "physio"
    derivative.mkdir(parents=True, exist_ok=True)
    description = derivative / "dataset_description.json"
    if not description.exists():
        description.write_text(
            json.dumps(
                {
                    "Name": "PRISM physio reports",
                    "BIDSVersion": "1.9.0",
                    "DatasetType": "derivative",
                    "GeneratedBy": [{"Name": "PRISM Studio"}],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    report_dir = derivative / converted.subject
    if converted.session:
        report_dir = report_dir / converted.session
    report_dir.mkdir(parents=True, exist_ok=True)
    return report_dir


def _generate_physio_html_report(
    *,
    converted: ConvertedFile,
    output_folder: Path,
) -> Path | None:
    edf_files = [p for p in converted.output_files if p.suffix.lower() == ".edf"]
    if not edf_files:
        return None

    edf_path = edf_files[0]

    import edfio

    edf = edfio.read_edf(edf_path, lazy_load_data=False, header_encoding="latin-1")
    channel_specs = [
        {
            "index": idx,
            "label": signal.label.strip() or f"channel-{idx}",
            "fs": float(signal.sampling_frequency),
            "unit": signal.physical_dimension or "n/a",
            "signal": np.asarray(signal.data, dtype=float),
        }
        for idx, signal in enumerate(edf.signals)
    ]
    if not channel_specs:
        return None

    labels = [spec["label"] for spec in channel_specs]
    ecg_idx = next(
        (i for i, label in enumerate(labels) if "ecg" in label.lower() or "ekg" in label.lower()), 0
    )
    ecg_label = labels[ecg_idx]
    ecg_unit = channel_specs[ecg_idx]["unit"]
    sampling_rate = channel_specs[ecg_idx]["fs"]
    ecg = channel_specs[ecg_idx]["signal"]
    if ecg.size == 0:
        return None

    sidecar_path = _find_physio_sidecar(output_folder, converted.task or "", edf_path)
    sidecar_info = {}
    if sidecar_path and sidecar_path.exists():
        try:
            sidecar_info = json.loads(sidecar_path.read_text(encoding="utf-8"))
        except Exception:
            sidecar_info = {}

    demux_channels = (
        sidecar_info.get("DefinitionChannelSelection", {})
        .get("demux", {})
        .get("channels", [])
        if isinstance(sidecar_info, dict)
        else []
    )
    native_fs_by_label = {
        str(c.get("name", "")): float(c.get("fs", 0) or 0)
        for c in demux_channels
        if c.get("name")
    }

    time_axis = np.arange(ecg.size, dtype=float) / sampling_rate
    peaks = _detect_r_peaks(ecg, sampling_rate)

    hr_values = np.array([], dtype=float)
    hr_time = np.array([], dtype=float)
    rr_intervals = np.array([], dtype=float)
    if peaks.size >= 2:
        rr_intervals = np.diff(peaks.astype(float)) / sampling_rate
        valid_rr = rr_intervals[(rr_intervals > 0.3) & (rr_intervals < 1.5)]
        if valid_rr.size:
            hr_values = 60.0 / valid_rr
            hr_time = time_axis[peaks[1 : 1 + valid_rr.size]]

    ecg_svg = _line_svg(
        time_axis,
        ecg,
        stroke="#0d6efd",
        title="Raw ECG with detected peaks",
        x_label="Time (s)",
        y_label=f"Amplitude ({ecg_unit})",
        marker_x=time_axis[peaks] if peaks.size else np.array([]),
        marker_y=ecg[peaks] if peaks.size else np.array([]),
    )

    # Close-up window (about 4 seconds) centered on typical detected R-peaks.
    # Falls back to recording midpoint if no peaks are available.
    closeup_window_sec = 4.0
    if peaks.size > 0:
        center_idx = int(np.median(peaks))
        closeup_anchor = "median R-peak"
    else:
        center_idx = ecg.size // 2
        closeup_anchor = "recording midpoint"
    half_window = int((closeup_window_sec * sampling_rate) / 2)
    start_idx = max(center_idx - half_window, 0)
    end_idx = min(center_idx + half_window, ecg.size)
    closeup_time = time_axis[start_idx:end_idx]
    closeup_ecg = ecg[start_idx:end_idx]

    closeup_peak_mask = (peaks >= start_idx) & (peaks < end_idx)
    closeup_peaks = peaks[closeup_peak_mask] if peaks.size else np.array([], dtype=int)
    closeup_marker_x = time_axis[closeup_peaks] if closeup_peaks.size else np.array([])
    closeup_marker_y = ecg[closeup_peaks] if closeup_peaks.size else np.array([])

    ecg_closeup_svg = _line_svg(
        closeup_time,
        closeup_ecg,
        stroke="#0d6efd",
        title=f"ECG close-up (~{closeup_window_sec:.0f}s around {closeup_anchor})",
        x_label="Time (s)",
        y_label=f"Amplitude ({ecg_unit})",
        marker_x=closeup_marker_x,
        marker_y=closeup_marker_y,
    )
    hr_svg = _line_svg(
        hr_time,
        hr_values,
        stroke="#198754",
        title="Heart rate over time (BPM)",
        x_label="Time (s)",
        y_label="BPM",
    )
    rr_hist_svg = _hist_svg(
        rr_intervals, bins=20, title="RR-interval histogram (seconds)"
    )

    channel_colors = [
        "#0d6efd",
        "#198754",
        "#fd7e14",
        "#6f42c1",
        "#dc3545",
        "#20c997",
        "#0dcaf0",
        "#6c757d",
    ]
    channel_plot_cards: list[str] = []
    native_rate_note_needed = False
    for spec in channel_specs:
        signal = cast(np.ndarray, spec["signal"])
        fs = cast(float, spec["fs"])
        if fs <= 0 or signal.size == 0:
            continue
        native_fs = native_fs_by_label.get(str(spec["label"]), fs)
        plotted_signal = signal
        plotted_fs = fs
        if native_fs > 0 and native_fs < fs:
            stride = max(int(round(fs / native_fs)), 1)
            plotted_signal = signal[::stride]
            plotted_fs = fs / stride
            native_rate_note_needed = True

        t = np.arange(plotted_signal.size, dtype=float) / plotted_fs
        spec_index = cast(int, spec["index"])
        color = channel_colors[spec_index % len(channel_colors)]
        svg = _line_svg(
            t,
            plotted_signal,
            stroke=color,
            title=(
                f"Channel {spec_index}: {spec['label']} "
                f"({spec['unit']}), fs={plotted_fs:.2f} Hz"
            ),
            x_label="Time (s)",
            y_label=f"Amplitude ({spec['unit']})",
        )
        fs_note = (
            f"Sampling rate: {plotted_fs:.2f} Hz"
            if abs(plotted_fs - fs) < 1e-9
            else f"Sampling rate: {plotted_fs:.2f} Hz (native view; EDF stored at {fs:.2f} Hz)"
        )
        channel_plot_cards.append(
            '<div class="card">'
            f"<h2>Channel {spec_index} · {escape(str(spec['label']))}</h2>"
            f'<div class="muted">Unit: {escape(str(spec["unit"]))} · '
            f"{fs_note} · Samples: {plotted_signal.size}</div>"
            f"{svg}</div>"
        )

    all_channel_plots_html = "".join(channel_plot_cards)

    hr_meta = (
        sidecar_info.get("HeartRateEstimation")
        if isinstance(sidecar_info, dict)
        else {}
    )

    duration_sec = ecg.size / sampling_rate
    quality_status = (
        hr_meta.get("Status", "unknown") if isinstance(hr_meta, dict) else "unknown"
    )
    quality_reason = (
        hr_meta.get("Reason", "unknown") if isinstance(hr_meta, dict) else "unknown"
    )
    avg_hr = (
        sidecar_info.get("AverageHeartRateBPM")
        if isinstance(sidecar_info, dict)
        else None
    )

    report_dir = _physio_report_dir(output_folder, converted)

    report_path = report_dir / _physio_report_name(converted)
    task = converted.task or ""

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>PRISM Physio Report - {escape(converted.subject)} {escape(task)}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 20px; color: #212529; background: #f8f9fa; }}
    .card {{ background: #fff; border: 1px solid #dee2e6; border-radius: 10px; padding: 14px 16px; margin-bottom: 14px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }}
    .k {{ font-size: 12px; color: #6c757d; }}
    .v {{ font-size: 18px; font-weight: 600; }}
    .plot-svg {{ width: 100%; height: auto; display: block; }}
    .plot-empty {{ padding: 14px; border: 1px dashed #adb5bd; color: #6c757d; background: #fff; border-radius: 8px; }}
    h1 {{ margin: 0 0 8px 0; font-size: 22px; }}
    h2 {{ margin: 0 0 8px 0; font-size: 16px; }}
    .muted {{ color: #6c757d; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>PRISM Physiological Report</h1>
    <div class="muted">Generated: {escape(generated_at)} · Source: {escape(edf_path.name)}</div>
    <div class="muted">PRISM extends BIDS with additional schemas while preserving BIDS compatibility.</div>
  </div>

  <div class="card grid">
    <div><div class="k">Subject</div><div class="v">{escape(converted.subject)}</div></div>
    <div><div class="k">Session</div><div class="v">{escape(converted.session or "n/a")}</div></div>
    <div><div class="k">Task</div><div class="v">{escape(task or "n/a")}</div></div>
    <div><div class="k">ECG Channel</div><div class="v">{escape(ecg_label)}</div></div>
    <div><div class="k">Sampling Rate</div><div class="v">{sampling_rate:.2f} Hz</div></div>
    <div><div class="k">Duration</div><div class="v">{duration_sec:.1f} s</div></div>
    <div><div class="k">Detected Peaks</div><div class="v">{int(peaks.size)}</div></div>
    <div><div class="k">Average HR</div><div class="v">{escape(str(avg_hr)) if avg_hr is not None else "not estimated"}</div></div>
    <div><div class="k">HR Quality Status</div><div class="v">{escape(str(quality_status))}</div></div>
    <div><div class="k">HR Quality Reason</div><div class="v">{escape(str(quality_reason))}</div></div>
  </div>

  <div class="card"><h2>Raw ECG + R-Peaks</h2>{ecg_svg}</div>
    <div class="card"><h2>ECG Close-up + R-Peaks</h2>{ecg_closeup_svg}</div>
  <div class="card"><h2>Heart Rate Over Time</h2>{hr_svg}</div>
  <div class="card"><h2>RR-Interval Histogram</h2>{rr_hist_svg}</div>
        <div class="card"><h2>All Found Channels</h2><div class="muted">Per-channel overview from the converted EDF.{" Slower channels are shown in native-rate view when demux metadata is available." if native_rate_note_needed else ""}</div></div>
    {all_channel_plots_html}
</body>
</html>
"""
    report_path.write_text(html, encoding="utf-8")
    return report_path


def convert_physio_file(
    source_path: Path,
    output_dir: Path,
    *,
    parsed: dict,
    base_freq: float | None = None,
    log_callback: Callable[[str, str], None] | None = None,
    destination: str | None = None,
) -> ConvertedFile:
    """Convert a single physio file (Varioport .raw/.vpd) to PRISM format.

    This uses the existing convert_varioport function if available, otherwise
    just copies the file and creates a sidecar.
    """
    sub = parsed["sub"]
    ses = parsed["ses"]
    task = parsed["task"]
    ext = parsed["ext"]
    parsed_extra = str(parsed.get("extra") or "")

    folder = physio_target_folder(task, destination)
    # Build output path: output_dir/sub-XXX/[ses-YYY/]<physio|beh|func|eeg>/
    out_folder = output_dir / sub / ses / folder if ses else output_dir / sub / folder

    recording_label = _extract_recording_label_from_extra(parsed_extra) or "ecg"
    run = found[1] if (found := _RUN_IN_NAME.search(source_path.name)) else None
    base_name = _build_physio_base_name(sub, ses, task, recording_label, run)

    def _run_varioport(*, out_edf, out_json, bids_base=None):
        """Run convert_varioport (Type-7 retry), forwarding its stdout to log_callback."""
        try:
            from helpers.physio.convert_varioport import convert_varioport
        except ImportError:
            from app.helpers.physio.convert_varioport import convert_varioport

        kwargs = dict(task_name=_task_label(task), base_freq=base_freq)
        if bids_base is not None:
            kwargs["bids_base"] = bids_base
        captured = io.StringIO()
        with redirect_stdout(captured):
            try:
                meta = convert_varioport(str(source_path), out_edf, out_json, **kwargs)
            except ValueError as e:
                if "Unsupported Varioport header type" not in str(e):
                    raise
                if log_callback:
                    log_callback(
                        "  ⚠️ Type-7 RAW detected. Retrying with experimental multiplexed decoder (QC required).",
                        "warning",
                    )
                meta = convert_varioport(
                    str(source_path), out_edf, out_json, allow_raw_multiplexed=True, **kwargs
                )
        if log_callback:
            for raw_line in captured.getvalue().splitlines():
                if raw_line.strip():
                    log_callback(f"    {raw_line.strip()}", "info")
        return meta

    output_files = []

    try:
        if folder != "physio":
            # Task-bound: BIDS tsv.gz + flat sidecar in the chosen folder (no EDF file is written).
            if ext == "edf":
                from src.physio_bids import edf_to_bids_physio

                output_files = edf_to_bids_physio(
                    source_path,
                    out_folder,
                    "_".join(p for p in (sub, ses, task) if p),
                    recording_label,
                )
            else:
                out_folder.mkdir(parents=True, exist_ok=True)
                _run_varioport(out_edf="", out_json="", bids_base=out_folder / base_name)
                output_files = sorted(out_folder.glob(f"{base_name}.*"))
            return ConvertedFile(
                source_path=source_path,
                output_files=output_files,
                modality="physio",
                subject=sub,
                session=ses,
                task=task,
                success=True,
                target_folder=folder,
            )
        out_folder.mkdir(parents=True, exist_ok=True)
        # Try to use the Varioport converter for .raw/.vpd
        # Note: parse_bids_filename stores extension without leading dot
        if ext in ("raw", "vpd"):
            try:
                out_edf = out_folder / f"{base_name}.edf"
                out_json = out_folder / f"{base_name}.json"

                conversion_meta = _run_varioport(out_edf=str(out_edf), out_json=str(out_json))

                avg_hr: Any = None
                hr_est: dict[str, Any] = {}
                if isinstance(conversion_meta, dict):
                    avg_hr = conversion_meta.get("AverageHeartRateBPM")
                    hr_est = conversion_meta.get("HeartRateEstimation") or {}

                if out_edf.exists():
                    output_files.append(out_edf)
                if out_json.exists():
                    output_files.append(out_json)

                if avg_hr is not None:
                    if log_callback:
                        log_callback(f"  ❤️ Average heart rate: {avg_hr} bpm", "info")
                        task_warning = hr_est.get("TaskPlausibilityWarning")
                        if task_warning:
                            log_callback(
                                "  ⚠️ Task label plausibility warning: HR is signal-valid but outside expected range for this task label.",
                                "warning",
                            )
                else:
                    if log_callback:
                        reason = hr_est.get("Reason", "insufficient ECG confidence")
                        log_callback(
                            f"  ℹ️ Average heart rate not estimated ({reason}).",
                            "warning",
                        )

            except ImportError as ie:
                # Fallback: just copy file and create minimal sidecar
                if log_callback:
                    log_callback(
                        f"  ⚠️ Cannot convert RAW to EDF: {ie}. Missing a package? Run the setup script again",
                        "warning",
                    )
                    log_callback(
                        f"  ℹ️ Copying {ext.upper()} file without conversion.",
                        "info",
                    )
                fallback_name = _build_physio_base_name(sub, ses, task, "unconverted", run)
                out_data = out_folder / f"{fallback_name}.{ext}"
                out_json = out_folder / f"{fallback_name}.json"

                shutil.copy2(source_path, out_data)
                _create_physio_sidecar(
                    source_path,
                    out_json,
                    task_name=task,
                    sampling_rate=base_freq,
                )

                output_files.extend([out_data, out_json])
        else:
            # For .edf or other formats already in physio-compatible format
            out_data = out_folder / f"{base_name}.{ext}"
            out_json = out_folder / f"{base_name}.json"

            shutil.copy2(source_path, out_data)

            # Extract metadata if it's an EDF file
            edf_meta = {}
            if ext == "edf":
                edf_meta = _extract_edf_metadata(source_path)

            _create_physio_sidecar(
                source_path,
                out_json,
                task_name=task,
                sampling_rate=base_freq,
                extra_meta=edf_meta,
            )
            output_files.extend([out_data, out_json])

        return ConvertedFile(
            source_path=source_path,
            output_files=output_files,
            modality="physio",
            subject=sub,
            session=ses,
            task=task,
            success=True,
        )

    except Exception as e:
        return ConvertedFile(
            source_path=source_path,
            output_files=[],
            modality="physio",
            subject=sub,
            session=ses,
            task=task,
            success=False,
            error=str(e),
        )


def convert_generic_file(
    source_path: Path,
    output_dir: Path,
    *,
    parsed: dict,
    target_modality: str = "extra",
) -> ConvertedFile:
    """Organize a generic file into PRISM structure by copying it.

    Args:
        source_path: Path to source file
        output_dir: Path to output dataset root
        parsed: Parsed BIDS components
        target_modality: Modality folder name (e.g., 'survey', 'anat', 'func')
    """
    sub = parsed["sub"]
    ses = parsed["ses"]
    task = parsed["task"]
    ext = parsed["ext"]
    extra = parsed["extra"]

    # Build output path: output_dir/sub-XXX/[ses-YYY/]modality/
    if ses:
        out_folder = output_dir / sub / ses / target_modality
    else:
        out_folder = output_dir / sub / target_modality
    out_folder.mkdir(parents=True, exist_ok=True)

    # Build BIDS filename
    parts = [sub]
    if ses:
        parts.append(ses)
    parts.append(task)
    extra_parts = []
    if extra:
        extra_parts = extra.lstrip("_").split("_")
        # Events files belong in func/, but their BIDS suffix is `events`, not
        # `bold`. Drop a previously appended bold suffix when re-organizing.
        if target_modality == "func" and "events" in extra_parts:
            extra_parts = [part for part in extra_parts if part != "bold"]
        parts.append("_".join(extra_parts))

    # Add suffix based on modality if not already in extra
    suffix_map = {
        "survey": "survey",
        "biometrics": "biometrics",
        "physio": "physio",
        "anat": "T1w",
        "func": "bold",
    }

    suffix = suffix_map.get(target_modality, target_modality)
    if target_modality == "func" and "events" in extra_parts:
        suffix = "events"

    # Check if suffix is already present in the parts
    suffix_already_present = False
    for p in parts:
        if p == suffix or p.endswith(f"_{suffix}") or p.endswith(f"-{suffix}"):
            suffix_already_present = True
            break

    if not suffix_already_present:
        parts.append(suffix)

    base_name = "_".join(parts)
    out_data = out_folder / f"{base_name}.{ext}"

    try:
        shutil.copy2(source_path, out_data)

        # Create a minimal sidecar if it's a data file (not already a json)
        output_files = [out_data]
        if ext != "json":
            out_json = out_folder / f"{base_name}.json"
            sidecar = {
                "Metadata": {
                    "SourceFile": source_path.name,
                    "OrganizedBy": "prism batch organizer",
                }
            }
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(sidecar, f, indent=2)
            output_files.append(out_json)

        return ConvertedFile(
            source_path=source_path,
            output_files=output_files,
            modality=target_modality,
            subject=sub,
            session=ses,
            task=task,
            success=True,
        )
    except Exception as e:
        return ConvertedFile(
            source_path=source_path,
            output_files=[],
            modality=target_modality,
            subject=sub,
            session=ses,
            task=task,
            success=False,
            error=str(e),
        )


def _check_task_bound_physio(files, modality_filter, physio_destination) -> None:
    if modality_filter not in ("all", "physio") or physio_destination in PHYSIO_TASK_DESTINATIONS:
        return
    task_bound = [
        f.name
        for f in files
        if f.suffix.lower() in PHYSIO_EXTENSIONS and (parse_bids_filename(f.name) or {}).get("task")
    ]
    if task_bound:
        raise PhysioDestinationError(
            "These physio files have a task and need a destination "
            f"({', '.join(PHYSIO_TASK_DESTINATIONS)}): {', '.join(task_bound)}"
        )


def check_physio_destination(
    source_folder: Path | str, modality_filter: str = "all", physio_destination: str | None = None
) -> None:
    """Raise PhysioDestinationError if the folder has task-bound physio files but no destination.

    Same rule as the pre-scan in batch_convert_folder; writes nothing.
    """
    files = [f for f in sorted(Path(source_folder).iterdir()) if f.is_file()]
    _check_task_bound_physio(files, modality_filter, physio_destination)


def _file_target(file_path: Path, modality_filter: str) -> tuple[str, str | None, str]:
    """(extension, detected modality, modality of the output folder) of one raw file."""
    ext = file_path.suffix.lower()
    # Handle double extensions that Path.suffix can't see on its own
    for double in (".nii.gz", ".tsv.gz"):
        if file_path.name.lower().endswith(double):
            ext = double
    # A specific modality is a generic copy, except physio itself
    if modality_filter not in ("all", "physio"):
        return ext, "generic", modality_filter
    modality = detect_modality(ext)
    return ext, modality, modality if modality is not None else "generic"


def map_file_names(
    files: list[tuple[str, str]], project_root: Path, *, session_rule: bool, of_maps: set[int] | None = None
) -> tuple[dict[int, str], list[str]]:
    """The participant of each ``(file name, output modality)`` under the project's code maps.

    Returns ({index: name with the participant}, notes) for every file that now names a participant of a
    map; an index that is missing keeps its name (no maps, or not a ``sub-`` name). Raises before anything
    is written: an unlisted code, a file without a map for its modality in a project that has maps, or two
    codes whose files could overwrite each other. ``session_rule``: the written session is the project's.
    """
    participants_of_maps = project_map_participants(project_root)
    maps_by_modality: dict[str, ProjectCodeMaps | None] = {}
    rows: dict[str, list[tuple[int, dict, str | None]]] = {}
    runs = ImportRuns(project_root if session_rule else None)  # a renamed file already carries its written run
    run_in_name: dict[int, tuple[str, str | None]] = {}  # index -> (label in the name, written run)
    for index, (name, modality) in enumerate(files):
        parsed = parse_bids_filename(name)
        if not parsed:
            continue
        if modality not in maps_by_modality:
            maps_by_modality[modality] = ProjectCodeMaps.open(project_root, modality)
        session = (parsed["ses"] or "").removeprefix("ses-")
        if session_rule:
            try:  # a file with an unusable session is skipped later, under its mapped name
                session = resolve_import_session(project_root, session)[0] or session
            except SessionMapError:
                pass
        written_session = session.removeprefix("ses-") or None
        if found := _RUN_IN_NAME.search(name):
            try:
                run_in_name[index] = (found[1], runs.resolve(found[1], written_session) if session_rule else found[1])
            except RunMapError as exc:  # reported like a code map problem: the callers know that one
                raise CodeMapError(f"{name}: {exc}") from exc
        rows.setdefault(modality, []).append((index, parsed, written_session))
    try:
        runs.check()
    except RunMapError as exc:
        raise CodeMapError(str(exc)) from exc

    unknown: list[str] = []
    resolved: list[tuple[int, str, dict, str | None, str]] = []
    for modality, entries in rows.items():
        maps = maps_by_modality[modality]
        if maps is None:
            if participants_of_maps is None:
                continue
            foreign = sorted({p["sub"][4:] for _, p, _ in entries if p["sub"].casefold() not in participants_of_maps})
            if foreign:
                raise CodeMapError(
                    f"The project has code maps but none for {modality} files: {', '.join(foreign)}. Add "
                    f"code/mapping/{modality}_code_map.tsv or leave these files out. Nothing was written."
                )
            resolved += [(i, modality, p, ses, p["sub"]) for i, p, ses in entries]
            continue
        tasks = {p["task"][5:] for _, p, _ in entries if p["task"]}
        for code_map in maps.maps:  # else a miswritten task map is silently passed over
            for task in tasks:
                if code_map.task and code_map.task != task and code_map.task.lower() == task.lower():
                    raise CodeMapError(f"Code map {code_map.name}: the task is written task-{task}; rename the file.")
        try:
            participants = maps.resolve_all(
                [
                    (p["sub"][4:], [p["task"][5:]] if p["task"] else [], ses, run_in_name.get(i, (None, None))[1])
                    for i, p, ses in entries
                ],
                keep_targets=True,
            )
        except UnknownCodeError as exc:
            unknown += exc.codes
            continue
        resolved += [(i, modality, p, ses, sub) for (i, p, ses), sub in zip(entries, participants)]
    if unknown:
        raise UnknownCodeError(unknown)

    names: dict[int, str] = {}
    for index, (label, written) in run_in_name.items():  # the written run replaces the source label in the name
        if written != label:
            names[index] = _RUN_IN_NAME.sub(f"_run-{written}", files[index][0], count=1)
    codes_by_output: dict[tuple, str] = {}
    for index, modality, parsed, session, participant in resolved:
        names[index] = participant + names.get(index, files[index][0])[len(parsed["sub"]):]
        code = parsed["sub"].lower()
        # Not the rest of the name: converters add suffixes themselves, so different names can meet in one file
        key = (modality, participant, session, (parsed["task"] or "").lower(), run_in_name.get(index, (None, None))[1])
        if of_maps is not None:
            of_maps.add(index)
        if codes_by_output.setdefault(key, code) != code:
            raise CodeMapError(
                f"Two codes lead to one participant, session and task ({names[index]}); their files could "
                "overwrite each other. Nothing was written."
            )
    return names, [note for maps in maps_by_modality.values() if maps for note in maps.notes()]


def _apply_code_maps(
    files: list[Path], project_root: Path, modality_filter: str, copies: Path
) -> tuple[list[Path], set[Path], list[str]]:
    """``map_file_names`` for raw files, before anything is converted.

    A renamed file is replaced by a copy in ``copies`` that carries the participant in its name, so no later
    step (output names, sidecars, logs, reports) sees the code. Returns (files, those of a map, notes).
    """
    try:
        from helpers.physio.convert_varioport import _find_companion_definition_file
    except ImportError:
        from app.helpers.physio.convert_varioport import _find_companion_definition_file

    targets = [_file_target(f, modality_filter)[2] for f in files]
    of_maps: set[int] = set()  # the others are only renamed for their run: the subject rewrite still applies
    names, notes = map_file_names(
        [(f.name, "extra" if target == "generic" else target) for f, target in zip(files, targets)],
        project_root,
        session_rule=True,
        of_maps=of_maps,
    )
    result = list(files)
    for index, name in names.items():
        file_path = files[index]
        if name == file_path.name:
            continue
        folder = copies / str(index)
        folder.mkdir()
        result[index] = Path(shutil.copy2(file_path, folder / name))
        # Varioport reads its channel definitions from a .def; its name may hold the code too
        definition = _find_companion_definition_file(file_path)
        if definition:
            shutil.copy2(definition, folder / (Path(name).stem + ".def"))
    return result, {result[index] for index in of_maps}, notes


def batch_convert_folder(
    source_folder: Path | str,
    output_folder: Path | str,
    *,
    physio_sampling_rate: float | None = None,
    generate_physio_reports: bool = False,
    modality_filter: str = "all",
    log_callback: Callable | None = None,
    cancel_check: Callable[[], bool] | None = None,
    dry_run: bool = False,
    physio_destination: str | None = None,
    project_root: Path | str | None = None,
) -> BatchConvertResult:
    """Batch convert all supported files from a flat folder structure.

    Args:
        source_folder: Path to folder containing raw data files
        output_folder: Path to output PRISM dataset folder
        physio_sampling_rate: Optional sampling rate override for physio files
        generate_physio_reports: Generate per subject/session HTML physio reports
        modality_filter: Which modalities to process ("all" or "physio")
        log_callback: Optional callback for logging messages: log_callback(message, level)
                      where level is "info", "success", "warning", or "error"
        physio_destination: "beh", "func" or "eeg"; required when a physio file has a task-
                            entity (task-free physio always goes to physio/)
        project_root: Project whose session rule and code maps apply (default: output_folder)

    Returns:
        BatchConvertResult with details of all conversions

    Raises:
        PhysioDestinationError (a ValueError): task-bound physio files but no physio_destination (nothing is written)
        CodeMapError (a ValueError): a code no map lists, or two codes for one file (nothing is written)
    """

    def log(msg: str, level: str = "info"):
        if log_callback:
            log_callback(msg, level)

    source_folder = Path(source_folder)
    output_folder = Path(output_folder)

    result = BatchConvertResult(
        source_folder=source_folder,
        output_folder=output_folder,
    )

    log(f"📂 Scanning source folder: {source_folder.name}", "info")
    if dry_run:
        log("🧪 DRY RUN MODE - No files will be written", "info")

    # Find all supported files
    all_extensions = set()
    if modality_filter in ("all", "physio"):
        all_extensions.update(PHYSIO_EXTENSIONS)
    if modality_filter not in ("all", "physio"):
        # If a specific modality is requested that isn't physio,
        # we assume it's a generic copy operation
        all_extensions.update(GENERIC_EXTENSIONS)
        all_extensions.update(PHYSIO_EXTENSIONS)

    # Collect files first to get total count
    files_to_process = []
    for file_path in sorted(source_folder.iterdir()):
        if not file_path.is_file():
            continue
        ext = file_path.suffix.lower()
        # Handle double extensions that Path.suffix can't see on its own
        if file_path.name.lower().endswith(".nii.gz"):
            ext = ".nii.gz"
        elif file_path.name.lower().endswith(".tsv.gz"):
            ext = ".tsv.gz"

        if modality_filter == "all":
            if ext in PHYSIO_EXTENSIONS or ext in GENERIC_EXTENSIONS:
                files_to_process.append(file_path)
        elif ext in all_extensions:
            files_to_process.append(file_path)

    _check_task_bound_physio(files_to_process, modality_filter, physio_destination)

    project_root = Path(project_root) if project_root else output_folder
    copies = tempfile.TemporaryDirectory(prefix="prism_code_maps_")  # also removed when this call raises
    files_to_process, mapped_files, notes = _apply_code_maps(
        files_to_process, project_root, modality_filter, Path(copies.name)
    )
    for note in notes:
        result.warnings.append(note)
        log(note, "info")

    # Created only after the pre-scans above can no longer raise.
    # A dry run converts into a throw-away staging folder, so nothing lands in the real output folder.
    staging = Path(tempfile.mkdtemp(prefix="prism_dry_run_")) if dry_run else None
    work_folder = staging or output_folder

    log(f"📋 Found {len(files_to_process)} files to process", "info")
    written: set[Path] = set()  # data files of this run (a data file's own .json is not one)

    for idx, file_path in enumerate(files_to_process, 1):
        if cancel_check and cancel_check():
            log("⏹️ Conversion cancelled before processing next file", "warning")
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
            return result

        # Parse filename
        parsed = parse_bids_filename(file_path.name)
        if not parsed:
            msg = f"Invalid filename pattern. Expected: sub-XXX_ses-YYY_task-ZZZ.{ext}"
            result.skipped.append((file_path, msg))
            log(
                f"⏭️  [{idx}/{len(files_to_process)}] Skipped: {file_path.name} - {msg}",
                "warning",
            )
            continue

        raw_session = parsed.get("ses") or ""
        try:  # the project's Timepoints decide the session name
            target, warning = resolve_import_session(
                project_root, raw_session[4:] if raw_session.startswith("ses-") else raw_session
            )
        except SessionMapError as exc:
            result.skipped.append((file_path, str(exc)))
            log(f"⏭️  [{idx}/{len(files_to_process)}] Skipped: {file_path.name} - {exc}", "warning")
            continue
        if target is not None:
            parsed = {**parsed, "ses": f"ses-{target}"}
        if warning:
            result.warnings.append(f"{file_path.name}: {warning}")
            log(f"⚠️  {file_path.name}: {warning}", "warning")

        subject_label = parsed.get("sub", "unknown")
        session_label = parsed.get("ses") or "nosession"
        task_label = parsed.get("task", "unknown")
        log(
            f"👤 Working on {subject_label} / {session_label} / {task_label}",
            "info",
        )

        # Detect modality and convert
        ext, modality, target_modality = _file_target(file_path, modality_filter)

        if not parsed["task"] and target_modality != "physio":
            msg = "No task- entity: only physio files may omit it"
            result.skipped.append((file_path, msg))
            log(f"⏭️  [{idx}/{len(files_to_process)}] Skipped: {file_path.name} - {msg}", "warning")
            continue

        log(
            f"🔄 [{idx}/{len(files_to_process)}] Processing: {file_path.name} ({target_modality})",
            "info",
        )

        if target_modality == "physio":
            converted = convert_physio_file(
                file_path,
                work_folder,
                parsed=parsed,
                base_freq=physio_sampling_rate,
                log_callback=log_callback,
                destination=physio_destination,
            )
        elif modality == "generic" or modality_filter not in ("all", "physio"):
            converted = convert_generic_file(
                file_path,
                work_folder,
                parsed=parsed,
                target_modality=(
                    target_modality if target_modality != "generic" else "extra"
                ),
            )
        else:
            msg = f"Unknown modality for extension: {ext}"
            result.skipped.append((file_path, msg))
            log(
                f"⏭️  [{idx}/{len(files_to_process)}] Skipped: {file_path.name} - {msg}",
                "warning",
            )
            continue

        if staging is not None:  # report the paths the real run would write
            converted.output_files = [output_folder / f.relative_to(staging) for f in converted.output_files]
        converted.mapped = file_path in mapped_files
        if converted.success and converted.output_files:
            data_file = converted.output_files[0]
            if data_file in written:  # e.g. two session labels that are one session in this project
                result.conflicts.append(FileConflict(data_file, file_path, "different"))
            written.add(data_file)
        result.converted.append(converted)

        if converted.success:
            # Track file existence for dry-run reporting
            if dry_run and converted.output_files:
                files_exist = sum(1 for f in converted.output_files if f.exists())
                result.existing_files += files_exist
                result.new_files += len(converted.output_files) - files_exist

            if dry_run:
                # In dry run, show what would be created
                if converted.output_files:
                    output_paths = ", ".join([f.name for f in converted.output_files])
                    log(
                        f"✅ [{idx}/{len(files_to_process)}] Would create: {file_path.name} → {converted.modality}/ ({output_paths})",
                        "success",
                    )
                else:
                    log(
                        f"✅ [{idx}/{len(files_to_process)}] Would process: {file_path.name} → {converted.modality}/",
                        "success",
                    )
            else:
                log(
                    f"✅ [{idx}/{len(files_to_process)}] Success: {file_path.name} → {converted.modality}/",
                    "success",
                )

            if (
                not dry_run
                and generate_physio_reports
                and target_modality == "physio"
                and converted.output_files
            ):
                try:
                    report_path = _generate_physio_html_report(
                        converted=converted,
                        output_folder=output_folder,
                    )
                    if report_path is not None:
                        log(
                            f"   🧾 Physio report: {report_path.relative_to(output_folder)}",
                            "info",
                        )
                    elif not any(f.suffix == ".edf" for f in converted.output_files):
                        log("   ℹ️ No physio report for BIDS .tsv.gz output", "info")
                except Exception as report_error:
                    log(
                        f"   ⚠️ Physio report generation failed: {report_error}",
                        "warning",
                    )
        else:
            log(
                f"❌ [{idx}/{len(files_to_process)}] Error: {file_path.name} - {converted.error}",
                "error",
            )

    # Summary
    log("", "info")
    if dry_run:
        log("🧪 DRY RUN SUMMARY:", "info")
        log(f"   ✅ Would organize: {result.success_count} files", "success")
        log(f"   📄 New files: {result.new_files}", "info")
        log(
            f"   📋 Existing files (will be overwritten): {result.existing_files}",
            "warning",
        )
    else:
        log("📊 Conversion complete:", "info")
        log(f"   ✅ Successful: {result.success_count}", "success")
    if result.error_count > 0:
        log(f"   ❌ Errors: {result.error_count}", "error")
    if result.skipped:
        log(f"   ⏭️  Skipped: {len(result.skipped)}", "warning")
    if result.conflicts:
        log(f"   ⚠️  Conflicts: {len(result.conflicts)}", "warning")
    if dry_run:
        log("💡 Run 'Copy to Project' when you're ready to execute.", "info")

    # Update participants.tsv with all participant IDs found in converted files
    if not dry_run and result.success_count > 0:
        participant_ids = {
            conv.subject for conv in result.converted if conv.success and conv.subject
        }

        if participant_ids:
            try:
                # Import the utility function
                try:
                    from src.utils.io import update_participants_tsv
                except ImportError:
                    # Fallback if running from different location
                    try:
                        from utils.io import update_participants_tsv
                    except ImportError:
                        update_participants_tsv = None

                if update_participants_tsv:
                    update_participants_tsv(
                        output_folder,
                        participant_ids,
                        log_fn=lambda msg: log(msg, "info"),
                    )
            except Exception as e:
                log(f"⚠️  Could not update participants.tsv: {e}", "warning")

    if not dry_run and result.success_count > 0:
        from src.modality_versions import pin_after_import

        pin_after_import(output_folder)

    if staging is not None:
        shutil.rmtree(staging, ignore_errors=True)
    copies.cleanup()
    return result


def create_dataset_description(
    output_folder: Path,
    *,
    name: str = "Converted Dataset",
    description: str = "Dataset converted from raw physio files",
) -> Path:
    """Create a dataset_description.json file for the output dataset following BIDS v1.10.1."""
    desc = {
        "Name": name,
        "BIDSVersion": "1.10.1",
        "DatasetType": "raw",
        "Description": description,
        "Authors": [],
        "GeneratedBy": [
            {
                "Name": "PRISM Batch Converter",
                "Version": "1.1.1",
                "Description": "Automated conversion from raw physiological files to BIDS/PRISM structure.",
            }
        ],
        "HEDVersion": "8.2.0",
    }

    from src.dataset_description import write_dataset_description

    # mirror=False: the default name above is a placeholder, not the project's name
    return write_dataset_description(output_folder, desc, mirror=False)


# CLI interface
if __name__ == "__main__":
    import argparse
    import sys

    # The summary below prints emoji; piped output on Windows is cp1252 and would crash.
    for _stream in (sys.stdout, sys.stderr):
        cast(io.TextIOWrapper, _stream).reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Batch convert physio data from flat folder to PRISM format"
    )
    parser.add_argument(
        "source",
        type=Path,
        help="Source folder containing raw files (flat structure)",
    )
    parser.add_argument(
        "output",
        type=Path,
        help="Output folder for PRISM dataset",
    )
    parser.add_argument(
        "--sampling-rate",
        type=float,
        help="Override sampling rate for physio files",
    )
    parser.add_argument(
        "--modality",
        choices=["all", "physio"],
        default="all",
        help="Which modalities to convert (default: all)",
    )
    parser.add_argument(
        "--physio-reports",
        action="store_true",
        help="Generate per subject/session HTML physio reports under derivatives/physio",
    )
    parser.add_argument(
        "--destination",
        choices=list(PHYSIO_TASK_DESTINATIONS),
        help="Folder for physio files that have a task (beh, func or eeg)",
    )
    parser.add_argument(
        "--dataset-name",
        default="Converted Dataset",
        help="Name for dataset_description.json",
    )

    args = parser.parse_args()

    try:
        check_physio_destination(args.source, args.modality, args.destination)
    except PhysioDestinationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(2)

    print(f"Converting files from: {args.source}")
    print(f"Output folder: {args.output}")
    print()

    # Create output folder
    args.output.mkdir(parents=True, exist_ok=True)

    # Run conversion
    result = batch_convert_folder(
        args.source,
        args.output,
        physio_sampling_rate=args.sampling_rate,
        generate_physio_reports=args.physio_reports,
        modality_filter=args.modality,
        physio_destination=args.destination,
    )

    # Create dataset description
    create_dataset_description(args.output, name=args.dataset_name)

    # Print summary
    print(f"✅ Successfully converted: {result.success_count} files")
    if result.error_count > 0:
        print(f"❌ Errors: {result.error_count} files")
    if result.skipped:
        print(f"⏭️  Skipped: {len(result.skipped)} files")
        for path, reason in result.skipped:
            print(f"   - {path.name}: {reason}")

    print()
    for conv in result.converted:
        status = "✅" if conv.success else "❌"
        print(f"{status} {conv.source_path.name} → {conv.modality}/")
        if conv.error:
            print(f"   Error: {conv.error}")
