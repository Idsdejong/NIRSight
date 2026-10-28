"""Tests for processing/filters.py: gain, the steady start, NaN handling and chunking."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.signal import butter, sosfilt, sosfilt_zi

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import StageUnavailable
from fnirs_analyses.processing.filters import SosFilter, butterworth_bandpass
from tests.fnirs_analyses import helpers

SFREQ = 4.0
TIMES = np.arange(400) / SFREQ
CHANNELS = describe_channels(["S1_D1 hbo", "S2_D2 hbo", "S3_D3 hbo"])


def bandpass(channels: tuple = CHANNELS) -> SosFilter:
    return butterworth_bandpass(channels, "µM", SFREQ, low_hz=0.01, high_hz=0.2, order=2)


def signals(rng: np.random.Generator) -> np.ndarray:
    return 3.0 + rng.standard_normal((len(TIMES), len(CHANNELS))).cumsum(axis=0) * 0.1


def scipy_from(sos: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Return scipy's output for ``x`` started in steady state at its first sample."""
    sos = sos.copy()  # scipy needs writable sections
    return sosfilt(sos, x, zi=sosfilt_zi(sos) * x[0])[0]


@pytest.mark.parametrize(("frequency_hz", "low", "high"), [(0.05, 0.99, 1.01), (1.0, 0.0, 0.05)])
def test_gain_passes_the_task_band_and_stops_high_frequencies(
    frequency_hz: float, low: float, high: float
) -> None:
    times = np.arange(round(1200 * SFREQ)) / SFREQ
    wave = np.sin(2 * math.pi * frequency_hz * times)
    channel = describe_channels(["S1_D1 hbo"])

    out = bandpass(channel).process(times, (3.0 + wave)[:, None])[:, 0]

    late = times >= 600
    gain = np.sqrt(np.mean(out[late] ** 2) / np.mean(wave[late] ** 2))
    assert low < gain < high


def test_a_constant_passes_without_a_start_transient() -> None:
    out = bandpass().process(TIMES, np.full((len(TIMES), 3), 5.0))

    assert np.abs(out).max() < 1e-12


def test_a_nan_prefix_stays_nan_and_the_filter_starts_after_it(rng: np.random.Generator) -> None:
    values = signals(rng)
    values[:10] = np.nan
    stage = bandpass()

    out = stage.process(TIMES, values)

    assert np.isnan(out[:10]).all()
    for column in range(3):
        np.testing.assert_array_equal(out[10:, column], scipy_from(stage.sos, values[10:, column]))


def test_each_channel_starts_at_its_own_first_finite_sample(rng: np.random.Generator) -> None:
    values = signals(rng)
    values[:3, 0] = np.nan
    values[:8, 1] = np.nan
    stage = bandpass()

    out = stage.process(TIMES, values)

    np.testing.assert_array_equal(out[3:, 0], scipy_from(stage.sos, values[3:, 0]))
    np.testing.assert_array_equal(out[8:, 1], scipy_from(stage.sos, values[8:, 1]))
    np.testing.assert_array_equal(out[:, 2], scipy_from(stage.sos, values[:, 2]))
    assert np.isnan(out[:3, 0]).all()
    assert np.isnan(out[:8, 1]).all()


def test_a_nan_after_the_start_is_skipped(rng: np.random.Generator) -> None:
    values = signals(rng)
    values[20, 1] = np.nan
    stage = bandpass()

    out = stage.process(TIMES, values)

    assert np.isnan(out[20, 1])
    kept = np.arange(len(TIMES)) != 20
    np.testing.assert_array_equal(out[kept, 1], scipy_from(stage.sos, values[kept, 1]))
    np.testing.assert_array_equal(out[:, 0], scipy_from(stage.sos, values[:, 0]))


def test_an_all_nan_channel_stays_nan(rng: np.random.Generator) -> None:
    values = signals(rng)
    values[:, 2] = np.nan

    out = bandpass().process(TIMES, values)

    assert np.isnan(out[:, 2]).all()
    assert np.isfinite(out[:, :2]).all()


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = signals(rng)
    values[:30, 0] = np.nan
    values[[50, 51, 120], 1] = np.nan
    values[:, 2] = np.nan

    helpers.assert_chunk_invariant(lambda: bandpass().process, TIMES, values)


def test_an_empty_chunk_gives_an_empty_output() -> None:
    assert bandpass().process(np.empty(0), np.empty((0, 3))).shape == (0, 3)


def test_the_filter_is_scipys_butterworth() -> None:
    stage = bandpass()

    np.testing.assert_array_equal(
        stage.sos, butter(2, [0.01, 0.2], btype="bandpass", fs=SFREQ, output="sos")
    )
    assert stage.sos.shape == (2, 6)
    assert not stage.sos.flags.writeable
    assert stage.output_channels == CHANNELS
    assert stage.output_unit == "µM"


def test_an_upper_edge_above_nyquist_makes_it_unavailable() -> None:
    with pytest.raises(StageUnavailable, match=r"upper edge 2 Hz .* \(2 Hz\)"):
        butterworth_bandpass(CHANNELS, "µM", SFREQ, low_hz=0.01, high_hz=2.0, order=2)


@pytest.mark.parametrize(
    ("low_hz", "high_hz", "order", "message"),
    [
        (0.2, 0.1, 2, "0 < low < high"),
        (0.0, 0.1, 2, "0 < low < high"),
        (0.01, 0.2, 0, "order must be a whole number"),
        (0.01, 0.2, 2.5, "order must be a whole number"),
        (0.01, 0.2, True, "order must be a whole number"),
    ],
)
def test_bad_settings_raise(low_hz: float, high_hz: float, order: int, message: str) -> None:
    with pytest.raises(ValueError, match=message) as raised:
        butterworth_bandpass(CHANNELS, "µM", SFREQ, low_hz=low_hz, high_hz=high_hz, order=order)

    assert not isinstance(raised.value, StageUnavailable)


def test_sections_of_the_wrong_shape_raise() -> None:
    with pytest.raises(ValueError, match=r"\(n_sections, 6\)"):
        SosFilter(np.ones((2, 5)), CHANNELS, "µM")
