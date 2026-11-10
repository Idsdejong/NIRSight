"""Tests for processing/cbsi.py: CBSI with α from the samples so far, the baseline, NaN, chunking
and its response."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable, TapInfo
from fnirs_analyses.processing.cbsi import METHOD, Cbsi, CbsiParams
from fnirs_analyses.processing.frequency_response import preset_delays
from fnirs_analyses.processing.preset_editing import insert_stage
from fnirs_analyses.processing.presets import REFERENCE
from tests.fnirs_analyses import helpers

PAIRS = ("S1_D1", "S1_D2")
CHANNELS = describe_channels(
    [f"{pair} {measure}" for measure in ("hbo", "hbr", "hbt") for pair in PAIRS]
)
INPUTS = TapInfo(CHANNELS, "µM")
# At 4 Hz, the samples from 2 s on (number 8 on) are after the baseline.
CONTEXT = PipelineContext(CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0))
FIRST = 8


def run(values: np.ndarray, context: PipelineContext = CONTEXT) -> np.ndarray:
    stage = METHOD.build(CbsiParams(), INPUTS, context)
    return stage.process(np.arange(len(values)) / 4.0, values)


def hb(hbo: np.ndarray, hbr: np.ndarray) -> np.ndarray:
    """Return the rows of ``CHANNELS`` for HbO and HbR ``(n, 2)``, HbT their sum."""
    return np.column_stack([hbo, hbr, hbo + hbr])


def causal_cbsi(hbo: np.ndarray, hbr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return CBSI's HbO and HbR of one pair, α at each sample from the samples up to it."""
    x0, y0 = np.full(len(hbo), np.nan), np.full(len(hbo), np.nan)
    for end in range(1, len(hbo)):
        alpha = np.std(hbo[: end + 1]) / np.std(hbr[: end + 1])
        x0[end] = (hbo[end] - alpha * hbr[end]) / 2
        y0[end] = -x0[end] / alpha
    return x0, y0


def test_alpha_comes_from_the_samples_so_far(rng: np.random.Generator) -> None:
    hbo, hbr = rng.normal(size=(60, 2)), 0.5 * rng.normal(size=(60, 2))

    out = run(hb(hbo, hbr))

    for pair in range(2):
        x0, y0 = causal_cbsi(hbo[FIRST:, pair], hbr[FIRST:, pair])
        np.testing.assert_allclose(out[FIRST:, pair], x0, rtol=1e-10, equal_nan=True)
        np.testing.assert_allclose(out[FIRST:, 2 + pair], y0, rtol=1e-10, equal_nan=True)
        np.testing.assert_allclose(out[FIRST:, 4 + pair], x0 + y0, rtol=1e-10, equal_nan=True)


def test_a_response_passes_and_a_shared_signal_is_removed() -> None:
    signal = np.sin(np.arange(80) / 3.0)

    response = run(hb(np.column_stack([2 * signal, signal]), np.column_stack([-signal, -signal])))
    shared = run(hb(np.column_stack([2 * signal, signal]), np.column_stack([signal, 3 * signal])))

    after = slice(FIRST + 2, None)
    np.testing.assert_allclose(response[after, :2], np.column_stack([2 * signal, signal])[after])
    np.testing.assert_allclose(response[after, 2:4], -np.column_stack([signal, signal])[after])
    np.testing.assert_allclose(shared[after], 0.0, atol=1e-12)


def test_rows_before_the_baseline_end_pass_and_are_not_counted(rng: np.random.Generator) -> None:
    values = hb(rng.normal(size=(40, 2)), rng.normal(size=(40, 2)))
    later = values.copy()
    later[:FIRST] = 0.0

    out = run(later)

    np.testing.assert_array_equal(out[:FIRST], 0.0)
    np.testing.assert_array_equal(out[FIRST:], run(values)[FIRST:])
    assert np.isnan(out[FIRST]).all()  # one sample has no spread yet
    assert np.isfinite(out[FIRST + 1 :]).all()


def test_without_a_baseline_the_input_passes(rng: np.random.Generator) -> None:
    values = hb(rng.normal(size=(20, 2)), rng.normal(size=(20, 2)))

    np.testing.assert_array_equal(run(values, PipelineContext(CHANNELS, 4.0)), values)


def test_a_non_finite_sample_gives_nan_for_its_pair_and_is_not_counted(
    rng: np.random.Generator,
) -> None:
    hbo, hbr = rng.normal(size=(40, 2)), rng.normal(size=(40, 2))
    hbr[20, 1] = np.nan

    out = run(hb(hbo, hbr))

    assert np.isnan(out[20, 1::2]).all() and np.isfinite(out[20, ::2]).all()
    kept = np.delete(np.arange(FIRST, 40), 20 - FIRST)
    x0, _ = causal_cbsi(hbo[kept, 1], hbr[kept, 1])
    np.testing.assert_allclose(out[kept, 1], x0, rtol=1e-10, equal_nan=True)


def test_a_pair_without_hbr_is_unavailable() -> None:
    channels = describe_channels(["S1_D1 hbo", "S1_D1 hbt"])

    with pytest.raises(StageUnavailable, match="S1_D1 has no hbr"):
        Cbsi(TapInfo(channels, "µM"), CONTEXT)


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = hb(rng.normal(size=(150, 2)), rng.normal(size=(150, 2)))
    values[40, 0] = np.nan

    helpers.assert_chunk_invariant(
        lambda: Cbsi(INPUTS, CONTEXT).process, np.arange(150) / 4.0, values
    )


def test_it_adds_no_delay() -> None:
    context = PipelineContext(describe_channels(["S1_D1 760", "S1_D1 850"]), 4.0)
    preset = insert_stage(REFERENCE, 3, "cbsi")

    np.testing.assert_array_equal(METHOD.gain(CbsiParams(), context, np.ones(3)), 1.0)
    assert preset_delays(preset, context).chain == preset_delays(REFERENCE, context).chain
