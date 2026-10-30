"""Tests for processing/linear_detrend.py: the causal least-squares line, the gate, missing samples
and chunking."""

from __future__ import annotations

import numpy as np

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext, Status, TapInfo
from fnirs_analyses.processing.linear_detrend import METHOD, LinearDetrend, LinearDetrendParams
from tests.fnirs_analyses import helpers

CHANNELS = describe_channels(["S1_D1 hbo", "S1_D1 hbr", "S1_D1 hbt"])
INPUTS = TapInfo(CHANNELS, "a.u. (×200)")
# At 4 Hz a 0–2 s baseline is samples 0–7; sample 8 is the first processed.
CONTEXT = PipelineContext(CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0))
FIRST = 8


def run(values: np.ndarray, context: PipelineContext = CONTEXT) -> np.ndarray:
    return LinearDetrend(LinearDetrendParams(), INPUTS, context).process(
        np.arange(len(values)) / 4.0, values
    )


def causal_fit(numbers: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return each value minus the least-squares line through it and the values before it."""
    out = np.zeros(len(values))
    for end in range(1, len(values)):
        slope, intercept = np.polyfit(numbers[: end + 1], values[: end + 1], 1)
        out[end] = values[end] - (intercept + slope * numbers[end])
    return out


def test_each_sample_loses_the_line_fitted_up_to_it(rng: np.random.Generator) -> None:
    values = rng.normal(size=(80, 3)) + np.arange(80)[:, None] * 0.05

    out = run(values)

    numbers = np.arange(FIRST, 80)
    for column in range(3):
        np.testing.assert_allclose(
            out[FIRST:, column], causal_fit(numbers, values[FIRST:, column]), rtol=0, atol=1e-10
        )
    np.testing.assert_array_equal(out[: FIRST + 1], 0.0)


def test_a_line_or_a_constant_leaves_nothing() -> None:
    numbers = np.arange(200, dtype=float)
    values = np.column_stack([3.0 - 0.02 * numbers, np.full(200, 7.5), 1e3 + 0.5 * numbers])

    np.testing.assert_allclose(run(values), 0.0, rtol=0, atol=1e-9)


def test_the_baseline_rows_are_zero_and_not_fitted(rng: np.random.Generator) -> None:
    values = rng.normal(size=(60, 3))
    later = values.copy()
    later[:FIRST] = 1e6

    np.testing.assert_array_equal(run(later), run(values))


def test_without_a_baseline_every_row_is_zero(rng: np.random.Generator) -> None:
    context = PipelineContext(CHANNELS, 4.0)

    np.testing.assert_array_equal(run(rng.normal(size=(30, 3)), context), 0.0)


def test_a_non_finite_sample_gives_nan_and_is_not_fitted(rng: np.random.Generator) -> None:
    values = rng.normal(size=(60, 3))
    values[30, 1] = np.nan

    out = run(values)

    assert np.isnan(out[30, 1]) and np.isfinite(np.delete(out, 30, axis=0)).all()
    numbers = np.delete(np.arange(FIRST, 60), 30 - FIRST)
    expected = causal_fit(numbers, np.delete(values[FIRST:, 1], 30 - FIRST))
    np.testing.assert_allclose(np.delete(out[FIRST:, 1], 30 - FIRST), expected, atol=1e-10)


def test_the_method_is_unverified_without_a_response() -> None:
    assert (METHOD.status, METHOD.gain) == (Status.UNVERIFIED, None)
    assert "exact causal least squares instead of TS's float32 online update" in METHOD.assumed


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = rng.normal(size=(250, 3)) + 4.0
    values[30, 2] = np.nan

    helpers.assert_chunk_invariant(
        lambda: LinearDetrend(LinearDetrendParams(), INPUTS, CONTEXT).process,
        np.arange(250) / 4.0,
        values,
    )
