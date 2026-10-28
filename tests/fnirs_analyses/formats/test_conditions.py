"""Tests for formats/conditions.py: trigger values from condition numbers and names."""

from __future__ import annotations

import pytest

from fnirs_analyses.formats.conditions import condition_values


def test_numeric_names_are_the_values() -> None:
    values, names = condition_values([(1, "3"), (2, " 7 "), (3, "1")], "run.nirs")

    assert values == [3, 7, 1]
    assert names == {}


def test_other_names_take_the_condition_number_and_are_kept() -> None:
    conditions = [(1, "rest"), (2, "5"), (3, " task A "), (4, "")]

    values, names = condition_values(conditions, "run.nirs")

    assert values == [1, 5, 3, 4]
    assert names == {1: "rest", 3: "task A"}


def test_a_collision_names_both_conditions() -> None:
    with pytest.raises(
        ValueError, match="run.snirf: conditions 'rest' and '1' both give trigger value 1"
    ):
        condition_values([(1, "rest"), (2, "1")], "run.snirf")
