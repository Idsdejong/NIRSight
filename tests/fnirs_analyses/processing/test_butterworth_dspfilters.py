"""Tests for processing/butterworth_dspfilters.py: the DSPFilters design, TS's band-pass, the
sections, the gate and TS's exports."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter, freqz, sosfreqz

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable, Status, TapInfo
from fnirs_analyses.processing.butterworth_dspfilters import (
    DSPFILTERS_METHOD,
    TS_IMPLEMENTATION_METHOD,
    ButterworthParams,
    DspFiltersButterworth,
    band_pass_sections,
    butterworth_sections,
    high_pass_sections,
    low_pass_sections,
)
from fnirs_analyses.processing.moving_average import MovingAverageParams
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import StageSettings
from tests.fnirs_analyses import helpers

CHANNELS = describe_channels(["S1_D1 hbo", "S1_D1 hbr", "S1_D1 hbt"])
INPUTS = TapInfo(CHANNELS, "a.u. (×200)")
# At 4 Hz a 0–2 s baseline is samples 0–7; sample 8 is the first processed.
CONTEXT = PipelineContext(CHANNELS, 4.0, baseline=BaselineWindow(0.0, 2.0))
FIRST = 8
FREQS = np.geomspace(0.001, 1.99, 200)
ALL_PARTS = ButterworthParams(
    low_pass=True,
    high_pass=True,
    band_pass=True,
    band_pass_center_hz=0.1,
    band_pass_bandwidth_hz=0.06,
)


def response(sections: np.ndarray) -> np.ndarray:
    return sosfreqz(sections, worN=FREQS, fs=4.0)[1]


def direct_form_ii(values: np.ndarray, sections: np.ndarray) -> np.ndarray:
    """Return TS's Direct Form II sections in series, from rest, by a plain loop."""
    for b0, b1, b2, _, a1, a2 in sections:
        out = np.empty(values.shape)
        v1 = v2 = np.zeros(values.shape[1])
        for row, x in enumerate(values):
            w = (x - a1 * v1) - a2 * v2
            out[row] = (b1 * v1 + b0 * w) + b2 * v2
            v1, v2 = w, v1
        values = out
    return values


def run(params: ButterworthParams, values: np.ndarray, *, ts_form: bool = True) -> np.ndarray:
    stage = DspFiltersButterworth(params, INPUTS, CONTEXT, ts_form=ts_form)
    return stage.process(np.arange(len(values)) / 4.0, values)


@pytest.mark.parametrize("order", [1, 2, 3, 4])
def test_the_low_pass_is_the_bilinear_butterworth(order: int) -> None:
    expected = response(butter(order, 0.2, "low", fs=4.0, output="sos"))

    np.testing.assert_allclose(response(low_pass_sections(order, 0.05)), expected, atol=1e-13)


@pytest.mark.parametrize(("order", "sign"), [(1, -1), (2, 1), (3, -1), (4, 1)])
def test_an_odd_order_high_pass_inverts_the_sign_as_dspfilters_does(order: int, sign: int) -> None:
    expected = response(butter(order, 0.05, "high", fs=4.0, output="sos"))

    np.testing.assert_allclose(
        response(high_pass_sections(order, 0.0125)), sign * expected, atol=1e-13
    )


@pytest.mark.parametrize("order", [1, 2, 3])
def test_the_dspfilters_band_pass_is_the_bilinear_butterworth(order: int) -> None:
    sections = band_pass_sections(order, 0.1 / 4.0, 0.06 / 4.0, ts_form=False)

    expected = response(butter(order, [0.07, 0.13], "bandpass", fs=4.0, output="sos"))
    assert len(sections) == order
    np.testing.assert_allclose(response(sections), expected, atol=1e-13)
    np.testing.assert_allclose(np.abs(sosfreqz(sections, worN=[0.07, 0.13], fs=4.0)[1]), 0.5**0.5)


def test_ts_band_pass_keeps_the_first_section_with_the_full_designs_gain() -> None:
    rate = float(np.float32(10.172772))
    full = band_pass_sections(2, 0.001 / rate, 0.001 / rate, ts_form=False)

    ts = band_pass_sections(2, 0.001 / rate, 0.001 / rate, ts_form=True)

    np.testing.assert_array_equal(ts, full[:1])
    np.testing.assert_allclose(ts[0, :3] / [1, 2, 1], 9.533040578571613e-08, rtol=1e-12)
    np.testing.assert_array_equal(full[1, :3], [1.0, -2.0, 1.0])


@pytest.mark.parametrize(("order", "kept"), [(1, [0]), (3, [0, 2]), (4, [0, 2])])
def test_ts_band_pass_of_other_orders_drops_each_pairs_second_section(
    order: int, kept: list[int]
) -> None:
    full = band_pass_sections(order, 0.025, 0.015, ts_form=False)

    np.testing.assert_array_equal(band_pass_sections(order, 0.025, 0.015, ts_form=True), full[kept])


def test_the_parts_run_in_series_low_high_band() -> None:
    sections = butterworth_sections(ALL_PARTS, 4.0, ts_form=False)

    np.testing.assert_array_equal(
        sections,
        np.concatenate(
            [
                low_pass_sections(2, 0.05),
                high_pass_sections(2, 0.0025),
                band_pass_sections(2, 0.025, 0.015, ts_form=False),
            ]
        ),
    )
    assert butterworth_sections(ButterworthParams(), 4.0, ts_form=True).shape == (0, 6)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"low_pass": True, "low_pass_hz": 2.0}, "low-pass cutoff 2 Hz must be below half"),
        ({"high_pass": True, "high_pass_hz": 3.0}, "high-pass cutoff 3 Hz"),
        ({"band_pass": True, "band_pass_center_hz": 2.5}, "band-pass centre 2.5 Hz"),
    ],
)
def test_a_frequency_at_or_above_half_the_rate_is_unavailable(changes: dict, message: str) -> None:
    with pytest.raises(StageUnavailable, match=message):
        DspFiltersButterworth(ButterworthParams(**changes), INPUTS, CONTEXT, ts_form=True)


@pytest.mark.parametrize("ts_form", [True, False])
def test_the_sections_run_in_ts_direct_form_ii_from_rest(
    ts_form: bool, rng: np.random.Generator
) -> None:
    values = rng.normal(size=(300, 3))

    out = run(ALL_PARTS, values, ts_form=ts_form)

    sections = butterworth_sections(ALL_PARTS, 4.0, ts_form=ts_form)
    np.testing.assert_allclose(
        out[FIRST:], direct_form_ii(values[FIRST:], sections), rtol=0, atol=1e-12
    )
    np.testing.assert_array_equal(out[:FIRST], 0.0)


def test_no_part_passes_the_input(rng: np.random.Generator) -> None:
    values = rng.normal(size=(30, 3))

    np.testing.assert_array_equal(run(ButterworthParams(), values)[FIRST:], values[FIRST:])


def test_the_baseline_rows_are_zero_and_leave_the_state_alone(rng: np.random.Generator) -> None:
    values = rng.normal(size=(100, 3))
    later = values.copy()
    later[:FIRST] = 1e6

    np.testing.assert_array_equal(run(ALL_PARTS, later), run(ALL_PARTS, values))


def test_a_non_finite_sample_gives_nan_and_is_skipped(rng: np.random.Generator) -> None:
    values = rng.normal(size=(120, 3))
    values[40, 1] = np.nan

    out = run(ALL_PARTS, values)

    assert np.isnan(out[40, 1]) and np.isfinite(np.delete(out, 40, axis=0)).all()
    column = np.delete(values[:, 1], 40)
    expected = run(ALL_PARTS, np.column_stack([column] * 3))[:, 0]
    np.testing.assert_array_equal(np.delete(out[:, 1], 40), expected)


@pytest.mark.parametrize("method", [TS_IMPLEMENTATION_METHOD, DSPFILTERS_METHOD])
def test_the_gain_is_the_impulse_response(method) -> None:
    impulse = np.zeros((6000, 3))
    impulse[FIRST] = 1.0
    params = ButterworthParams(low_pass=True, high_pass=True, high_pass_hz=0.05)
    stage = method.build(params, INPUTS, CONTEXT)

    response = stage.process(np.arange(6000) / 4.0, impulse)[FIRST:, 0]

    freqs = np.linspace(0.0, 2.0, 64)
    _, expected = freqz(response, worN=freqs, fs=4.0)
    np.testing.assert_allclose(method.gain(params, CONTEXT, freqs), expected, atol=1e-10)


def test_the_methods_and_defaults() -> None:
    assert (TS_IMPLEMENTATION_METHOD.status, DSPFILTERS_METHOD.status) == (
        Status.VERIFIED,
        Status.UNVERIFIED,
    )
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


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = rng.normal(size=(250, 3))
    values[30, 2] = np.nan

    helpers.assert_chunk_invariant(
        lambda: DspFiltersButterworth(ALL_PARTS, INPUTS, CONTEXT, ts_form=True).process,
        np.arange(250) / 4.0,
        values,
    )


def ts_export_rows(ts_source: Path, *stages: StageSettings) -> np.ndarray:
    recording = read_nirs(ts_source)
    rows = Pipeline.build(helpers.ts_preset(*stages), helpers.ts_export_context(recording)).push(
        recording.times, recording.intensities
    )
    return rows["filtered"]


@pytest.mark.data
@pytest.mark.parametrize("method", ["ts_implementation", "dspfilters"])
@pytest.mark.parametrize(
    ("export", "params"),
    [
        ("bw-lp", ButterworthParams(low_pass=True)),
        ("bw-lp3", ButterworthParams(low_pass=True, low_pass_order=3)),
        ("bw-hp", ButterworthParams(high_pass=True)),
        ("bw-lphp", ButterworthParams(low_pass=True, high_pass=True)),
    ],
)
def test_the_low_and_high_pass_equal_ts_exports(
    ts_source: Path,
    ts_export: Callable[[str], Path],
    method: str,
    export: str,
    params: ButterworthParams,
) -> None:
    ours = ts_export_rows(ts_source, StageSettings("butterworth", method, params))

    exported = helpers.ts_export_rows(ts_export(export), filtered=True)
    helpers.assert_matches_ts_export(ours, exported, relative=1e-10)


@pytest.mark.data
def test_ts_band_pass_equals_ts_export(ts_source: Path, ts_export: Callable[[str], Path]) -> None:
    params = ButterworthParams(band_pass=True)

    ours = ts_export_rows(ts_source, StageSettings("butterworth", "ts_implementation", params))

    exported = helpers.ts_export_rows(ts_export("bw-bp"), filtered=True)
    helpers.assert_matches_ts_export(ours, exported, relative=1e-6)


@pytest.mark.data
def test_a_family_reads_the_previous_ones_output(
    ts_source: Path, ts_export: Callable[[str], Path]
) -> None:
    ours = ts_export_rows(
        ts_source,
        StageSettings("moving_average", "standard", MovingAverageParams(low_pass=False)),
        StageSettings("butterworth", "ts_implementation", ButterworthParams(low_pass=True)),
    )

    exported = helpers.ts_export_rows(ts_export("ma_bw"), filtered=True)
    helpers.assert_matches_ts_export(ours, exported, relative=1e-12)
