"""Tests for core/json_files.py: the format and version header, reading and writing."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.core.json_files import check_header, header, read_json, write_json


def test_header_passes_its_own_check() -> None:
    check_header(header("fnirs-analyses/protocol", 1), "fnirs-analyses/protocol", 1)


def test_a_wrong_format_is_rejected() -> None:
    with pytest.raises(ValueError, match="Expected a fnirs-analyses/protocol file, got format 'x'"):
        check_header({"format": "x", "version": 1}, "fnirs-analyses/protocol", 1)
    with pytest.raises(ValueError, match="got format None"):
        check_header({"version": 1}, "fnirs-analyses/protocol", 1)


def test_an_unknown_version_is_rejected() -> None:
    data = {"format": "fnirs-analyses/protocol", "version": 2}

    with pytest.raises(
        ValueError,
        match="fnirs-analyses/protocol version 2 is not supported; this code reads version 1",
    ):
        check_header(data, "fnirs-analyses/protocol", 1)


def test_write_then_read_round_trips_with_real_characters(tmp_path: Path) -> None:
    path = tmp_path / "file.json"
    data = {"format": "x", "version": 1, "name": "3 · task A", "values": [1, 2.5]}

    write_json(path, data)

    assert read_json(path) == data
    text = path.read_text(encoding="utf-8")
    assert "3 · task A" in text
    assert text.endswith("}\n")


def test_reading_something_other_than_an_object_raises(tmp_path: Path) -> None:
    path = tmp_path / "list.json"
    path.write_text("[1, 2]", encoding="utf-8")

    with pytest.raises(ValueError, match="expected a JSON object"):
        read_json(path)
