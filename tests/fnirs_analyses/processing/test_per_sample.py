"""Tests for processing/per_sample.py: the rate, rounding, sample numbers and baseline gate."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.per_sample import (
    SampleGate,
    baseline_start_index,
    first_ready_index,
    processing_rate,
    q_round,
)

CHANNELS = describe_channels(["S1_D1 760", "S1_D1 850"])
FILE_RATE_HZ = 10.172526041668258


def context(**changes: object) -> PipelineContext:
    values = {"baseline": BaselineWindow(0.0, 20.0), **changes}
    return PipelineContext(CHANNELS, FILE_RATE_HZ, **values)  # type: ignore[arg-type]


def test_the_rate_is_the_float32_of_the_setting_or_else_the_sources_rate() -> None:
    assert processing_rate(context(processing_sample_rate_hz=10.172772)) == 10.172772407531738
    assert processing_rate(context()) == float(np.float32(FILE_RATE_HZ))


@pytest.mark.parametrize(
    ("value", "rounded"), [(203.455, 203), (2.5, 3), (2.4999, 2), (0.0, 0), (-2.5, -3)]
)
def test_q_round_rounds_halves_away_from_zero(value: float, rounded: int) -> None:
    assert q_round(value) == rounded


def test_the_baseline_ends_at_sample_203_at_10_172772_hz() -> None:
    at_rate = context(processing_sample_rate_hz=10.172772)

    assert first_ready_index(at_rate) == 203
    assert baseline_start_index(at_rate) == 0
    assert baseline_start_index(context(baseline=BaselineWindow(5.5, 20.0))) == 55


def test_without_a_baseline_no_sample_is_ready() -> None:
    no_baseline = context(baseline=None)
    gate = SampleGate(no_baseline)

    assert first_ready_index(no_baseline) is None
    assert baseline_start_index(no_baseline) is None
    assert not gate.ready(gate.take(500)).any()


def test_the_gate_numbers_samples_across_calls() -> None:
    gate = SampleGate(context(baseline=BaselineWindow(0.0, 0.3)))

    first, empty, second = gate.take(2), gate.take(0), gate.take(3)

    np.testing.assert_array_equal(first, [0, 1])
    assert empty.shape == (0,)
    np.testing.assert_array_equal(second, [2, 3, 4])
    np.testing.assert_array_equal(gate.ready(second), [False, True, True])
