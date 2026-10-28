"""Tests for processing/optical_density.py: the baseline reference, NaN rules and chunking."""

from __future__ import annotations

import logging
import math

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import StageUnavailable
from fnirs_analyses.processing.optical_density import OpticalDensity
from tests.fnirs_analyses import helpers

TIMES = np.arange(160) / 4.0
CHANNELS = describe_channels(["S1_D1 760", "S1_D1 850"])


def constant(value: float = 2.0) -> np.ndarray:
    return np.full((len(TIMES), 2), value)


def test_chunking_does_not_change_the_output_and_the_baseline_stays_nan() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=2))

    def make() -> helpers.Step:
        return OpticalDensity(recording.channels, BaselineWindow(0.0, 20.0)).process

    od = helpers.assert_chunk_invariant(make, recording.times, recording.intensities)

    assert np.isnan(od[recording.times < 20.0]).all()
    assert np.isfinite(od[recording.times >= 20.0]).all()


def test_constant_intensities_give_zero_after_the_baseline() -> None:
    od = OpticalDensity(CHANNELS, BaselineWindow(0.0, 10.0)).process(TIMES, constant())

    np.testing.assert_array_equal(od[TIMES >= 10.0], 0.0)


def test_a_known_attenuation_gives_its_od() -> None:
    intensities = constant()
    intensities[TIMES >= 10.0] *= math.exp(-0.5)

    od = OpticalDensity(CHANNELS, BaselineWindow(0.0, 10.0)).process(TIMES, intensities)

    np.testing.assert_allclose(od[TIMES >= 10.0], 0.5, rtol=0, atol=1e-12)


def test_rows_before_the_window_are_left_out_of_the_reference_and_are_nan() -> None:
    intensities = constant()
    intensities[TIMES < 5.0] *= 100.0

    od = OpticalDensity(CHANNELS, BaselineWindow(5.0, 10.0)).process(TIMES, intensities)

    assert np.isnan(od[TIMES < 10.0]).all()
    np.testing.assert_array_equal(od[TIMES >= 10.0], 0.0)


def test_without_a_baseline_everything_is_nan() -> None:
    od = OpticalDensity(CHANNELS, None).process(TIMES, constant())

    assert od.shape == (len(TIMES), 2)
    assert np.isnan(od).all()


def test_a_zero_intensity_after_the_baseline_is_nan_in_that_row_only() -> None:
    intensities = constant()
    intensities[100, 0] = 0.0

    od = OpticalDensity(CHANNELS, BaselineWindow(0.0, 10.0)).process(TIMES, intensities)

    assert np.isnan(od[100, 0])
    assert np.isfinite(od[TIMES >= 10.0]).sum() == 2 * np.sum(TIMES >= 10.0) - 1


def test_a_channel_at_zero_in_the_window_is_nan_throughout() -> None:
    intensities = constant()
    intensities[TIMES < 10.0, 1] = 0.0

    od = OpticalDensity(CHANNELS, BaselineWindow(0.0, 10.0)).process(TIMES, intensities)

    assert np.isnan(od[:, 1]).all()
    np.testing.assert_array_equal(od[TIMES >= 10.0, 0], 0.0)


def test_only_wavelength_channels_go_through_renumbered() -> None:
    channels = describe_channels(["S1_D1 760", "aux 1", "S1_D1 850"])
    values = np.column_stack([constant()[:, 0], np.full(len(TIMES), -5.0), constant()[:, 1]])

    stage = OpticalDensity(channels, BaselineWindow(0.0, 10.0))
    od = stage.process(TIMES, values)

    assert [(c.index, c.name) for c in stage.output_channels] == [
        (0, "S1_D1 760"),
        (1, "S1_D1 850"),
    ]
    assert stage.output_unit == "OD"
    np.testing.assert_array_equal(od[TIMES >= 10.0], 0.0)


def test_no_intensity_channels_make_it_unavailable() -> None:
    with pytest.raises(StageUnavailable, match="No intensity channels"):
        OpticalDensity(describe_channels(["aux 1"]), BaselineWindow(0.0, 10.0))


def test_a_window_without_samples_gives_nan_and_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stage = OpticalDensity(CHANNELS, BaselineWindow(10.1, 10.2))

    with caplog.at_level(logging.WARNING):
        od = stage.process(TIMES, constant())

    assert np.isnan(od).all()
    assert "holds no samples" in caplog.text


def test_an_empty_chunk_gives_an_empty_output() -> None:
    stage = OpticalDensity(CHANNELS, BaselineWindow(0.0, 10.0))

    assert stage.process(np.empty(0), np.empty((0, 2))).shape == (0, 2)
