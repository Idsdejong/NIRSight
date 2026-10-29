"""Tests for processing/optical_density_ts_implementation.py: TS's clamp, reference, log10
and zeros."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.optical_density_ts_implementation import (
    OpticalDensityTsImplementation,
)
from tests.fnirs_analyses import helpers

CHANNELS = describe_channels(["S1_D1 760", "S1_D1 850", "trigger"])
# At 2 Hz a 0–4 s baseline is samples 0–7; sample 8 is the first TS processes.
CONTEXT = PipelineContext(CHANNELS, 2.0, baseline=BaselineWindow(0.0, 4.0))


def intensities(after: list[float]) -> np.ndarray:
    """Return 8 baseline rows (760 nm: 100 and 300 in turn, mean 200; 850 nm: 50) and ``after``."""
    baseline = [[100.0 if row % 2 == 0 else 300.0, 50.0, 1.0] for row in range(8)]
    return np.array(baseline + [[value, 50.0, 1.0] for value in after])


def run(values: np.ndarray, context: PipelineContext = CONTEXT) -> np.ndarray:
    return OpticalDensityTsImplementation(CHANNELS, context).process(
        np.arange(len(values)) / 2.0, values
    )


def test_od_is_minus_log10_of_intensity_over_the_baseline_mean() -> None:
    out = run(intensities([2000.0, 200.0, 20.0]))

    np.testing.assert_array_equal(out[8:, 0], [-1.0, 0.0, 1.0])
    np.testing.assert_array_equal(out[8:, 1], [0.0, 0.0, 0.0])


def test_the_baseline_rows_are_zero_and_only_wavelength_channels_go_through() -> None:
    stage = OpticalDensityTsImplementation(CHANNELS, CONTEXT)
    out = stage.process(np.arange(10) / 2.0, intensities([2000.0, 2000.0]))

    assert out.shape == (10, 2)
    np.testing.assert_array_equal(out[:8], 0.0)
    assert [channel.name for channel in stage.output_channels] == ["S1_D1 760", "S1_D1 850"]
    assert stage.output_unit == "OD (log10)"


def test_intensities_below_a_millionth_are_clamped() -> None:
    out = run(intensities([0.0, -5.0, 1e-9]))

    np.testing.assert_allclose(out[8:, 0], -np.log10(1e-6 / 200.0), rtol=1e-15)


def test_the_reference_starts_at_the_baselines_start() -> None:
    values = np.array([[1000.0, 50.0, 1.0]] * 2 + [[100.0, 50.0, 1.0]] * 6 + [[1000.0, 50.0, 1.0]])
    late = replace(CONTEXT, baseline=BaselineWindow(1.0, 4.0))  # samples 2–7

    assert run(values, late)[8, 0] == -1.0
    assert run(values)[8, 0] == -np.log10(1000.0 / 325.0)


def test_ts_rate_sets_the_baseline_samples() -> None:
    faster = replace(CONTEXT, processing_sample_rate_hz=2.5)  # 0–4 s is samples 0–9

    out = run(intensities([200.0, 200.0, 2000.0]), faster)

    np.testing.assert_array_equal(out[:10], 0.0)
    assert out[10, 0] == -1.0


def test_without_a_baseline_every_row_is_zero() -> None:
    out = run(intensities([2000.0]), replace(CONTEXT, baseline=None))

    np.testing.assert_array_equal(out, 0.0)


def test_nan_gives_nan_after_the_baseline_and_inside_it_for_good() -> None:
    values = intensities([2000.0, np.nan, 2000.0])
    values[3, 1] = np.nan

    out = run(values)

    assert np.isnan(out[9, 0]) and np.isfinite(out[[8, 10], 0]).all()
    assert np.isnan(out[8:, 1]).all()
    np.testing.assert_array_equal(out[:8], 0.0)


def test_no_intensity_channels_make_it_unavailable() -> None:
    with pytest.raises(StageUnavailable, match="No intensity channels"):
        OpticalDensityTsImplementation(describe_channels(["S1_D1 hbo"]), CONTEXT)


def test_chunking_does_not_change_the_output() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))
    context = PipelineContext(recording.channels, recording.sfreq, baseline=BaselineWindow(0, 20))

    out = helpers.assert_chunk_invariant(
        lambda: OpticalDensityTsImplementation(recording.channels, context).process,
        recording.times,
        recording.intensities,
    )

    np.testing.assert_array_equal(out[:80], 0.0)
    assert np.isfinite(out).all()
