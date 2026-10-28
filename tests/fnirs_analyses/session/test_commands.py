"""Tests for session/commands.py: the speed and seek checks and the bundle path."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from fnirs_analyses.session.commands import MAX_SPEED, LoadBundle, Seek, SetSpeed


@pytest.mark.parametrize("speed", [0.0, -1.0])
def test_a_speed_must_be_positive(speed: float) -> None:
    with pytest.raises(ValueError, match="SetSpeed: speed must be > 0 or MAX_SPEED"):
        SetSpeed(speed)


def test_max_speed_is_a_speed() -> None:
    assert SetSpeed(MAX_SPEED).speed == MAX_SPEED


def test_load_bundle_takes_a_path() -> None:
    command = LoadBundle(Path("bundles") / "model")

    assert command.path == str(Path("bundles") / "model")
    assert isinstance(command.path, str)


@pytest.mark.parametrize("position", [-1.0, math.nan, math.inf])
def test_a_seek_needs_a_finite_position_from_0(position: float) -> None:
    with pytest.raises(ValueError, match="Seek: position must be finite and ≥ 0 s"):
        Seek(position)
