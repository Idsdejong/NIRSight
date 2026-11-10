"""Tests for processing/common_average.py: the median reference per measure, NaN, chunking and
its response."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.common_average import (
    METHOD,
    CommonAverage,
    CommonAverageParams,
)
from fnirs_analyses.processing.frequency_response import preset_delays
from fnirs_analyses.processing.preset_editing import insert_stage
from fnirs_analyses.processing.presets import REFERENCE
from tests.fnirs_analyses import helpers

PAIRS = ("S1_D1", "S1_D2", "S2_D1")
CHANNELS = describe_channels([f"{pair} {measure}" for measure in ("hbo", "hbr") for pair in PAIRS])
INPUTS = TapInfo(CHANNELS, "µM")
CONTEXT = PipelineContext(CHANNELS, 4.0)


def run(values: np.ndarray) -> np.ndarray:
    stage = METHOD.build(CommonAverageParams(), INPUTS, CONTEXT)
    return stage.process(np.arange(len(values)) / 4.0, values)


def test_each_channel_loses_its_measures_median() -> None:
    values = np.array([[1.0, 2.0, 10.0, -4.0, 0.0, 1.0]])

    np.testing.assert_array_equal(run(values), [[-1.0, 0.0, 8.0, -4.0, 0.0, 1.0]])


def test_a_shared_signal_is_removed() -> None:
    shared = np.sin(np.arange(40) / 5.0)[:, np.newaxis]
    own = np.array([[0.0, 1.0, 2.0, 0.0, -1.0, -2.0]])

    expected = own - [[1.0, 1.0, 1.0, -1.0, -1.0, -1.0]]
    np.testing.assert_allclose(run(shared + own), np.repeat(expected, 40, axis=0), atol=1e-15)


def test_a_nan_channel_stays_nan_and_is_left_out_of_the_median() -> None:
    values = np.array([[1.0, np.nan, 5.0, 1.0, 2.0, 3.0], [np.nan, np.nan, np.nan, 1.0, 2.0, 3.0]])

    out = run(values)

    np.testing.assert_array_equal(out[0], [-2.0, np.nan, 2.0, -1.0, 0.0, 1.0])
    assert np.isnan(out[1, :3]).all()  # a measure with no finite channel has no reference
    np.testing.assert_array_equal(out[1, 3:], [-1.0, 0.0, 1.0])


def test_od_channels_are_referenced_per_wavelength() -> None:
    channels = describe_channels(["S1_D1 760", "S1_D1 850", "S1_D2 760", "S1_D2 850"])
    stage = CommonAverage(TapInfo(channels, "OD"))

    out = stage.process(np.zeros(1), np.array([[1.0, 10.0, 3.0, 30.0]]))

    np.testing.assert_array_equal(out, [[-1.0, -10.0, 1.0, 10.0]])


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = rng.normal(size=(120, len(CHANNELS)))
    values[30, 2] = np.nan

    helpers.assert_chunk_invariant(
        lambda: CommonAverage(INPUTS).process, np.arange(120) / 4.0, values
    )


@pytest.mark.parametrize("index", [3, 2])
def test_it_adds_no_delay(index: int) -> None:
    context = PipelineContext(describe_channels(["S1_D1 760", "S1_D1 850"]), 4.0)
    preset = insert_stage(REFERENCE, index, "common_average")

    np.testing.assert_array_equal(METHOD.gain(CommonAverageParams(), context, np.ones(3)), 1.0)
    delays = preset_delays(preset, context)
    assert delays.chain == preset_delays(REFERENCE, context).chain
    assert [stage.label for stage in delays.stages] == ["Butterworth", "Common average"][
        :: 1 if index == 3 else -1
    ]
