"""Tests for processing/exponential_moving_average.py: a placeholder and its parameters."""

from __future__ import annotations

import pytest

from fnirs_analyses.processing.base import Status
from fnirs_analyses.processing.exponential_moving_average import (
    METHOD,
    ExponentialMovingAverageParams,
)


def test_it_is_a_placeholder_with_its_defaults() -> None:
    assert (METHOD.status, METHOD.build) == (Status.PLACEHOLDER, None)
    assert ExponentialMovingAverageParams() == ExponentialMovingAverageParams(
        False, 2, 0.4, False, 2, 0.03
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"low_pass_order": 0}, "low-pass order"), ({"high_pass_hz": -1.0}, "high-pass cutoff")],
)
def test_bad_params_raise(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ExponentialMovingAverageParams(**changes)
