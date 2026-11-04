"""Tests for processing/frequency_response.py: the filter stages' responses and group delays, and
the chain's."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from scipy.signal import group_delay, sosfreqz

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.filters import BandPassParams, bandpass_sos
from fnirs_analyses.processing.frequency_response import (
    DELAY_REFERENCE_HZ,
    HAEMODYNAMIC_BAND_HZ,
    chain_gain,
    preset_delays,
    stage_delays,
    stage_gains,
)
from fnirs_analyses.processing.moving_average import METHOD as MOVING_AVERAGE
from fnirs_analyses.processing.moving_average import MovingAverageParams, window_length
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


# group delay


def boxcar_preset(**params: object) -> Preset:
    return Preset(
        "Boxcar",
        (
            *REFERENCE.stages[:2],
            StageSettings("moving_average", params=MovingAverageParams(**params)),
        ),
    )


LOW_PASS_ONLY = {"low_pass": True, "low_pass_order": 1, "high_pass": False}


def test_a_butterworths_delay_is_the_sum_of_its_sections() -> None:
    below_nyquist = FREQS[FREQS < 1.5]

    (found,) = stage_delays(REFERENCE, CONTEXT, below_nyquist)

    sections = bandpass_sos(BandPassParams(), 4.0)
    expected = sum(
        group_delay((section[:3], section[3:]), w=below_nyquist, fs=4.0)[1] / 4.0
        for section in sections
    )
    assert (found.index, found.label, found.reason) == (2, "Butterworth", "")
    np.testing.assert_allclose(found.delay_seconds, expected, rtol=1e-5)


def test_a_boxcars_delay_is_half_its_length_at_every_frequency() -> None:
    preset = boxcar_preset(**LOW_PASS_ONLY, low_pass_hz=0.4)
    length = window_length(0.4, 4.0)
    below_the_first_zero = FREQS[FREQS < 0.9 * 4.0 / length]

    (found,) = stage_delays(preset, CONTEXT, below_the_first_zero)

    np.testing.assert_allclose(found.delay_seconds, (length - 1) / 2 / 4.0, rtol=1e-6)


def test_the_delay_is_in_seconds_of_the_input_when_the_filter_counts_at_another_rate() -> None:
    preset = boxcar_preset(**LOW_PASS_ONLY, low_pass_hz=0.4)
    faster = replace(CONTEXT, processing_sample_rate_hz=8.0)
    low = np.array([0.01, 0.05])

    (found,) = stage_delays(preset, faster, low)

    length = window_length(0.4, 8.0)  # counted at 8 Hz, but a sample still lasts 1 / 4 s
    assert length != window_length(0.4, 4.0)
    np.testing.assert_allclose(found.delay_seconds, (length - 1) / 2 / 4.0, rtol=1e-6)


def test_the_delay_is_undefined_at_a_zero_of_the_gain() -> None:
    preset = boxcar_preset(**LOW_PASS_ONLY, low_pass_hz=0.4)
    first_zero = 4.0 / window_length(0.4, 4.0)

    (found,) = stage_delays(preset, CONTEXT, np.array([0.5 * first_zero, first_zero]))

    assert np.isfinite(found.delay_seconds[0])
    assert np.isnan(found.delay_seconds[1])


def test_a_frequency_of_zero_has_no_delay() -> None:
    with pytest.raises(ValueError, match="frequencies > 0 Hz"):
        stage_delays(REFERENCE, CONTEXT, np.array([0.0, 0.1]))


def test_the_chain_delay_is_the_sum_of_the_stages() -> None:
    preset = insert_stage(REFERENCE, 3, "exponential_moving_average")

    found = preset_delays(preset, CONTEXT)

    butterworth, smoothing = stage_delays(preset, CONTEXT, np.array([DELAY_REFERENCE_HZ]))
    first, second = found.stages
    assert first.delay.at_reference_seconds == pytest.approx(butterworth.delay_seconds[0])
    assert second.delay.at_reference_seconds == pytest.approx(smoothing.delay_seconds[0])
    assert found.chain.at_reference_seconds == pytest.approx(
        butterworth.delay_seconds[0] + smoothing.delay_seconds[0]
    )
    assert found.unknown == ()
    assert found.known_stages == found.chain


def test_a_summary_gives_the_lowest_and_highest_in_the_band() -> None:
    band = np.geomspace(*HAEMODYNAMIC_BAND_HZ, 100)
    (curve,) = stage_delays(REFERENCE, CONTEXT, band)

    (stage,) = preset_delays(REFERENCE, CONTEXT).stages

    assert stage.delay.band_low_seconds == curve.delay_seconds.min()
    assert stage.delay.band_high_seconds == curve.delay_seconds.max()
    assert (
        stage.delay.band_low_seconds
        < stage.delay.at_reference_seconds
        < stage.delay.band_high_seconds
    )


def test_a_stage_without_a_response_makes_the_chain_unknown_not_zero() -> None:
    preset = insert_stage(REFERENCE, 3, "linear_detrend")
    without = preset_delays(REFERENCE, CONTEXT)

    found = preset_delays(preset, CONTEXT)

    assert [stage.label for stage in found.unknown] == ["Linear detrend"]
    assert found.unknown[0].reason == "no frequency response: it changes with every sample"
    assert np.isnan(found.unknown[0].delay.at_reference_seconds)
    assert np.isnan(found.chain.at_reference_seconds)
    assert np.isnan(found.chain.band_high_seconds)
    assert found.known_stages == without.chain


def test_a_preset_without_filters_delays_nothing() -> None:
    found = preset_delays(set_enabled(REFERENCE, 2, False), CONTEXT)

    assert found.stages == ()
    assert found.chain.at_reference_seconds == 0.0
    assert (found.chain.band_low_seconds, found.chain.band_high_seconds) == (0.0, 0.0)
