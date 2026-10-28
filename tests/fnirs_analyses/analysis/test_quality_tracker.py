"""Tests for analysis/quality_tracker.py: freezing, "now", chunking, input checks and S01R1."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import (
    DEFAULT_THRESHOLDS,
    Flag,
    QualityMetrics,
    flag_pairs,
    measure_quality,
)
from fnirs_analyses.analysis.quality_tracker import BaselineQuality, QualityTracker
from fnirs_analyses.core.baseline import BaselineWindow, ProtocolBaseline, resolve
from fnirs_analyses.core.channels import describe_channels, wavelength_columns
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import StageUnavailable
from tests.fnirs_analyses import helpers

WINDOW = BaselineWindow(0.0, 30.0)
METRIC_NAMES = ("cv_percent", "sci", "cardiac_percent")


def tracker_for(
    recording: Recording, window: BaselineWindow | None = WINDOW, **kwargs: float
) -> QualityTracker:
    return QualityTracker(recording.channels, recording.sfreq, window, **kwargs)


def push_in(tracker: QualityTracker, recording: Recording, sizes: list[int]) -> QualityTracker:
    edges = np.cumsum([0, *sizes])
    for start, end in zip(edges[:-1], edges[1:], strict=True):
        tracker.push(recording.times[start:end], recording.intensities[start:end])
    return tracker


def assert_metrics_equal(found: QualityMetrics, expected: QualityMetrics) -> None:
    assert found.pairs == expected.pairs
    assert found.n_samples == expected.n_samples
    for name in METRIC_NAMES:
        np.testing.assert_array_equal(getattr(found, name), getattr(expected, name), err_msg=name)


def with_intensities(recording: Recording, intensities: np.ndarray) -> Recording:
    return Recording("pulse", recording.times, intensities, recording.channels, recording.sfreq)


# ---------------------------------------------------------------------------
# freezing
# ---------------------------------------------------------------------------


def test_flags_freeze_at_the_first_sample_at_the_baseline_end(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True, False, False], rng=rng)
    tracker = tracker_for(recording)
    end = int(np.searchsorted(recording.times, WINDOW.end))

    tracker.push(recording.times[:end], recording.intensities[:end])
    assert tracker.baseline is None
    assert tracker.last_time == 29.75
    tracker.push(recording.times[end : end + 1], recording.intensities[end : end + 1])
    baseline = tracker.baseline

    expected = measure_quality(
        recording.intensities[:end], wavelength_columns(recording.channels), recording.sfreq
    )
    assert baseline is not None
    assert_metrics_equal(baseline.metrics, expected)
    assert baseline.flags == flag_pairs(expected, DEFAULT_THRESHOLDS)
    assert baseline.window == WINDOW
    assert baseline.thresholds is tracker.thresholds


def test_flags_stay_frozen_when_the_signal_degrades(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True, True], rng=rng, seconds=120.0)
    intensities = recording.intensities.copy()
    after = recording.times >= WINDOW.end
    intensities[after] = 1 + 0.01 * rng.standard_normal((after.sum(), intensities.shape[1]))
    degraded = with_intensities(recording, intensities)
    tracker = tracker_for(degraded)

    tracker.push(degraded.times[: after.argmax() + 1], degraded.intensities[: after.argmax() + 1])
    frozen = tracker.baseline
    tracker.push(degraded.times[after.argmax() + 1 :], degraded.intensities[after.argmax() + 1 :])

    assert tracker.baseline is frozen
    assert frozen.counts() == {Flag.GOOD: 3, Flag.CHECK: 0, Flag.BAD: 0}
    assert np.all(tracker.now().sci < 0.5)


def test_without_a_window_flags_stay_pending(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, False], rng=rng)
    tracker = tracker_for(recording, None)

    tracker.push(recording.times, recording.intensities)

    assert tracker.baseline is None
    assert tracker.now().n_samples == 240


# ---------------------------------------------------------------------------
# now
# ---------------------------------------------------------------------------


def test_now_covers_the_last_seconds_and_is_cached(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, False], rng=rng)
    tracker = tracker_for(recording, now_seconds=10.0)
    assert tracker.now() is None

    tracker.push(recording.times[:200], recording.intensities[:200])
    now = tracker.now()

    newest = recording.times[199]
    keep = (recording.times > newest - 10.0) & (recording.times <= newest)
    expected = measure_quality(
        recording.intensities[keep], wavelength_columns(recording.channels), recording.sfreq
    )
    assert now.n_samples == 40
    assert_metrics_equal(now, expected)
    assert tracker.now() is now
    tracker.push(np.empty(0), np.empty((0, 4)))
    assert tracker.now() is now
    tracker.push(recording.times[200:201], recording.intensities[200:201])
    assert tracker.now() is not now


def test_now_seconds_must_be_positive(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True], rng=rng, seconds=5.0)

    with pytest.raises(ValueError, match="needs a length > 0 s"):
        tracker_for(recording, now_seconds=0.0)


# ---------------------------------------------------------------------------
# chunk invariance
# ---------------------------------------------------------------------------


def test_chunking_does_not_change_flags_or_metrics(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True, False, True], rng=rng, seconds=90.0)
    intensities = recording.intensities.copy()
    intensities[50, 3] = 0.0  # S4_D4 760 inside the baseline: a NaN path
    intensities[300, 1] = 0.0  # S2_D2 760 inside "now"
    recording = with_intensities(recording, intensities)
    whole = push_in(tracker_for(recording), recording, [len(recording.times)])
    assert Flag.BAD in whole.baseline.flags

    for name, sizes in helpers.chunkings(len(recording.times), seed=0).items():
        chunked = push_in(tracker_for(recording), recording, sizes)

        assert chunked.baseline.flags == whole.baseline.flags, name
        assert_metrics_equal(chunked.baseline.metrics, whole.baseline.metrics)
        assert_metrics_equal(chunked.now(), whole.now())


# ---------------------------------------------------------------------------
# input checks and unavailable quality
# ---------------------------------------------------------------------------


def test_times_must_keep_increasing(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True], rng=rng, seconds=5.0)
    tracker = tracker_for(recording)
    tracker.push(recording.times[:5], recording.intensities[:5])

    with pytest.raises(ValueError, match="build a new tracker$"):
        tracker.push(recording.times[:5], recording.intensities[:5])
    with pytest.raises(ValueError, match="build a new tracker$"):
        tracker.push(recording.times[[6, 6]], recording.intensities[[6, 6]])
    with pytest.raises(ValueError, match=r"QualityTracker.push: expected times \(k,\)"):
        tracker.push(recording.times[5:7], recording.intensities[5:7, :1])


@pytest.mark.parametrize(
    ("names", "sfreq", "message"),
    [
        (["aux 1"], 4.0, "No intensity channels: quality needs channels named like 'S1_D1 760'"),
        (
            ["S1_D1 760", "S2_D2 760"],
            4.0,
            "The scalp-coupling index needs two or more wavelengths per pair; this source has "
            "760 nm only",
        ),
        (["S1_D1 760", "S2_D2 760", "S1_D1 850"], 4.0, "Pair S2_D2 has no 850 nm channel"),
        (
            ["S1_D1 760", "S1_D1 850"],
            2.5,
            "Quality needs a sample rate above 3 Hz for the 0.5–1.5 Hz cardiac band; this source "
            "has 2.5 Hz",
        ),
    ],
    ids=["no wavelengths", "one wavelength", "missing wavelength", "slow rate"],
)
def test_unavailable_quality_says_why(names: list[str], sfreq: float, message: str) -> None:
    with pytest.raises(StageUnavailable) as raised:
        QualityTracker(describe_channels(names), sfreq, WINDOW)

    assert str(raised.value) == message


def test_an_aux_channel_is_ignored(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, False], rng=rng)
    aux = rng.standard_normal((len(recording.times), 1))
    names = ["aux 1", *(channel.name for channel in recording.channels)]
    with_aux = Recording(
        "pulse",
        recording.times,
        np.hstack([aux, recording.intensities]),
        describe_channels(names),
        recording.sfreq,
    )

    plain = push_in(tracker_for(recording), recording, [240])
    extended = push_in(tracker_for(with_aux), with_aux, [240])

    assert extended.baseline.flags == plain.baseline.flags
    assert_metrics_equal(extended.baseline.metrics, plain.baseline.metrics)
    assert_metrics_equal(extended.now(), plain.now())


@pytest.mark.parametrize(
    ("window", "n_samples"),
    [(BaselineWindow(0.0, 2.0), 8), (BaselineWindow(10.1, 10.2), 0)],
    ids=["short", "empty"],
)
def test_a_short_baseline_flags_every_pair_bad(
    window: BaselineWindow,
    n_samples: int,
    rng: np.random.Generator,
    caplog: pytest.LogCaptureFixture,
) -> None:
    recording = helpers.pulse_recording([True, True], rng=rng)
    tracker = tracker_for(recording, window)

    with caplog.at_level(logging.WARNING):
        tracker.push(recording.times, recording.intensities)

    assert tracker.baseline.metrics.n_samples == n_samples
    assert tracker.baseline.flags == (Flag.BAD, Flag.BAD)
    assert "every pair is flagged bad" in caplog.text


# ---------------------------------------------------------------------------
# BaselineQuality
# ---------------------------------------------------------------------------


def hand_built(flags: tuple[Flag, ...]) -> BaselineQuality:
    n = len(flags)
    metrics = QualityMetrics(
        pairs=("S1_D1", "S2_D2", "S3_D3")[:n],
        wavelengths_nm=(760.0, 850.0),
        n_samples=80,
        cv_percent=np.ones((n, 2)),
        sci=np.ones(n),
        cardiac_percent=np.ones((n, 2)),
    )
    return BaselineQuality(WINDOW, metrics, DEFAULT_THRESHOLDS, flags)


def test_baseline_quality_lists_and_counts_pairs() -> None:
    quality = hand_built((Flag.CHECK, Flag.GOOD, Flag.CHECK))

    assert quality.pairs_with(Flag.CHECK) == ("S1_D1", "S3_D3")
    assert quality.pairs_with(Flag.BAD) == ()
    assert list(quality.counts().items()) == [(Flag.GOOD, 1), (Flag.CHECK, 2), (Flag.BAD, 0)]


def test_baseline_quality_needs_one_flag_per_pair() -> None:
    quality = hand_built((Flag.GOOD, Flag.GOOD))

    with pytest.raises(ValueError, match="1 flags for 2 pairs"):
        BaselineQuality(WINDOW, quality.metrics, DEFAULT_THRESHOLDS, (Flag.GOOD,))


# ---------------------------------------------------------------------------
# S01R1
# ---------------------------------------------------------------------------


@pytest.mark.data
def test_s01r1_streamed_gives_the_pure_flags(s01_nirs: Callable[[int], Path]) -> None:
    recording = read_nirs(s01_nirs(1))
    protocol = load_protocol(helpers.REPO_ROOT / "protocols" / "finger_tapping_2025.json")
    window = resolve(ProtocolBaseline(), recording.times[0], recording.triggers, protocol)
    inside = (recording.times >= window.start) & (recording.times < window.end)
    layout = wavelength_columns(recording.channels)
    pure = measure_quality(recording.intensities[inside], layout, recording.sfreq)

    tracker = QualityTracker(recording.channels, recording.sfreq, window)
    tracker.push(recording.times, recording.intensities)

    baseline, now = tracker.baseline, tracker.now()
    assert baseline.counts() == {Flag.GOOD: 47, Flag.CHECK: 1, Flag.BAD: 0}
    assert baseline.pairs_with(Flag.CHECK) == ("S3_D3",)
    assert_metrics_equal(baseline.metrics, pure)
    assert now.n_samples == 235
    np.testing.assert_allclose(now.sci[now.pairs.index("S3_D3")], 0.8046923618675775, rtol=1e-9)

    single = push_in(
        QualityTracker(recording.channels, recording.sfreq, window),
        recording,
        [1] * len(recording.times),
    )
    assert single.baseline.flags == baseline.flags
    assert_metrics_equal(single.baseline.metrics, baseline.metrics)
    assert_metrics_equal(single.now(), now)
