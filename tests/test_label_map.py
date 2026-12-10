"""LabelMap: the exact-string source -> written label file shared by the session map and the run map."""

from pathlib import Path

import pytest

from src.label_map import LabelMap


class MapError(ValueError):
    pass


class NotMapped(MapError):
    def __init__(self, labels):
        self.labels = list(labels)
        super().__init__(f"not mapped: {self.labels}")


def make() -> LabelMap:
    return LabelMap(Path("code") / "x.json", "x name", "x map", MapError, lambda v: str(v).strip(), NotMapped)


def test_round_trip_and_exact_strings(tmp_path):
    m = make()
    m.set(tmp_path, {"1": "a", "01": "b"})
    assert m.load(tmp_path) == {"1": "a", "01": "b"}
    assert m.apply("01", m.load(tmp_path)) == "b"


def test_missing_file_is_empty(tmp_path):
    assert make().load(tmp_path) == {}


def test_unmapped_is_reported_in_order_without_duplicates(tmp_path):
    assert make().unmapped(["b", "a", "b", " "], {"a": "1"}) == ["b", ""]


def test_apply_raises_the_given_error(tmp_path):
    with pytest.raises(NotMapped) as exc:
        make().apply("zz", {})
    assert exc.value.labels == ["zz"]


@pytest.mark.parametrize("entries", [{"": "a"}, {"s": "a-b"}, {"s": 3}])
def test_bad_entries_raise_and_write_nothing(tmp_path, entries):
    m = make()
    with pytest.raises(MapError):
        m.set(tmp_path, entries)
    assert not m.path(tmp_path).exists()


def test_remove_unknown_changes_nothing(tmp_path):
    m = make()
    m.set(tmp_path, {"a": "1"})
    with pytest.raises(MapError, match="Not in the x map"):
        m.remove(tmp_path, ["zz"])
    assert m.load(tmp_path) == {"a": "1"}
    assert m.remove(tmp_path, ["a"]) == {}


def test_atomic_write_leaves_no_temp_file(tmp_path):
    m = make()
    m.set(tmp_path, {"a": "1"})
    assert [p.name for p in m.path(tmp_path).parent.iterdir()] == ["x.json"]


def test_unreadable_file_raises(tmp_path):
    m = make()
    m.path(tmp_path).parent.mkdir(parents=True)
    m.path(tmp_path).write_text("{", encoding="utf-8")
    with pytest.raises(MapError, match="could not be read"):
        m.load(tmp_path)
