"""Tests for core/json_files.py: the header, key and value checks, reading and writing."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.core.json_files import (
    check_header,
    check_keys,
    header,
    read_json,
    require_list,
    require_number,
    require_object,
    require_text,
    write_json,
)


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


def test_check_keys_names_unknown_then_missing_keys() -> None:
    check_keys({"a": 1, "b": 2}, ("a",), "A thing", optional=("b",))

    with pytest.raises(ValueError, match=r"A thing has unknown keys \['c'\]; use a, b"):
        check_keys({"a": 1, "c": 3}, ("a",), "A thing", optional=("b",))
    with pytest.raises(ValueError, match="A thing is missing a"):
        check_keys({"b": 2}, ("a",), "A thing", optional=("b",))


def test_require_functions_return_the_value_of_the_right_type() -> None:
    assert require_object({"a": 1}, "x") == {"a": 1}
    assert require_list([1], "x") == [1]
    assert require_text("t", "x") == "t"
    assert require_number(2, "x") == 2.0
    assert isinstance(require_number(2, "x"), float)


@pytest.mark.parametrize(
    ("check", "value", "message"),
    [
        (require_object, [1], "The value must be an object; got list"),
        (require_list, {"a": 1}, "The value must be a list; got dict"),
        (require_text, 3, "The value must be text; got 3"),
        (require_number, "3", "The value must be a number; got '3'"),
        (require_number, True, "The value must be a number; got True"),
    ],
)
def test_require_functions_reject_other_types(check, value: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        check(value, "The value")
