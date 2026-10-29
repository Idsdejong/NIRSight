"""Tests for processing/base.py: the context's checks and a method's description."""

from __future__ import annotations

import math

import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import Method, PipelineContext, Status
from fnirs_analyses.processing.filters import BandPassParams

CHANNELS = describe_channels(["S1_D1 760", "S1_D1 850"])


def test_the_context_takes_an_age_and_ts_rate() -> None:
    context = PipelineContext(
        CHANNELS, 4.0, participant_age_years=30, processing_sample_rate_hz=10.17
    )

    assert (context.participant_age_years, context.processing_sample_rate_hz) == (30, 10.17)
    assert PipelineContext(CHANNELS, 4.0).participant_age_years is None


@pytest.mark.parametrize("age", [-1, 2.5, True, "30"])
def test_a_bad_age_raises(age: object) -> None:
    with pytest.raises(ValueError, match="whole number of years ≥ 0"):
        PipelineContext(CHANNELS, 4.0, participant_age_years=age)  # type: ignore[arg-type]


@pytest.mark.parametrize("rate", [0.0, -1.0, math.nan, math.inf, True])
def test_a_bad_ts_rate_raises(rate: object) -> None:
    with pytest.raises(ValueError, match="The processing sample rate must be a number > 0 Hz"):
        PipelineContext(CHANNELS, 4.0, processing_sample_rate_hz=rate)  # type: ignore[arg-type]


def _build(params: object, inputs: object, context: object) -> object:
    return object()


@pytest.mark.parametrize(
    ("build", "status"),
    [(_build, Status.PLACEHOLDER), (None, Status.STANDARD), (None, Status.VERIFIED)],
)
def test_only_a_placeholder_has_no_factory(build: object, status: Status) -> None:
    with pytest.raises(ValueError, match="a placeholder has no factory"):
        Method("Odd", BandPassParams, build, status, "tests")  # type: ignore[arg-type]
