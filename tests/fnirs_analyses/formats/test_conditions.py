"""Tests for formats/conditions.py: marker values from condition names, else numbers."""

from __future__ import annotations

import pytest

from fnirs_analyses.formats.conditions import condition_values


def test_a_condition_with_a_name_takes_its_name() -> None:
    conditions = [(1, "3"), (2, " rest "), (3, "task A"), (4, "+3")]

    assert condition_values(conditions, "run.nirs") == ["3", "rest", "task A", "+3"]


def test_a_condition_without_a_name_takes_its_number() -> None:
    assert condition_values([(1, ""), (2, "  "), (7, "x")], "run.nirs") == ["1", "2", "x"]


def test_a_collision_names_the_value() -> None:
    with pytest.raises(ValueError, match="run.snirf: two conditions give the marker value '1'"):
        condition_values([(1, ""), (2, "1")], "run.snirf")
