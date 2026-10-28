"""Tests for core/recording.py: the in-memory run and its checks."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.recording import Recording, sfreq_from_times
from fnirs_analyses.core.triggers import Trigger

CHANNELS = describe_channels(["S1_D1 760", "S1_D1 850"])


def recording(**changes: object) -> Recording:
    fields = {
        "name": "run.nirs",
        "times": np.arange(4) / 4.0 + 10.0,
        "intensities": np.ones((4, 2)),
        "channels": CHANNELS,
        "sfreq": 4.0,
    }
    return Recording(**(fields | changes))


def test_arrays_are_read_only_float64_copies() -> None:
    times = np.arange(4) / 4.0
    intensities = np.ones((4, 2), dtype=np.float32)

    result = recording(times=times, intensities=intensities)
    times[0] = 99.0

    assert result.times[0] == 0.0
    assert result.intensities.dtype == np.float64
    assert times.flags.writeable
    with pytest.raises(ValueError, match="read-only"):
        result.times[0] = 1.0
    with pytest.raises(ValueError, match="read-only"):
        result.intensities[0, 0] = 1.0


def test_triggers_are_sorted_and_stim_names_are_read_only() -> None:
    triggers = (Trigger(3.0, 2), Trigger(1.0, 5), Trigger(1.0, 4))
    names = {4: "task A"}

    result = recording(triggers=list(triggers), stim_names=names)
    names[5] = "changed"

    assert result.triggers == (Trigger(1.0, 4), Trigger(1.0, 5), Trigger(3.0, 2))
    assert dict(result.stim_names) == {4: "task A"}
    with pytest.raises(TypeError):
        result.stim_names[1] = "x"


def test_duration_and_wavelengths() -> None:
    result = recording()

    assert result.duration_seconds == 0.75
    assert result.wavelengths == [760.0, 850.0]
    assert result.montage is None
    assert result.triggers == ()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"intensities": np.ones((4, 3))}, "expected times"),
        ({"intensities": np.ones((3, 2))}, "expected times"),
        ({"times": np.array([0.0, 0.5, 0.25, 1.0])}, "strictly increase"),
        ({"times": np.array([0.0]), "intensities": np.ones((1, 2))}, "has 1 samples"),
        ({"channels": CHANNELS[::-1]}, "index i"),
        ({"sfreq": 0.0}, "sfreq must be > 0"),
    ],
    ids=["channels", "rows", "decreasing", "one sample", "channel order", "sfreq"],
)
def test_an_invalid_recording_raises(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        recording(**changes)


def test_sfreq_from_times() -> None:
    times = np.arange(100) * 0.256
    times[50] += 0.01

    assert sfreq_from_times(times) == pytest.approx(3.90625)
    with pytest.raises(ValueError, match="at least 2"):
        sfreq_from_times(np.array([0.0]))
