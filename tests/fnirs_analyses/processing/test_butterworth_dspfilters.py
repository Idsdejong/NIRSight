"""Tests for processing/butterworth_dspfilters.py: placeholders with TS's settings."""

from __future__ import annotations

import pytest

from fnirs_analyses.processing.base import Status
from fnirs_analyses.processing.butterworth_dspfilters import (
    DSPFILTERS_METHOD,
    TS_IMPLEMENTATION_METHOD,
    ButterworthParams,
)


def test_both_methods_are_placeholders_with_ts_defaults() -> None:
    assert {TS_IMPLEMENTATION_METHOD.status, DSPFILTERS_METHOD.status} == {Status.PLACEHOLDER}
    assert ButterworthParams() == ButterworthParams(
        False, 2, 0.2, False, 2, 0.01, False, 2, 0.001, 0.001
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"band_pass_order": 0}, "band-pass order"),
        ({"band_pass_center_hz": 0.0}, "band-pass cutoff"),
        ({"band_pass_bandwidth_hz": 0.0}, "band-pass bandwidth must be a number > 0"),
    ],
)
def test_bad_params_raise(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ButterworthParams(**changes)
