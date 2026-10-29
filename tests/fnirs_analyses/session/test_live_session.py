"""Live session status, montage replacement and recording/replay equivalence."""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fnirs_analyses.classify.bundle import save_bundle
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.formats import read_recording
from fnirs_analyses.session.commands import (
    LoadBundle,
    SetMontage,
    SetProtocol,
    StartRecording,
    StopRecording,
)
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelState, RunState
from fnirs_analyses.sources.base import Chunk, FeedStatus
from fnirs_analyses.sources.file import MAX_SPEED, FileSource
from fnirs_analyses.sources.reader import SyncFeed
from tests.fnirs_analyses import helpers

SETTINGS = SessionSettings(helpers.SYNTHETIC_PROTOCOL, FirstSeconds(20.0))


def finish(session: Session) -> None:
    """Drain a bounded max-speed replay."""
    for _ in range(2000):
        session.step()
        if session.snapshot().stream.state is RunState.FINISHED:
            return
    raise AssertionError("replay did not finish")


def test_stalled_status_and_clock_offset() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    chunk = replace(
        helpers.recording_chunks(recording, [2, len(recording.times) - 2])[0], arrival_time=10.0
    )
    feed = helpers.ScriptedFeed(replace(FileSource(recording).info, kind="lsl"), [chunk])
    feed.status = lambda: FeedStatus(newest_time=float(chunk.times[-1]))
    clock = helpers.FakeClock(10.0)
    session = Session(
        feed, SETTINGS, link=SimpleNamespace(clock_offset_seconds=0.0004), clock=clock
    )
    assert session.snapshot().stream.state is RunState.WAITING
    assert session.snapshot().stream.idle_seconds is None
    session.step()
    assert session.snapshot().stream.state is RunState.RUNNING
    clock.advance(7.2)
    session.step()
    status = session.snapshot().stream
    assert status.state is RunState.STALLED
    assert status.idle_seconds == pytest.approx(7.2)
    assert status.clock_offset_seconds == 0.0004


def test_idle_is_unknown_before_the_first_sample_even_with_markers() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    marker = replace(
        Chunk.empty(len(recording.channels)),
        marker_times=np.array([10.0]),
        marker_values=np.array([3]),
        arrival_time=10.0,
    )
    session = Session(
        helpers.ScriptedFeed(FileSource(recording).info, [marker]), SETTINGS, clock=lambda: 12.0
    )
    session.step()
    assert session.snapshot().stream.idle_seconds is None
    session.close()


def test_montage_rebuilds_hb_keeps_quality_and_unblocks_model(tmp_path, rng) -> None:
    recording = helpers.classify_recording(rng)
    bundle_path = tmp_path / "bundle"
    save_bundle(helpers.synthetic_bundle(recording), bundle_path)
    stripped = replace(recording, montage=None)
    session = Session(SyncFeed(FileSource(stripped, speed=MAX_SPEED)), SETTINGS)
    session.step([LoadBundle(bundle_path)])
    finish(session)
    before = session.snapshot()
    assert "hb" not in before.taps
    assert before.model.state is ModelState.BLOCKED
    session.step([SetMontage(recording.montage)])
    after = session.snapshot()
    assert after.quality.baseline is before.quality.baseline
    assert after.model.state is ModelState.RUNNING
    expected = Session(SyncFeed(FileSource(recording, speed=MAX_SPEED)), SETTINGS)
    expected.step([LoadBundle(bundle_path)])
    finish(expected)
    np.testing.assert_array_equal(after.taps["hb"].values, expected.snapshot().taps["hb"].values)
    np.testing.assert_array_equal(
        after.model.predictions.probabilities, expected.snapshot().model.predictions.probabilities
    )
    assert any("4 of 4 pairs; recomputed" in m.text for m in after.messages)
    session.close()
    expected.close()


def test_a_source_with_positions_refuses_a_montage() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    session = Session(SyncFeed(FileSource(recording, speed=MAX_SPEED)), SETTINGS)
    session.step([SetMontage(None)])
    assert session.settings.montage is None
    assert any("has its own positions" in m.text for m in session.snapshot().messages)
    session.close()


def recorded_replay(recording, bundle_path, root):
    """Record a whole replay, then replay its SNIRF with exactly the same settings."""
    session = Session(SyncFeed(FileSource(recording, speed=MAX_SPEED)), SETTINGS)
    session.step([LoadBundle(bundle_path), StartRecording(root)])
    finish(session)
    original = session.snapshot()
    folder = Path(original.recording.folder)
    session.step([StopRecording()])
    session.close()
    replay = Session(
        SyncFeed(FileSource(read_recording(folder / "recording.snirf"), speed=MAX_SPEED)), SETTINGS
    )
    replay.step([LoadBundle(bundle_path)])
    finish(replay)
    found = replay.snapshot()
    replay.close()
    np.testing.assert_array_equal(found.taps["raw"].times, original.taps["raw"].times)
    np.testing.assert_array_equal(found.taps["raw"].values, original.taps["raw"].values)
    assert found.triggers == original.triggers
    np.testing.assert_array_equal(found.model.predictions.ends, original.model.predictions.ends)
    np.testing.assert_array_equal(
        found.model.predictions.probabilities, original.model.predictions.probabilities
    )
    with next(folder.glob("model_*/predictions.csv")).open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    names = original.model.bundle.classes.names
    np.testing.assert_array_equal(
        [[float(row[f"P({name})"]) for name in names] for row in rows],
        original.model.predictions.probabilities,
    )
    return found, original, folder


def test_recording_replay_predictions_are_exact(tmp_path, rng) -> None:
    recording = helpers.classify_recording(rng)
    bundle_path = tmp_path / "bundle"
    save_bundle(helpers.synthetic_bundle(recording), bundle_path)
    found, original, folder = recorded_replay(recording, bundle_path, tmp_path / "recordings")
    assert original.recording.samples == len(recording.times)
    assert original.recording.triggers == len(recording.triggers)
    assert found.model.state is ModelState.RUNNING
    metadata = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    assert metadata["format"] == "fnirs-analyses/recording" and metadata["version"] == 1
    assert metadata["first_sample_source_seconds"] == recording.times[0]


def test_mid_session_start_includes_history_and_late_duplicate_markers(tmp_path, rng) -> None:
    recording = helpers.classify_recording(rng)
    bundle_path = tmp_path / "bundle"
    save_bundle(helpers.synthetic_bundle(recording), bundle_path)
    chunks = helpers.recording_chunks(recording, [240, len(recording.times) - 240])
    late = Chunk(
        np.empty(0), np.empty((0, len(recording.channels))), np.array([1.0, 1.0]), np.array([9, 9])
    )
    feed = helpers.ScriptedFeed(FileSource(recording).info, [*chunks, late])
    session = Session(feed, SETTINGS)
    session.step([LoadBundle(bundle_path)])
    old_count = len(session.snapshot().model.predictions)
    assert old_count > 0
    session.step([StartRecording(tmp_path / "recordings")])
    finish(session)
    status = session.snapshot().recording
    session.close()
    found = read_recording(Path(status.folder) / "recording.snirf")
    assert len(found.times) == len(recording.times)
    assert found.triggers.count(helpers.Trigger(1.0, 9)) == 2
    with next(Path(status.folder).glob("model_*/predictions.csv")).open(
        newline="", encoding="utf-8"
    ) as file:
        rows = list(csv.DictReader(file))
    assert all(row["baseline_start_seconds"] == "" for row in rows[:old_count])
    assert all(row["baseline_start_seconds"] != "" for row in rows[old_count:])


def test_recording_warnings_errors_and_sidecar_changes(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    session = Session(SyncFeed(FileSource(recording, speed=MAX_SPEED)), SETTINGS)
    session.step([StopRecording(), StartRecording(tmp_path / "recordings")])
    folder = Path(session.snapshot().recording.folder)
    assert any("No recording to stop" in m.text for m in session.snapshot().messages)
    session.step([StartRecording(tmp_path / "other"), SetProtocol(None)])
    assert any("Already recording" in m.text for m in session.snapshot().messages)
    assert not (folder / "protocol.json").exists()
    assert "No protocol" in (folder / "messages.csv").read_text(encoding="utf-8")
    session.step([StopRecording()])
    assert session.snapshot().recording is None
    root = tmp_path / "file"
    root.write_text("not a folder")
    session.step([StartRecording(root)])
    assert session.snapshot().recording.error
    assert session.snapshot().stream.state is not RunState.FAILED
    session.close()


@pytest.mark.data
def test_reference_recorded_replay_is_exact_at_215_seconds(tmp_path) -> None:
    reference = helpers.reference_run(tmp_path / "reference_bundle")
    bundle_path = Path(reference.at_end.model.path)
    settings = reference.at_end.settings
    # The helper's fixed synthetic settings are replaced here with the reference settings.
    session = Session(SyncFeed(FileSource(reference.test_run, speed=MAX_SPEED)), settings)
    session.step([LoadBundle(bundle_path), StartRecording(tmp_path / "recordings")])
    finish(session)
    original = session.snapshot()
    session.close()
    recording = read_recording(Path(original.recording.folder) / "recording.snirf")
    split = helpers.session_until(
        recording, reference.at_split.stream.newest_time, settings, [LoadBundle(bundle_path)]
    )
    while split.behind:
        split.step()
    found = split.snapshot()
    np.testing.assert_array_equal(
        found.model.predictions.probabilities, reference.at_split.model.predictions.probabilities
    )
    assert found.model.scores.seconds.balanced_accuracy == pytest.approx(0.7839181286549708)
    finish(split)
    np.testing.assert_array_equal(
        split.snapshot().model.predictions.probabilities, original.model.predictions.probabilities
    )
    split.close()
