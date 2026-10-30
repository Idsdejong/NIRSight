"""Tests for processing/frequency_response.py: the filter stages' responses and the chain's."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import sosfreqz

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.filters import BandPassParams, bandpass_sos
from fnirs_analyses.processing.frequency_response import chain_gain, stage_gains
from fnirs_analyses.processing.moving_average import METHOD as MOVING_AVERAGE
from fnirs_analyses.processing.moving_average import MovingAverageParams
from fnirs_analyses.processing.preset_editing import insert_stage, set_enabled, set_param
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, Preset, StageSettings

CONTEXT = PipelineContext(describe_channels(["S1_D1 760", "S1_D1 850"]), 4.0)
FREQS = np.geomspace(0.001, 2.0, 50)


def test_the_reference_band_pass_is_its_sections_response() -> None:
    (gain,) = stage_gains(REFERENCE, CONTEXT, FREQS)

    _, expected = sosfreqz(bandpass_sos(BandPassParams(), 4.0), worN=FREQS, fs=4.0)
    assert (gain.index, gain.label, gain.reason) == (2, "Butterworth", "")
    np.testing.assert_array_equal(gain.gain, expected)
    np.testing.assert_array_equal(chain_gain((gain,), FREQS), expected)


def test_the_chain_multiplies_the_stages_in_order() -> None:
    preset = insert_stage(TS_INSPIRED, 3, "butterworth")

    first, second = stage_gains(preset, CONTEXT, FREQS)

    assert (first.index, second.index) == (2, 3)
    np.testing.assert_allclose(
        first.gain, MOVING_AVERAGE.gain(MovingAverageParams(), CONTEXT, FREQS), rtol=0, atol=0
    )
    np.testing.assert_array_equal(chain_gain((first, second), FREQS), first.gain * second.gain)


def test_conversions_and_disabled_stages_are_left_out() -> None:
    assert stage_gains(set_enabled(REFERENCE, 2, False), CONTEXT, FREQS) == ()
    np.testing.assert_array_equal(chain_gain((), FREQS), np.ones(len(FREQS)))


def test_a_stage_without_a_response_says_why_and_the_chain_leaves_it_out() -> None:
    preset = insert_stage(REFERENCE, 3, "linear_detrend")

    band_pass, detrend = stage_gains(preset, CONTEXT, FREQS)

    assert (detrend.label, detrend.gain) == ("Linear detrend", None)
    assert detrend.reason == "no frequency response: it changes with every sample"
    np.testing.assert_array_equal(chain_gain((band_pass, detrend), FREQS), band_pass.gain)


def test_a_placeholder_has_no_response(placeholder_preset: Preset) -> None:
    *_, placeholder = stage_gains(placeholder_preset, CONTEXT, FREQS)

    assert (placeholder.label, placeholder.gain) == ("Test placeholder", None)
    assert placeholder.reason == "a placeholder, not written yet"


def test_a_band_above_nyquist_has_no_response() -> None:
    preset = set_param(REFERENCE, 2, "high_hz", 3.0)

    (gain,) = stage_gains(preset, CONTEXT, FREQS)

    assert gain.gain is None
    assert gain.reason.startswith("Band-pass upper edge 3 Hz must be below half the sample rate")


@pytest.mark.parametrize("domain_index", [0, 1])
def test_filters_before_beer_lambert_count_too(domain_index: int) -> None:
    preset = Preset(
        "Early",
        (
            *REFERENCE.stages[:domain_index],
            StageSettings("moving_average"),
            *REFERENCE.stages[domain_index:2],
        ),
    )

    (gain,) = stage_gains(preset, CONTEXT, FREQS)

    assert gain.index == domain_index
