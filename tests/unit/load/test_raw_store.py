"""Tests for landing raw API payloads as JSON files under data/raw/{source}/{partition}.json."""

from pathlib import Path

import pytest

from egp_pipeline.load.raw_store import land, read

PAYLOAD = [{"date": "2024-01-02", "base": "EGP", "quote": "USD", "rate": 0.0324}]


def test_land_writes_source_partition_path_and_read_returns_payload(tmp_path: Path) -> None:
    path = land(tmp_path, "frankfurter", "2024-01-01_2024-12-31", PAYLOAD)

    assert path == tmp_path / "frankfurter" / "2024-01-01_2024-12-31.json"
    assert path.is_file()
    assert read(tmp_path, "frankfurter", "2024-01-01_2024-12-31") == PAYLOAD


def test_landing_the_same_payload_twice_gives_identical_bytes(tmp_path: Path) -> None:
    first = land(tmp_path, "frankfurter", "2024", PAYLOAD).read_bytes()

    assert land(tmp_path, "frankfurter", "2024", PAYLOAD).read_bytes() == first


def test_relanding_a_partition_replaces_it(tmp_path: Path) -> None:
    land(tmp_path, "frankfurter", "2024", PAYLOAD)
    land(tmp_path, "frankfurter", "2024", [])

    assert read(tmp_path, "frankfurter", "2024") == []


def test_no_temporary_file_is_left_behind(tmp_path: Path) -> None:
    land(tmp_path, "gold_history", "latest", {"a": 1})

    assert [p.name for p in (tmp_path / "gold_history").iterdir()] == ["latest.json"]


def test_non_ascii_text_round_trips(tmp_path: Path) -> None:
    land(tmp_path, "world_bank", "SP.POP.TOTL", {"country": "Égypte"})

    assert read(tmp_path, "world_bank", "SP.POP.TOTL") == {"country": "Égypte"}


@pytest.mark.parametrize(
    ("source", "partition"),
    [("../escape", "x"), ("frankfurter", "../../x"), ("a/b", "x"), ("", "x"), ("x", ".hidden")],
)
def test_unsafe_names_are_rejected_and_nothing_is_written(
    tmp_path: Path, source: str, partition: str
) -> None:
    with pytest.raises(ValueError, match="invalid"):
        land(tmp_path, source, partition, PAYLOAD)

    assert list(tmp_path.rglob("*")) == []


def test_reading_a_missing_partition_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read(tmp_path, "frankfurter", "1999")
