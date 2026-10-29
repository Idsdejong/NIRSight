"""Tests for processing/moving_average.py: the window length, wiring, gate and TS's exports."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import freqz

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.moving_average import (
    METHOD,
    MovingAverage,
    MovingAverageParams,
    window_length,
)
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import StageSettings
from tests.fnirs_analyses import helpers

CHANNELS = describe_channels(["S1_D1 hbo", "S1_D1 hbr", "S1_D1 hbt"])
INPUTS = TapInfo(CHANNELS, "a.u. (×200)")
# At 4 Hz a 0–2 s baseline is samples 0–7; sample 8 is the first processed. The default
# cutoffs give boxcars of 5 (0.4 Hz) and 59 points (0.03 Hz).
CONTEXT = PipelineContext(CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0))
FIRST = 8


def boxcars(values: np.ndarray, length: int, order: int) -> np.ndarray:
    """Return ``order`` causal boxcars of ``length`` points with zero history, by convolution."""
    for _ in range(order):
        values = np.apply_along_axis(
            lambda column: np.convolve(column, np.ones(length) / length)[: len(column)], 0, values
        )
    return values


def run(params: MovingAverageParams, values: np.ndarray) -> np.ndarray:
    return MovingAverage(params, INPUTS, CONTEXT).process(np.arange(len(values)) / 4.0, values)


@pytest.mark.parametrize(
    ("cutoff_hz", "length"), [(0.03, 150), (0.4, 11), (2.0, 2), (5.0, 1), (100.0, 1)]
)
def test_window_length_at_10_172772_hz(cutoff_hz: float, length: int) -> None:
    assert window_length(cutoff_hz, 10.172772) == length


def test_the_default_parts_at_4_hz() -> None:
    assert (window_length(0.4, 4.0), window_length(0.03, 4.0)) == (5, 59)


def test_the_high_pass_subtracts_its_boxcars_of_the_input_from_the_low_pass(
    rng: np.random.Generator,
) -> None:
    values = rng.normal(size=(300, 3))

    out = run(MovingAverageParams(), values)

    low = boxcars(values[FIRST:], 5, 2)
    high = boxcars(values[FIRST:], 59, 2)
    np.testing.assert_allclose(out[FIRST:], (low + 10) - (high + 10), rtol=0, atol=1e-13)
    np.testing.assert_array_equal(out[:FIRST], 0.0)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (MovingAverageParams(high_pass=False), lambda x: boxcars(x, 5, 2)),
        (MovingAverageParams(low_pass=False), lambda x: (x + 10) - (boxcars(x, 59, 2) + 10)),
        (MovingAverageParams(low_pass_order=3, high_pass=False), lambda x: boxcars(x, 5, 3)),
        (MovingAverageParams(low_pass=False, high_pass=False), lambda x: x),
    ],
    ids=["low-pass only", "high-pass only", "order 3", "no part"],
)
def test_each_part_on_its_own(
    params: MovingAverageParams,
    expected: Callable[[np.ndarray], np.ndarray],
    rng: np.random.Generator,
) -> None:
    values = rng.normal(size=(200, 3))

    out = run(params, values)

    np.testing.assert_allclose(out[FIRST:], expected(values[FIRST:]), rtol=0, atol=1e-13)


def test_the_baseline_rows_are_zero_and_leave_the_state_alone(rng: np.random.Generator) -> None:
    values = rng.normal(size=(100, 3))
    later = values.copy()
    later[:FIRST] = 1e6

    np.testing.assert_array_equal(
        run(MovingAverageParams(), later), run(MovingAverageParams(), values)
    )


def test_the_processing_rate_sets_the_window_lengths(rng: np.random.Generator) -> None:
    values = rng.normal(size=(100, 3))
    context = PipelineContext(
        CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0), processing_sample_rate_hz=8.0
    )
    params = MovingAverageParams(high_pass=False)

    out = MovingAverage(params, INPUTS, context).process(np.arange(100) / 4.0, values)

    first = 16  # 2 s at 8 Hz
    length = window_length(0.4, 8.0)
    assert length == 9
    np.testing.assert_allclose(out[first:], boxcars(values[first:], length, 2), atol=1e-13)


def test_a_non_finite_sample_gives_nan_and_is_skipped(rng: np.random.Generator) -> None:
    values = rng.normal(size=(120, 3))
    values[40, 1] = np.nan

    out = run(MovingAverageParams(), values)

    assert np.isnan(out[40, 1]) and np.isfinite(np.delete(out, 40, axis=0)).all()
    column = np.delete(values[:, 1], 40)
    expected = run(MovingAverageParams(), np.column_stack([column] * 3))[:, 0]
    np.testing.assert_array_equal(np.delete(out[:, 1], 40), expected)
    np.testing.assert_array_equal(out[:, 0], run(MovingAverageParams(), values[:, [0] * 3])[:, 0])


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"low_pass_hz": 1e-5}, "low-pass cutoff must be above 1e-05 Hz"),
        ({"high_pass_hz": 0.0}, "high-pass cutoff must be a number > 0 Hz"),
        ({"high_pass_order": 0}, "high-pass order must be a whole number ≥ 1"),
    ],
)
def test_bad_params_raise(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        MovingAverageParams(**changes)


def test_the_gain_is_the_impulse_response(rng: np.random.Generator) -> None:
    impulse = np.zeros((400, 3))
    impulse[FIRST] = 1.0
    freqs = np.linspace(0.0, 2.0, 64)

    response = run(MovingAverageParams(), impulse)[FIRST:, 0]

    _, expected = freqz(response, worN=freqs, fs=4.0)
    np.testing.assert_allclose(
        METHOD.gain(MovingAverageParams(), CONTEXT, freqs), expected, atol=1e-12
    )


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = rng.normal(size=(250, 3))
    values[30, 2] = np.nan

    helpers.assert_chunk_invariant(
        lambda: MovingAverage(MovingAverageParams(), INPUTS, CONTEXT).process,
        np.arange(250) / 4.0,
        values,
    )


@pytest.mark.data
@pytest.mark.parametrize(
    ("export", "params"),
    [
        ("ma-lp", MovingAverageParams(high_pass=False)),
        ("ma-hp", MovingAverageParams(low_pass=False)),
        ("default", MovingAverageParams()),
    ],
)
def test_it_equals_ts_export(
    ts_source: Path, ts_export: Callable[[str], Path], export: str, params: MovingAverageParams
) -> None:
    recording = read_nirs(ts_source)
    preset = helpers.ts_preset(StageSettings("moving_average", "standard", params))

    rows = Pipeline.build(preset, helpers.ts_export_context(recording)).push(
        recording.times, recording.intensities
    )

    exported = helpers.ts_export_rows(ts_export(export), filtered=True)
    helpers.assert_matches_ts_export(rows["filtered"], exported, relative=1e-12)
