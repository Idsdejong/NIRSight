"""Tests for session/preparation.py: a prepared run equals a session given every sample."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.classify.model import RecordingRef
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineWindow, FirstSeconds
from fnirs_analyses.core.events import Marker, MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import TS_INSPIRED
from fnirs_analyses.session.preparation import prepare_run, process_run
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers

MARKER_RULE = SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers())
FIRST_20 = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))


def shifted(recording: Recording, seconds: float) -> Recording:
    """Return ``recording`` on a clock that starts at ``seconds``, as a device's clock may."""
    return replace(
        recording,
        times=recording.times + seconds,
        markers=tuple(Marker(marker.time + seconds, marker.value) for marker in recording.markers),
    )


@pytest.mark.parametrize("settings", [MARKER_RULE, FIRST_20], ids=["marker-rule", "first-20-s"])
def test_a_prepared_run_equals_a_session_that_received_every_sample(
    rng: np.random.Generator, settings: SessionSettings
) -> None:
    recording = shifted(helpers.classify_recording(rng, uncoupled_pairs=(2,)), 1000.0)
    n = len(recording.times)
    feed = helpers.recording_feed(recording, [n // 3, n - n // 3])
    session = Session(feed, settings, background_fits=False)
    session.step()
    session.step()
    snapshot = session.snapshot()

    prepared = prepare_run(recording, settings)

    raw = snapshot.taps["raw"]
    np.testing.assert_array_equal(prepared.raw.times, raw.times)
    np.testing.assert_array_equal(prepared.raw.values, raw.values)
    assert prepared.markers == snapshot.markers
    assert prepared.baseline == snapshot.baseline.window
    assert prepared.flags.flags == snapshot.quality.baseline.flags
    np.testing.assert_array_equal(prepared.flags.metrics.sci, snapshot.quality.baseline.metrics.sci)
    assert prepared.flags.pairs_with(Flag.BAD) == ("S2_D2",)
    view = process_run(prepared, settings.view_preset)
    for tap in ("od", "hb", "filtered"):
        np.testing.assert_array_equal(view.history(tap).times, snapshot.taps[tap].times)
        np.testing.assert_array_equal(view.history(tap).values, snapshot.taps[tap].values)


def test_the_session_axis_starts_at_the_first_sample(rng: np.random.Generator) -> None:
    recording = shifted(helpers.classify_recording(rng), 1000.0)

    prepared = prepare_run(recording, MARKER_RULE)

    assert prepared.raw.times[0] == 0.0
    assert prepared.markers[0] == Marker(0.0, "1")
    assert prepared.baseline == BaselineWindow(0.0, 20.0)


def test_the_markers_are_given_translated_too(rng: np.random.Generator) -> None:
    prepared = prepare_run(helpers.classify_recording(rng), MARKER_RULE)

    assert [marker.value for marker in prepared.translated_markers[:3]] == [
        "baseline",
        "task",
        "rest",
    ]
    assert [marker.time for marker in prepared.translated_markers] == [
        marker.time for marker in prepared.markers
    ]


def test_a_baseline_that_cant_be_resolved_is_refused(rng: np.random.Generator) -> None:
    no_baseline_role = SessionSettings(
        MarkerMap((MarkerEntry("2", "rest", Role.REST),)), BaselineMarkers()
    )

    with pytest.raises(ValueError, match=r"synthetic: the baseline \(baseline markers\) can't"):
        prepare_run(helpers.classify_recording(rng), no_baseline_role)


def test_a_refused_baseline_names_the_recording_in_its_dataset(rng: np.random.Generator) -> None:
    no_baseline_role = SessionSettings(MarkerMap(), BaselineMarkers())
    ref = RecordingRef("study", (("sub", "01"), ("run", "01")))

    with pytest.raises(ValueError, match="study sub-01 run-01: the baseline"):
        prepare_run(helpers.classify_recording(rng), no_baseline_role, ref)


def test_data_quality_cant_score_has_no_flags(rng: np.random.Generator) -> None:
    recording = helpers.classify_recording(rng)
    slow = replace(recording, sfreq=2.0)

    assert prepare_run(slow, FIRST_20).flags is None


def test_a_run_shorter_than_its_baseline_has_no_flags_yet(rng: np.random.Generator) -> None:
    settings = SessionSettings(MarkerMap(), FirstSeconds(10_000.0))

    assert prepare_run(helpers.classify_recording(rng), settings).flags is None


def test_processing_takes_the_preset_and_the_rate(rng: np.random.Generator) -> None:
    recording = replace(helpers.classify_recording(rng), participant_age_years=30)
    prepared = prepare_run(recording, FIRST_20)

    reference = process_run(prepared, FIRST_20.view_preset)
    ts_inspired = process_run(prepared, TS_INSPIRED, 8.0)

    assert ts_inspired.pipeline.preset is TS_INSPIRED
    assert ts_inspired.pipeline.context.processing_sample_rate_hz == 8.0
    assert ts_inspired.pipeline.context.baseline == prepared.baseline
    assert not np.array_equal(
        reference.history("filtered").values,
        ts_inspired.history("filtered").values,
        equal_nan=True,
    )
