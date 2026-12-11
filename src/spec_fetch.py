"""Fetch tagged releases of prism-specification into a per-user cache.

Only data is taken from a release: the modality schemas, the term registry and the mappings. Never code, and
never the rules (entities.schema.json): a new kind of data still needs a Studio release.
Top-level imports are stdlib only: scripts/sync_specification.py loads this file by path.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPOSITORY = "MRI-Lab-Graz/prism-specification"
_TAG = re.compile(r"v\d+\.\d+\.\d+")
_VERSION_FILE = re.compile(r"\d+\.\d+\.\d+\.schema\.json")
_MAX_ARCHIVE = 64 * 1024 * 1024
_MAX_UNPACKED = 64 * 1024 * 1024
_REPO = Path(__file__).resolve().parents[1]


class SpecFetchError(Exception):
    """A release could not be fetched or used."""


class NeedsNewerStudio(SpecFetchError):
    """The release says it needs a newer PRISM Studio than this one."""


def archive_url(tag: str) -> str:
    if not _TAG.fullmatch(tag):
        raise ValueError(f"not a release tag like v1.0.0: {tag!r}")
    return f"https://github.com/{REPOSITORY}/archive/refs/tags/{tag}.tar.gz"


def extract(archive: Path, dest: Path) -> Path:
    """Unpack a GitHub tag archive into dest and return its single top folder.

    Every member is validated first and written by hand (no tarfile.extract): regular
    files and folders only, relative paths without `..`, one top folder `prism-specification-*`.
    """
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        tops = set()
        for m in members:
            parts = Path(m.name).parts
            if m.name.startswith(("/", "\\")) or ".." in parts or not parts:
                raise ValueError(f"unsafe path in archive: {m.name!r}")
            if not (m.isreg() or m.isdir()):
                raise ValueError(f"archive member is not a plain file or folder: {m.name!r}")
            tops.add(parts[0])
        if len(tops) != 1 or not next(iter(tops)).startswith("prism-specification-"):
            raise ValueError(f"archive must hold one folder prism-specification-*, found {sorted(tops)}")
        if sum(m.size for m in members if m.isreg()) > _MAX_UNPACKED:
            raise ValueError("the archive unpacks to more than 64 MB")
        top = dest / next(iter(tops))
        for m in members:
            target = dest / m.name
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(tar.extractfile(m).read())
    return top


def download(tag: str, dest: Path, timeout: float = 60) -> Path:
    """Download the tagged archive (https://github.com only) and return the extracted folder."""
    url = archive_url(tag)
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - fixed https github.com URL
        data = response.read(_MAX_ARCHIVE + 1)
    if len(data) > _MAX_ARCHIVE:
        raise ValueError("archive is larger than 64 MB")
    archive = dest / "release.tar.gz"
    archive.write_bytes(data)
    return extract(archive, dest / "src")


def cache_root() -> Path:
    path = Path(os.environ.get("PRISM_SPEC_CACHE") or Path.home() / ".prism-studio" / "specification")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _version(tag: str) -> tuple[int, ...]:
    return tuple(int(part) for part in tag.lstrip("v").split("."))


def shipped_tag() -> str:
    """The tag of the specification that came with this installation."""
    roots = [_REPO] + ([Path(sys._MEIPASS)] if getattr(sys, "frozen", False) else [])  # type: ignore[attr-defined]
    for root in roots:
        lock = root / "specification.lock.json"
        if lock.is_file():
            return json.loads(lock.read_text(encoding="utf-8"))["tag"]
    raise SpecFetchError("specification.lock.json is missing from this installation")


def available_tags() -> list[str]:
    """The shipped tag and every cached one, oldest first."""
    cached = {p.name for p in cache_root().iterdir() if p.is_dir() and _TAG.fullmatch(p.name)}
    return sorted({shipped_tag(), *cached}, key=_version)


def newest_tag() -> str:
    return available_tags()[-1]


def release_dirs(tag: str) -> tuple[Path, Path, Path]:
    """(schemas, terms, mappings) of an available tag."""
    if tag == shipped_tag():
        from src.schema_manager import DEFAULT_SCHEMA_DIR
        from src.term_registry import mappings_root, terms_root

        return Path(DEFAULT_SCHEMA_DIR), terms_root(), mappings_root()
    if tag not in available_tags():
        raise SpecFetchError(f"specification {tag} is not downloaded")
    base = cache_root() / tag
    return base / "schemas", base / "terms", base / "mappings"


def _check_studio_version(release: Path, tag: str) -> None:
    from src import __version__

    path = release / "compatibility.json"
    if not path.is_file():
        return
    needed = json.loads(path.read_text(encoding="utf-8")).get("MinimumStudioVersion")
    if needed and _version(needed) > _version(__version__.split("-")[0]):
        raise NeedsNewerStudio(f"specification {tag} needs PRISM Studio {needed} or newer")


def _copy_json(source: Path, target: Path) -> None:
    json.loads(source.read_text(encoding="utf-8"))  # a file that does not parse spoils the whole release
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _assemble(release: Path, out: Path) -> None:
    """`out`: the shipped schemas with the release's modality schemas on top, plus its terms and mappings."""
    from src.schema_manager import DEFAULT_SCHEMA_DIR

    shipped = Path(DEFAULT_SCHEMA_DIR)
    shutil.copytree(shipped, out / "schemas")
    rules = json.loads((shipped / "stable" / "entities.schema.json").read_text(encoding="utf-8"))
    for name in rules.get("modalities", {}):  # only modalities this Studio knows
        stable = release / "schemas" / "stable" / f"{name}.schema.json"
        if stable.is_file():
            _copy_json(stable, out / "schemas" / "stable" / stable.name)
        for old in sorted((release / "schemas" / "archive" / name).glob("*.schema.json")):
            if _VERSION_FILE.fullmatch(old.name):
                _copy_json(old, out / "schemas" / "archive" / name / old.name)
    for folder in ("terms", "mappings"):
        (out / folder).mkdir()
        for path in sorted((release / folder).rglob("*.json")):
            _copy_json(path, out / folder / path.relative_to(release / folder))


def fetch_release(tag: str, timeout: float = 60) -> Path:
    """Download `tag` into the cache and return its folder. All or nothing: never a half-filled folder."""
    if not _TAG.fullmatch(tag):
        raise SpecFetchError(f"not a release tag like v1.0.0: {tag!r}")
    target = cache_root() / tag
    if target.is_dir():
        return target
    try:
        with tempfile.TemporaryDirectory(dir=cache_root(), prefix=".fetch-") as tmp:
            release = download(tag, Path(tmp), timeout=timeout)
            _check_studio_version(release, tag)
            _assemble(release, Path(tmp) / "out")
            try:
                os.replace(Path(tmp) / "out", target)
            except OSError:
                if not target.is_dir():  # otherwise another process was faster
                    raise
    except (OSError, ValueError, tarfile.TarError) as exc:
        raise SpecFetchError(f"cannot fetch specification {tag}: {exc}") from exc
    return target
