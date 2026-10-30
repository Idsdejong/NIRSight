"""Tests for processing/exponential_moving_average.py: the weight, the stages, the wiring, the gate
and TS's exports."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import freqz

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import PipelineContext, Status, TapInfo
from fnirs_analyses.processing.exponential_moving_average import (
    METHOD,
    ExponentialMovingAverage,
    ExponentialMovingAverageParams,
    smoothing_weight,
)
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import StageSettings
from tests.fnirs_analyses import helpers

CHANNELS = describe_channels(["S1_D1 hbo", "S1_D1 hbr", "S1_D1 hbt"])
INPUTS = TapInfo(CHANNELS, "a.u. (×200)")
# At 4 Hz a 0–2 s baseline is samples 0–7; sample 8 is the first processed.
CONTEXT = PipelineContext(CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0))
FIRST = 8
BOTH = ExponentialMovingAverageParams(low_pass=True, high_pass=True)


def smoothing(values: np.ndarray, weight: float, order: int) -> np.ndarray:
    """Return ``order`` smoothing stages, each starting at its first input, by a plain loop."""
    for _ in range(order):
        out = np.empty(values.shape)
        state = values[0]
        for row, value in enumerate(values):
            state = value if row == 0 else (1.0 - weight) * state + weight * value
            out[row] = state
        values = out
    return values


def run(params: ExponentialMovingAverageParams, values: np.ndarray) -> np.ndarray:
    return ExponentialMovingAverage(params, INPUTS, CONTEXT).process(
        np.arange(len(values)) / 4.0, values
    )


def test_the_weight_uses_the_float32_cutoff() -> None:
    cutoff = float(np.float32(0.4))
    period = 1.0 / 4.0

    assert smoothing_weight(0.4, 4.0) == period / (1.0 / ((cutoff + cutoff) * math.pi) + period)
    assert smoothing_weight(0.4, 4.0) != smoothing_weight(0.4000001, 4.0)
    assert 0 < smoothing_weight(1e6, 4.0) <= 1.0


def test_the_defaults_are_off_with_ts_settings() -> None:
    assert ExponentialMovingAverageParams() == ExponentialMovingAverageParams(
        False, 2, 0.4, False, 2, 0.03
    )
    assert (METHOD.status, METHOD.label) == (Status.VERIFIED, "Standard")


def test_the_high_pass_subtracts_its_stages_of_the_input_from_the_low_pass(
    rng: np.random.Generator,
) -> None:
    values = rng.normal(size=(300, 3))

    out = run(BOTH, values)

    low = smoothing(values[FIRST:], smoothing_weight(0.4, 4.0), 2)
    high = smoothing(values[FIRST:], smoothing_weight(0.03, 4.0), 2)
    np.testing.assert_allclose(out[FIRST:], (low + 100) - (high + 100), rtol=0, atol=1e-13)
    np.testing.assert_array_equal(out[:FIRST], 0.0)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (
            ExponentialMovingAverageParams(low_pass=True),
            lambda x: smoothing(x, smoothing_weight(0.4, 4.0), 2),
        ),
        (
            ExponentialMovingAverageParams(high_pass=True),
            lambda x: (x + 100) - (smoothing(x, smoothing_weight(0.03, 4.0), 2) + 100),
        ),
        (
            ExponentialMovingAverageParams(low_pass=True, low_pass_order=3),
            lambda x: smoothing(x, smoothing_weight(0.4, 4.0), 3),
        ),
        (ExponentialMovingAverageParams(), lambda x: x),
    ],
    ids=["low-pass only", "high-pass only", "order 3", "no part"],
)
def test_each_part_on_its_own(
    params: ExponentialMovingAverageParams,
    expected: Callable[[np.ndarray], np.ndarray],
    rng: np.random.Generator,
) -> None:
    values = rng.normal(size=(200, 3))

    out = run(params, values)

    np.testing.assert_allclose(out[FIRST:], expected(values[FIRST:]), rtol=0, atol=1e-13)


def test_the_first_sample_after_the_baseline_passes_unchanged(rng: np.random.Generator) -> None:
    values = rng.normal(size=(20, 3))

    out = run(ExponentialMovingAverageParams(low_pass=True), values)

    np.testing.assert_array_equal(out[FIRST], values[FIRST])


def test_the_baseline_rows_are_zero_and_leave_the_state_alone(rng: np.random.Generator) -> None:
    values = rng.normal(size=(100, 3))
    later = values.copy()
    later[:FIRST] = 1e6

    np.testing.assert_array_equal(run(BOTH, later), run(BOTH, values))


def test_the_processing_rate_sets_the_weight(rng: np.random.Generator) -> None:
    values = rng.normal(size=(100, 3))
    context = PipelineContext(
        CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0), processing_sample_rate_hz=8.0
    )
    params = ExponentialMovingAverageParams(low_pass=True)

    out = ExponentialMovingAverage(params, INPUTS, context).process(np.arange(100) / 4.0, values)

    first = 16  # 2 s at 8 Hz
    expected = smoothing(values[first:], smoothing_weight(0.4, 8.0), 2)
    np.testing.assert_allclose(out[first:], expected, rtol=0, atol=1e-13)


def test_a_non_finite_sample_gives_nan_and_is_skipped(rng: np.random.Generator) -> None:
    values = rng.normal(size=(120, 3))
    values[40, 1] = np.nan
    values[FIRST, 2] = np.inf

    out = run(BOTH, values)

    assert np.isnan(out[40, 1]) and np.isnan(out[FIRST, 2])
    column = np.delete(values[:, 1], 40)
    expected = run(BOTH, np.column_stack([column] * 3))[:, 0]
    np.testing.assert_array_equal(np.delete(out[:, 1], 40), expected)
    # A column whose first sample after the baseline is missing starts at its next one.
    late = np.delete(values[:, 2], FIRST)
    np.testing.assert_array_equal(
        np.delete(out[:, 2], FIRST)[FIRST:],
        run(BOTH, np.column_stack([late] * 3))[FIRST : len(late), 0],
    )
    np.testing.assert_array_equal(out[:, 0], run(BOTH, values[:, [0] * 3])[:, 0])


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"low_pass_order": 0}, "low-pass order"), ({"high_pass_hz": -1.0}, "high-pass cutoff")],
)
def test_bad_params_raise(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ExponentialMovingAverageParams(**changes)


def test_the_gain_is_the_impulse_response() -> None:
    impulse = np.zeros((3000, 3))
    impulse[FIRST + 1] = 1.0  # the stages start at 0, so this is the response from rest
    freqs = np.linspace(0.0, 2.0, 64)

    response = run(BOTH, impulse)[FIRST + 1 :, 0]

    _, expected = freqz(response, worN=freqs, fs=4.0)
    np.testing.assert_allclose(METHOD.gain(BOTH, CONTEXT, freqs), expected, atol=1e-12)


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = rng.normal(size=(250, 3))
    values[30, 2] = np.nan

    helpers.assert_chunk_invariant(
        lambda: ExponentialMovingAverage(BOTH, INPUTS, CONTEXT).process,
        np.arange(250) / 4.0,
        values,
    )


@pytest.mark.data
@pytest.mark.parametrize(
    ("export", "params"),
    [
        ("ema-lp", ExponentialMovingAverageParams(low_pass=True)),
        ("ema-hp", ExponentialMovingAverageParams(high_pass=True)),
        ("ema-lphp", BOTH),
    ],
)
def test_it_equals_ts_export(
    ts_source: Path,
    ts_export: Callable[[str], Path],
    export: str,
    params: ExponentialMovingAverageParams,
) -> None:
    recording = read_nirs(ts_source)
    preset = helpers.ts_preset(StageSettings("exponential_moving_average", "standard", params))

    rows = Pipeline.build(preset, helpers.ts_export_context(recording)).push(
        recording.times, recording.intensities
    )

    exported = helpers.ts_export_rows(ts_export(export), filtered=True)
    helpers.assert_matches_ts_export(rows["filtered"], exported, relative=1e-12)
