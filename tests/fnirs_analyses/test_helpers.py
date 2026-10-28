"""Tests for the shared helpers: they are the oracles of later tests, so they are tested too."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.analysis.quality_tracker import QualityTracker
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.sources.base import FeedStatus
from tests.fnirs_analyses import helpers


class RunningMax:
    """A causal step: each output row is the maximum of all rows so far."""

    def __init__(self, n_channels: int) -> None:
        self.maximum = np.full(n_channels, -np.inf)

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        out = np.maximum.accumulate(np.vstack([self.maximum, values]), axis=0)[1:]
        if len(out):
            self.maximum = out[-1]
        return out


def chunk_mean_removed(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """A non-causal step: it subtracts the mean of whatever chunk it gets."""
    return values - values.mean(axis=0)


def doubled_in_place(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    values *= 2
    return values


# ---------------------------------------------------------------------------
# synthetic_recording
# ---------------------------------------------------------------------------


def test_synthetic_recording_layout() -> None:
    recording = helpers.synthetic_recording(n_pairs=3, sfreq=4.0)

    assert recording.intensities.shape == (480, 6)
    assert recording.times[-1] == pytest.approx(119.75)
    assert recording.channel_names[:3] == ("S1_D1 760", "S2_D2 760", "S3_D3 760")
    assert recording.channel_names[3] == "S1_D1 850"
    assert recording.trigger_values.tolist() == [1, 3, 2, 3, 2, 3, 2, 3, 2]
    assert recording.trigger_times[:3].tolist() == [0.0, 20.0, 30.0]


def test_synthetic_truth_is_zero_before_the_first_task_and_follows_the_tasks() -> None:
    recording = helpers.synthetic_recording()
    end_of_first_task = np.searchsorted(recording.times, 30.0) - 1

    assert np.all(recording.hbo_um[recording.times < 20] == 0)
    assert recording.hbo_um[end_of_first_task, 0] == pytest.approx(1 - math.exp(-10 / 3), 0.02)
    assert recording.hbo_um[end_of_first_task, -1] < recording.hbo_um[end_of_first_task, 0]
    np.testing.assert_allclose(recording.hbr_um, -recording.hbo_um / 3)


def test_synthetic_intensities_invert_to_the_truth() -> None:
    recording = helpers.synthetic_recording()
    n_pairs = len(recording.pair_names)
    baseline = recording.times < 20

    od = -np.log(recording.intensities / recording.intensities[baseline].mean(axis=0))
    od_by_pair = np.stack([od[:, :n_pairs], od[:, n_pairs:]], axis=-1)
    extinction = math.log(10) * np.array([helpers.PRAHL[nm] for nm in recording.wavelengths_nm])
    path_cm = recording.distances_mm / 10 * recording.dpf
    hb_um = od_by_pair @ np.linalg.inv(extinction).T / path_cm[:, None] * 1e6

    np.testing.assert_allclose(hb_um[..., 0], recording.hbo_um, atol=1e-9)
    np.testing.assert_allclose(hb_um[..., 1], recording.hbr_um, atol=1e-9)


def test_as_recording_keeps_the_data_and_matches_the_distances() -> None:
    synthetic = helpers.synthetic_recording(n_pairs=3, distance_mm=27.5)

    recording = helpers.as_recording(synthetic, "run.nirs")

    assert recording.name == "run.nirs"
    np.testing.assert_array_equal(recording.intensities, synthetic.intensities)
    assert [channel.name for channel in recording.channels] == list(synthetic.channel_names)
    assert [trigger.value for trigger in recording.triggers] == synthetic.trigger_values.tolist()
    distances = recording.montage.distances_mm(synthetic.pair_names)
    np.testing.assert_allclose(distances, synthetic.distances_mm)


def test_synthetic_noise_needs_a_generator(rng: np.random.Generator) -> None:
    with pytest.raises(ValueError, match="rng"):
        helpers.synthetic_recording(noise=0.01)

    noisy = helpers.synthetic_recording(noise=0.01, rng=rng)
    clean = helpers.synthetic_recording()
    assert 0 < np.std(noisy.intensities / clean.intensities - 1) < 0.02


def test_pulse_recording_layout(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, False, True], rng=rng, seconds=30.0)

    assert recording.intensities.shape == (120, 6)
    assert [channel.name for channel in recording.channels][:4] == [
        "S1_D1 760",
        "S2_D2 760",
        "S3_D3 760",
        "S1_D1 850",
    ]
    assert recording.triggers == ()
    assert recording.montage is None


def test_pulse_recording_couples_only_the_coupled_pairs(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, False], rng=rng)
    values = recording.intensities

    coupled = np.corrcoef(values[:, 0], values[:, 2])[0, 1]
    uncoupled = np.corrcoef(values[:, 1], values[:, 3])[0, 1]

    assert coupled > 0.9
    assert abs(uncoupled) < 0.5


# ---------------------------------------------------------------------------
# scripted feeds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("sizes", [[480], [0, 100, 0, 380], [1] * 480, [470, 10]])
def test_recording_chunks_hold_every_sample_and_trigger_once_in_order(sizes: list[int]) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())

    chunks = helpers.recording_chunks(recording, sizes)

    assert [len(chunk.times) for chunk in chunks] == sizes
    np.testing.assert_array_equal(np.concatenate([c.times for c in chunks]), recording.times)
    np.testing.assert_array_equal(np.concatenate([c.values for c in chunks]), recording.intensities)
    marker_times = np.concatenate([c.marker_times for c in chunks])
    assert marker_times.tolist() == [trigger.time for trigger in recording.triggers]
    for chunk in chunks:
        if len(chunk.marker_times) and len(chunk.times):
            assert chunk.marker_times[0] <= chunk.times[-1]


def test_recording_chunks_put_a_trigger_after_the_last_sample_in_the_last_chunk() -> None:
    synthetic = helpers.synthetic_recording(blocks=((1, 20.0), (2, 10.0)))
    recording = helpers.as_recording(synthetic)
    late = Trigger(float(recording.times[-1]) + 5.0, 3)
    recording = dataclasses.replace(recording, triggers=(*recording.triggers, late))

    chunks = helpers.recording_chunks(recording, [60, 60])

    assert chunks[1].marker_times.tolist() == [20.0, late.time]


def test_scripted_feed_status() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    feed = helpers.recording_feed(recording, [100, 0, 380])

    assert feed.status() == FeedStatus(queue_length=3, newest_time=119.75)
    assert len(feed.drain()[0].times) == 100
    assert feed.status().queue_length == 2

    feed.error = "RuntimeError: device lost"
    feed.drain()
    feed.drain()

    assert feed.drain() == []
    assert feed.status() == FeedStatus(0, 119.75, "RuntimeError: device lost", exhausted=False)
    feed.error = None
    assert feed.status().exhausted
    assert feed.info.name == recording.name
    feed.close()
    assert feed.closed


# ---------------------------------------------------------------------------
# assert_chunk_invariant
# ---------------------------------------------------------------------------


def test_chunk_invariance_passes_for_a_causal_step(rng: np.random.Generator) -> None:
    times = np.arange(50) / 4.0
    values = rng.standard_normal((50, 3))

    whole = helpers.assert_chunk_invariant(lambda: RunningMax(3).process, times, values)

    np.testing.assert_array_equal(whole, np.maximum.accumulate(values, axis=0))


@pytest.mark.parametrize(
    "make", [lambda: chunk_mean_removed, lambda: doubled_in_place], ids=["non-causal", "mutating"]
)
def test_chunk_invariance_fails_for_a_bad_step(
    make: Callable[[], helpers.Step], rng: np.random.Generator
) -> None:
    times = np.arange(50) / 4.0
    values = rng.standard_normal((50, 3))

    with pytest.raises(AssertionError):
        helpers.assert_chunk_invariant(make, times, values)


def test_chunkings_cover_every_sample_once() -> None:
    for n in [0, 1, 5, 100]:
        for sizes in helpers.chunkings(n, seed=0).values():
            assert sum(sizes) == n
            assert min(sizes, default=0) >= 0


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.mark.data
def test_s01_nirs_gives_the_run_file(s01_nirs: Callable[[int], Path]) -> None:
    assert s01_nirs(1).name == "S01R1_TRIM.nirs"
    assert s01_nirs(2).is_file()


def test_a_pulse_gives_good_flags_and_an_uncoupled_pair_bad(rng: np.random.Generator) -> None:
    good = helpers.classify_recording(rng)
    one_bad = helpers.classify_recording(rng, uncoupled_pairs=(2,))

    flags = [baseline_flags(recording) for recording in (good, one_bad)]

    assert flags[0] == (Flag.GOOD,) * 4
    assert flags[1] == (Flag.GOOD, Flag.BAD, Flag.GOOD, Flag.GOOD)


def test_without_a_pulse_the_recording_is_unchanged(rng: np.random.Generator) -> None:
    plain = helpers.synthetic_recording()
    pulsed = helpers.synthetic_recording(pulse_amplitude=0.0, uncoupled_pairs=(), rng=rng)

    np.testing.assert_array_equal(pulsed.intensities, plain.intensities)


def test_the_synthetic_bundle_separates_rest_and_task(rng: np.random.Generator) -> None:
    recording = helpers.classify_recording(rng)

    bundle = helpers.synthetic_bundle(recording)

    assert bundle.info.classes.names == ("rest", "task")
    assert bundle.info.feature_input.names()[:2] == ("S1_D1 hbo mean", "S1_D1 hbo slope")
    assert bundle.info.training_metrics["windows"] == 90  # ends 30–119 s, all with a class


def baseline_flags(recording) -> tuple[Flag, ...]:
    tracker = QualityTracker(recording.channels, recording.sfreq, BaselineWindow(0.0, 20.0))
    tracker.push(recording.times, recording.intensities)
    return tracker.baseline.flags
