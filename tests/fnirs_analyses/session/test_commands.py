"""Tests for session/commands.py: the speed, seek, age and rate checks and the bundle path."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from fnirs_analyses.session.commands import (
    MAX_SPEED,
    LoadBundle,
    Seek,
    SetParticipantAge,
    SetProcessingSampleRate,
    SetSpeed,
)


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


def test_an_age_is_whole_years_or_unknown() -> None:
    assert SetParticipantAge(None).age_years is None
    with pytest.raises(ValueError, match="whole number of years"):
        SetParticipantAge(30.5)  # type: ignore[arg-type]


def test_ts_rate_is_positive_or_unset() -> None:
    assert SetProcessingSampleRate(None).rate_hz is None
    with pytest.raises(ValueError, match="The processing sample rate must be a number > 0 Hz"):
        SetProcessingSampleRate(0.0)
