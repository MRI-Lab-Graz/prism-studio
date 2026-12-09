"""One exact-string map file: source label -> written label (letters and digits).

The session map and the run map are both this. Nothing is guessed or normalized here;
``normalize`` only turns a raw cell (NaN, spaces) into the string that is compared.
Standard library only: the validator imports it without pandas.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

TARGET = re.compile(r"[A-Za-z0-9]+")


def project_root(project_path: str | Path) -> Path:
    path = Path(project_path).expanduser()
    return path.parent if path.is_file() else path


class LabelMap:
    def __init__(
        self,
        file: Path,
        noun: str,
        name: str,
        error: type[ValueError],
        normalize: Callable[[object], str],
        not_mapped: Callable[[list[str]], Exception],
        guard: Callable[[str | Path], str | None] = lambda _project: None,
    ) -> None:
        self.guard = guard  # a message that stops every read (files are in the wrong place), or None
        self.file, self.noun, self.name = file, noun, name
        self.error, self.normalize, self.not_mapped = error, normalize, not_mapped

    def path(self, project_path: str | Path) -> Path:
        return project_root(project_path) / self.file

    def clean(self, mapping: object, where: str) -> dict[str, str]:
        if not isinstance(mapping, dict):
            raise self.error(f"{where} must be a JSON object of source label to {self.noun}")
        clean: dict[str, str] = {}
        for source, target in mapping.items():
            label = str(source).strip()
            if not label:
                raise self.error(f"{where} has an entry with an empty source label")
            if not isinstance(target, str) or not TARGET.fullmatch(target.strip()):
                raise self.error(
                    f"{where}: {self.noun} for {label!r} must be letters and digits only, got {target!r}"
                )
            clean[label] = target.strip()
        return clean

    def load(self, project_path: str | Path) -> dict[str, str]:
        if stop := self.guard(project_path):
            raise self.error(stop)
        path = self.path(project_path)
        if not path.is_file():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise self.error(f"{path} could not be read: {exc}") from exc
        return self.clean(raw, str(path))

    def save(self, project_path: str | Path, mapping: Mapping[str, str]) -> None:
        path = self.path(project_path)
        clean = self.clean(dict(mapping), str(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    def set(self, project_path: str | Path, entries: Mapping[str, str]) -> dict[str, str]:
        merged = self.load(project_path)
        merged.update(self.clean(dict(entries), "entries"))
        self.save(project_path, merged)
        return merged

    def remove(self, project_path: str | Path, labels: Iterable[str]) -> dict[str, str]:
        """Drop entries by exact source label; an unknown label changes nothing and raises."""
        current = self.load(project_path)
        wanted = [str(label).strip() for label in labels]
        unknown = [label for label in wanted if label not in current]
        if unknown:
            shown = ", ".join(repr(label) for label in unknown)
            raise self.error(f"Not in the {self.name} (labels match exactly): {shown}")
        remaining = {k: v for k, v in current.items() if k not in wanted}
        self.save(project_path, remaining)
        return remaining

    def unmapped(self, labels: Iterable[object], mapping: Mapping[str, str]) -> list[str]:
        """Labels without an entry, deduplicated, in order of first appearance.
        A blank label is reported as '' (it is never defaulted)."""
        missing: list[str] = []
        for raw in labels:
            label = self.normalize(raw)
            if label not in mapping and label not in missing:
                missing.append(label)
        return missing

    def apply(self, label: object, mapping: Mapping[str, str]) -> str:
        key = self.normalize(label)
        if key in mapping:
            return mapping[key]
        raise self.not_mapped([key])
