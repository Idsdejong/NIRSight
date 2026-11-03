"""Tests for analysis/response/design.py: condition predictors and the confound columns."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.analysis.response.design import boxcar, confounds, design, high_pass_cycles
from fnirs_analyses.analysis.response.hrf import two_gamma
from fnirs_analyses.analysis.response.settings import ResponseSettings
from fnirs_analyses.core.events import Block

TIMES = np.arange(0, 120, 0.25)


def test_a_boxcar_covers_its_blocks_and_an_open_block_to_the_end() -> None:
    column = boxcar(TIMES, [Block(10.0, 20.0, "3"), Block(100.0, None, "3")])

    assert column[TIMES == 10.0] == 1 and column[TIMES == 20.0] == 0
    assert column[-1] == 1 and column.sum() == 40 + 80


def test_conditions_come_first_and_one_without_blocks_in_range_is_left_out() -> None:
    blocks = {"3": [Block(10.0, 20.0, "3")], "4": [Block(500.0, 510.0, "4")]}

    result = design(TIMES, blocks, two_gamma(4.0), ResponseSettings())

    assert result.conditions == ("3",)
    assert result.names == (
        "3",
        "constant",
        "linear",
        "sin 1",
        "cos 1",
        "sin 2",
        "cos 2",
        "sin 3",
        "cos 3",
    )
    assert result.matrix.shape == (len(TIMES), 9)
    assert not result.matrix.flags.writeable


def test_confounds_keep_their_values_as_data_grow() -> None:
    settings = ResponseSettings()
    early, _ = confounds(TIMES[:100], 0.0, settings)
    late, _ = confounds(TIMES, 0.0, settings)

    np.testing.assert_array_equal(early, late[:100])


@pytest.mark.parametrize(
    ("cutoff", "seconds", "cycles"), [(0.006, 600.0, 3), (0.01, 300.0, 3), (0.001, 600.0, 0)]
)
def test_the_high_pass_set_has_floor_cutoff_times_length_cycles(
    cutoff: float, seconds: float, cycles: int
) -> None:
    settings = ResponseSettings(high_pass_cutoff_hz=cutoff, expected_run_seconds=seconds)

    assert high_pass_cycles(settings) == cycles


def test_confounds_follow_the_settings() -> None:
    _, names = confounds(TIMES, 0.0, ResponseSettings(linear=False, high_pass=False))

    assert names == ("constant",)
