"""Tests for processing/pipeline.py: taps, wiring, missing taps, input checks and S01R1."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow, ProtocolBaseline, resolve
from fnirs_analyses.core.protocol import Protocol, load_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.beer_lambert import PRAHL, BeerLambert
from fnirs_analyses.processing.filters import BandPassParams, butterworth_bandpass
from fnirs_analyses.processing.optical_density import OpticalDensity
from fnirs_analyses.processing.pipeline import TAPS, Pipeline, Tap
from fnirs_analyses.processing.presets import REFERENCE, Preset, StageSettings
from tests.fnirs_analyses import helpers

N_PAIRS = 4
OD, BEER_LAMBERT, BANDPASS = REFERENCE.stages


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording(n_pairs=N_PAIRS))


def context_of(recording: Recording, **changes: object) -> PipelineContext:
    context = PipelineContext(
        recording.channels, recording.sfreq, recording.montage, BaselineWindow(0.0, 20.0)
    )
    return replace(context, **changes)


def push_all(preset: Preset, context: PipelineContext, recording: Recording) -> dict:
    return Pipeline.build(preset, context).push(recording.times, recording.intensities)


def test_taps_have_their_channels_and_units(recording: Recording) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording))

    assert pipeline.taps == TAPS
    assert pipeline.unavailable == {}
    assert pipeline.tap("raw").channels == recording.channels
    assert [pipeline.tap(tap).unit for tap in TAPS] == ["a.u.", "OD", "µM", "µM"]
    assert len(pipeline.tap("od").channels) == 2 * N_PAIRS
    for tap in ("hb", "filtered"):
        names = [channel.name for channel in pipeline.tap(tap).channels]
        assert len(names) == 3 * N_PAIRS
        assert names[:2] == ["S1_D1 hbo", "S2_D2 hbo"]
    assert pipeline.preset is REFERENCE
    assert pipeline.last_time is None


def test_push_returns_read_only_rows_per_tap_and_leaves_the_input_writable(
    recording: Recording,
) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording))
    values = recording.intensities.copy()

    rows = pipeline.push(recording.times, values)

    assert list(rows) == list(TAPS)
    for tap, array in rows.items():
        assert array.shape == (len(recording.times), len(pipeline.tap(tap).channels))
        assert not array.flags.writeable
    assert values.flags.writeable
    np.testing.assert_array_equal(rows["raw"], recording.intensities)
    assert pipeline.last_time == recording.times[-1]


def test_taps_equal_the_stages_composed_by_hand(recording: Recording) -> None:
    rows = push_all(REFERENCE, context_of(recording), recording)

    od = OpticalDensity(recording.channels, BaselineWindow(0.0, 20.0))
    od_rows = od.process(recording.times, recording.intensities)
    hb = BeerLambert(od.output_channels, recording.montage, PRAHL, {760: 6.0, 850: 6.0})
    hb_rows = hb.process(recording.times, od_rows)
    bandpass = butterworth_bandpass(
        hb.output_channels, "µM", recording.sfreq, low_hz=0.01, high_hz=0.2, order=2
    )
    np.testing.assert_array_equal(rows["od"], od_rows)
    np.testing.assert_array_equal(rows["hb"], hb_rows)
    np.testing.assert_array_equal(rows["filtered"], bandpass.process(recording.times, hb_rows))


def tap_step(context: PipelineContext, tap: Tap) -> helpers.Step:
    pipeline = Pipeline.build(REFERENCE, context)
    return lambda times, values: pipeline.push(times, values)[tap]


@pytest.mark.parametrize("tap", TAPS)
def test_chunking_does_not_change_any_tap(recording: Recording, tap: Tap) -> None:
    context = context_of(recording)

    helpers.assert_chunk_invariant(
        lambda: tap_step(context, tap), recording.times, recording.intensities
    )


def test_without_positions_only_raw_and_od_exist(recording: Recording) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording, montage=None))

    rows = pipeline.push(recording.times, recording.intensities)

    assert pipeline.taps == ("raw", "od")
    assert set(pipeline.unavailable) == {"hb", "filtered"}
    assert all("No optode positions" in reason for reason in pipeline.unavailable.values())
    assert list(rows) == ["raw", "od"]
    with pytest.raises(ValueError, match="The hb tap is unavailable: No optode positions"):
        pipeline.tap("hb")


def test_without_a_baseline_every_processed_tap_is_nan(recording: Recording) -> None:
    rows = push_all(REFERENCE, context_of(recording, baseline=None), recording)

    for tap in ("od", "hb", "filtered"):
        assert np.isnan(rows[tap]).all()


def test_a_band_edge_above_nyquist_leaves_hb_but_not_filtered(recording: Recording) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording, sfreq=0.3))

    assert pipeline.taps == ("raw", "od", "hb")
    assert "half the sample rate" in pipeline.unavailable["filtered"]


def test_without_enabled_filters_filtered_equals_hb(recording: Recording) -> None:
    off = StageSettings("butterworth", enabled=False)
    for stages in [(OD, BEER_LAMBERT), (OD, BEER_LAMBERT, off)]:
        rows = push_all(Preset("Plain", stages), context_of(recording), recording)

        np.testing.assert_array_equal(rows["filtered"], rows["hb"])


def test_filters_run_in_order(recording: Recording) -> None:
    second = StageSettings("butterworth", params=BandPassParams(0.02, 0.1, 1))
    off = StageSettings("butterworth", enabled=False)
    preset = Preset("Two", (OD, BEER_LAMBERT, BANDPASS, off, second))

    rows = push_all(preset, context_of(recording), recording)

    channels = Pipeline.build(preset, context_of(recording)).tap("hb").channels
    once = butterworth_bandpass(channels, "µM", 4.0, low_hz=0.01, high_hz=0.2, order=2)
    twice = butterworth_bandpass(channels, "µM", 4.0, low_hz=0.02, high_hz=0.1, order=1)
    expected = twice.process(recording.times, once.process(recording.times, rows["hb"]))
    np.testing.assert_array_equal(rows["filtered"], expected)


def doubling() -> StageSettings:
    return StageSettings(helpers.DOUBLING_KIND)


def test_a_preset_with_placeholders_is_refused(
    recording: Recording, placeholder_preset: Preset
) -> None:
    with pytest.raises(
        NotImplementedError, match=r"placeholder methods: Test placeholder \(placeholder\)"
    ):
        Pipeline.build(placeholder_preset, context_of(recording))


@pytest.mark.usefixtures("test_kinds")
def test_a_stage_between_od_and_beer_lambert_is_part_of_the_od_tap(recording: Recording) -> None:
    plain = push_all(REFERENCE, context_of(recording), recording)

    preset = Preset("Doubled OD", (OD, doubling(), BEER_LAMBERT, BANDPASS))
    rows = push_all(preset, context_of(recording), recording)

    for tap in ("od", "hb", "filtered"):
        np.testing.assert_array_equal(rows[tap], 2 * plain[tap])


@pytest.mark.usefixtures("test_kinds")
def test_a_stage_before_od_leaves_the_raw_tap_alone(recording: Recording) -> None:
    preset = Preset("Doubled raw", (doubling(), OD, BEER_LAMBERT))

    rows = push_all(preset, context_of(recording), recording)

    od = OpticalDensity(recording.channels, BaselineWindow(0.0, 20.0))
    np.testing.assert_array_equal(rows["raw"], recording.intensities)
    np.testing.assert_array_equal(
        rows["od"], od.process(recording.times, 2 * recording.intensities)
    )


@pytest.mark.usefixtures("test_kinds")
def test_a_stage_after_beer_lambert_is_part_of_the_filtered_tap(recording: Recording) -> None:
    plain = push_all(Preset("Plain", (OD, BEER_LAMBERT)), context_of(recording), recording)

    rows = push_all(
        Preset("Doubled Hb", (OD, BEER_LAMBERT, doubling())), context_of(recording), recording
    )

    np.testing.assert_array_equal(rows["hb"], plain["hb"])
    np.testing.assert_array_equal(rows["filtered"], 2 * plain["hb"])


@pytest.mark.usefixtures("test_kinds")
def test_an_unavailable_raw_stage_leaves_only_the_raw_tap(recording: Recording) -> None:
    unavailable = StageSettings(helpers.UNAVAILABLE_KIND)
    preset = Preset("Unavailable", (unavailable, OD, BEER_LAMBERT))

    pipeline = Pipeline.build(preset, context_of(recording))

    assert pipeline.taps == ("raw",)
    assert pipeline.unavailable == dict.fromkeys(
        ("od", "hb", "filtered"), "The test stage can't handle this data"
    )


@pytest.mark.parametrize(
    ("chunks", "message"),
    [
        ([[0.0, 0.0]], "got 0.0 after 0.0"),
        ([[0.0, 1.0], [1.0]], "got 1.0 after 1.0"),
        ([[0.0, np.nan]], "must be finite"),
    ],
    ids=["within a chunk", "across pushes", "nan"],
)
def test_times_that_do_not_increase_raise(
    recording: Recording, chunks: list[list[float]], message: str
) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording))
    n_channels = len(recording.channels)

    with pytest.raises(ValueError, match=message):
        for times in chunks:
            pipeline.push(np.array(times), np.ones((len(times), n_channels)))


def test_a_wrong_shape_raises(recording: Recording) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording))

    with pytest.raises(ValueError, match=r"values \(k, 8\)"):
        pipeline.push(np.array([0.0]), np.ones((1, 7)))


def test_an_empty_push_gives_empty_rows(recording: Recording) -> None:
    pipeline = Pipeline.build(REFERENCE, context_of(recording))

    rows = pipeline.push(np.empty(0), np.empty((0, 2 * N_PAIRS)))

    assert {tap: array.shape for tap, array in rows.items()} == {
        "raw": (0, 8),
        "od": (0, 8),
        "hb": (0, 12),
        "filtered": (0, 12),
    }
    assert pipeline.last_time is None


def test_an_unknown_tap_raises(recording: Recording) -> None:
    with pytest.raises(ValueError, match="Unknown tap 'hbo'"):
        Pipeline.build(REFERENCE, context_of(recording)).tap("hbo")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# S01R1 with the Reference preset: the M2 milestone
# ---------------------------------------------------------------------------

S1_D1_ROW = 391  # t = 100.096 s
BASELINE_SAMPLES = 78  # the protocol baseline is 0.0–19.968 s


@pytest.fixture
def s01r1(s01_nirs: Callable[[int], Path]) -> tuple[Recording, PipelineContext, Protocol]:
    recording = read_nirs(s01_nirs(1))
    start = float(recording.times[0])
    times = recording.times - start
    triggers = [Trigger(trigger.time - start, trigger.value) for trigger in recording.triggers]
    protocol = load_protocol(helpers.REPO_ROOT / "protocols" / "finger_tapping_2025.json")
    window = resolve(ProtocolBaseline(), 0.0, triggers, protocol)
    context = PipelineContext(recording.channels, recording.sfreq, recording.montage, window)
    recording = replace(recording, times=times, triggers=tuple(triggers))
    return recording, context, protocol


@pytest.mark.data
def test_s01r1_gives_the_planned_hb(s01r1: tuple[Recording, PipelineContext, Protocol]) -> None:
    recording, context, _ = s01r1
    pipeline = Pipeline.build(REFERENCE, context)

    rows = pipeline.push(recording.times, recording.intensities)

    assert context.baseline == BaselineWindow(0.0, pytest.approx(19.968, abs=1e-3))
    assert rows["hb"].shape == (1367, 144)
    hb_names = [channel.name for channel in pipeline.tap("hb").channels]
    assert (hb_names[0], hb_names[48]) == ("S1_D1 hbo", "S1_D1 hbr")
    for tap in ("od", "hb", "filtered"):
        assert np.isnan(rows[tap][:BASELINE_SAMPLES]).all()
        assert np.isfinite(rows[tap][BASELINE_SAMPLES:]).all()
    assert recording.times[S1_D1_ROW] == pytest.approx(100.096, abs=1e-3)
    np.testing.assert_allclose(
        [rows["hb"][S1_D1_ROW, 0], rows["hb"][S1_D1_ROW, 48]],
        [0.2814681464282381, 0.014023169032416504],
        rtol=1e-9,
    )
    np.testing.assert_allclose(
        [rows["filtered"][S1_D1_ROW, 0], rows["filtered"][S1_D1_ROW, 48]],
        [0.03922289402989404, -0.006046685475257135],
        rtol=1e-9,
    )
    assert np.nanmax(np.abs(rows["hb"])) < 10


@pytest.mark.data
def test_s01r1_hbo_rises_after_tapping(s01r1: tuple[Recording, PipelineContext, Protocol]) -> None:
    recording, context, protocol = s01r1
    filtered = Pipeline.build(REFERENCE, context).push(recording.times, recording.intensities)
    hbo = filtered["filtered"][:, :48]

    def mean_after(values: tuple[int, ...]) -> np.ndarray:
        onsets = [trigger.time for trigger in recording.triggers if trigger.value in values]
        rows = [(recording.times >= t + 3) & (recording.times < t + 12) for t in onsets]
        return np.mean([hbo[row].mean(axis=0) for row in rows], axis=0)

    task, rest = mean_after(protocol.values_for("tapping")), mean_after(protocol.values_for("rest"))

    assert np.sum(task > rest) >= 40


@pytest.mark.data
def test_s01r1_filtered_does_not_depend_on_chunking(
    s01r1: tuple[Recording, PipelineContext, Protocol],
) -> None:
    recording, context, _ = s01r1

    helpers.assert_chunk_invariant(
        lambda: tap_step(context, "filtered"), recording.times, recording.intensities
    )
