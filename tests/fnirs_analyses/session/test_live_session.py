"""Live session status, and the capture: LSL → BIDS → replay gives the live result, Discard keeps
the run free, an existing target is refused and a failing capture stops the run."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import capture_path, next_run, recording_path
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.formats.snirf import read_snirf
from fnirs_analyses.session.capture import Capture
from fnirs_analyses.session.commands import LoadModel, SetPositions
from fnirs_analyses.session.dataset import (
    discard_capture,
    finish_capture,
    new_dataset,
    save_positions,
)
from fnirs_analyses.session.factory import LslSpec, LslStream, open_session
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelState, RunState, Snapshot
from fnirs_analyses.sources.base import Chunk, FeedStatus
from fnirs_analyses.sources.file import MAX_SPEED, FileSource
from fnirs_analyses.sources.reader import SyncFeed
from tests.fnirs_analyses import helpers

SETTINGS = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))
STREAM = LslStream("data", "NIRS", "data-id", "host", 8, 4.0)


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
        marker_values=np.array(["3"]),
        arrival_time=10.0,
    )
    session = Session(
        helpers.ScriptedFeed(FileSource(recording).info, [marker]), SETTINGS, clock=lambda: 12.0
    )
    session.step()
    assert session.snapshot().stream.idle_seconds is None
    session.close()


def live_feed(recording: Recording) -> helpers.ScriptedFeed:
    """The recording as a stream would send it: on a clock that starts at 100 s, in uneven
    packets, with a marker before the first sample and one that comes after every sample."""
    shifted = replace(
        recording,
        times=recording.times + 100.0,
        markers=tuple(Marker(m.time + 100.0, m.value) for m in recording.markers),
    )
    n = len(shifted.times)
    chunks = helpers.recording_chunks(shifted, [1, 7, 40, n - 48])
    early, late = (
        replace(
            Chunk.empty(len(recording.channels)),
            marker_times=np.array([time]),
            marker_values=np.array([value]),
        )
        for time, value in ((99.5, "2"), (120.0, "x"))
    )
    info = replace(FileSource(shifted).info, kind="lsl", length_seconds=None, marker_source="m")
    return helpers.ScriptedFeed(info, [early, *chunks, late])


def capture_live(feed: helpers.ScriptedFeed, target: Path, model: Path) -> Snapshot:
    """Run a live session over ``feed``, captured for ``target`` with ``model``, and close it."""
    session = Session(feed, SETTINGS, capture=Capture(capture_path(target), feed.info, "01"))
    session.step([LoadModel(model)])
    for _ in range(len(feed._chunks) + 1):
        session.step()
    live = session.snapshot()
    session.close()
    return live


def replay(target: Path, model: Path) -> Snapshot:
    """Replay the BIDS recording ``target`` at max speed with ``model``."""
    session = Session(SyncFeed(FileSource(read_bids_recording(target), speed=MAX_SPEED)), SETTINGS)
    session.step([LoadModel(model)])
    finish(session)
    found = session.snapshot()
    session.close()
    return found


def test_lsl_to_bids_to_replay_gives_the_live_result(tmp_path, rng) -> None:
    recording = helpers.classify_recording(rng)
    model = helpers.fixture_model(tmp_path / "model.json", recording)
    dataset = new_dataset(tmp_path / "bids", "study", "motor")
    target = recording_path(dataset, "01", "motor", 1)
    feed = live_feed(recording)

    live = capture_live(feed, target, model)
    assert live.capture.samples == len(recording.times)
    assert live.capture.markers == len(recording.markers) + 2
    assert next_run(dataset, "01", "motor") == 2  # the capture takes its run
    assert finish_capture(target, markers=SETTINGS.markers) == target
    found = replay(target, model)

    assert not capture_path(target).exists()
    assert found.markers == live.markers
    assert found.markers[0] == Marker(-0.5, "2")
    assert found.source.montage == live.source.montage  # positions from optodes.tsv: Hb too
    assert set(found.taps) == set(live.taps) == {"raw", "od", "hb", "filtered"}
    assert len(live.model.predictions.ends) > 0
    for tap, view in live.taps.items():
        np.testing.assert_array_equal(found.taps[tap].times, view.times)
        np.testing.assert_array_equal(found.taps[tap].values, view.values)
    assert found.model.state is ModelState.RUNNING
    np.testing.assert_array_equal(found.model.predictions.ends, live.model.predictions.ends)
    np.testing.assert_array_equal(
        found.model.predictions.probabilities, live.model.predictions.probabilities
    )
    events = target.with_name("sub-01_task-motor_run-01_events.tsv").read_text(encoding="utf-8")
    assert "\tbaseline\t1\n" in events


def test_a_discarded_capture_leaves_no_file_and_keeps_the_run_free(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    dataset = new_dataset(tmp_path / "bids", "study", "motor")
    target = recording_path(dataset, "01", "motor", 1)
    feed = helpers.recording_feed(recording, [len(recording.times)])
    session = Session(feed, SETTINGS, capture=Capture(capture_path(target), feed.info, "01"))
    session.step()
    session.close()
    assert next_run(dataset, "01", "motor") == 2

    discard_capture(target)

    assert not capture_path(target).exists() and not target.exists()
    assert next_run(dataset, "01", "motor") == 1


def test_an_existing_recording_or_capture_is_refused_before_connecting(tmp_path) -> None:
    dataset = new_dataset(tmp_path / "bids", "study", "motor")
    target = recording_path(dataset, "01", "motor", 1)
    capture_path(target).parent.mkdir(parents=True)
    capture_path(target).write_bytes(b"")

    with pytest.raises(FileExistsError, match="choose another run"):
        open_session(LslSpec(STREAM, None, str(target)), SETTINGS)


class FailingCapture(Capture):
    """A capture whose writes fail after the first, as on a full disk."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.writes = 0
        self.closed = False

    def write(self, *args: np.ndarray) -> None:
        self.writes += 1
        if self.writes > 1:
            raise OSError("disk full")
        super().write(*args)

    def close(self) -> None:
        self.closed = True
        super().close()


def test_a_failing_capture_stops_the_run_and_keeps_its_file(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    dataset = new_dataset(tmp_path / "bids", "study", "motor")
    target = recording_path(dataset, "01", "motor", 1)
    feed = helpers.recording_feed(recording, [100, 100, len(recording.times) - 200])
    capture = FailingCapture(capture_path(target), feed.info, "01")
    runner = SessionRunner(Session(feed, SETTINGS, capture=capture))

    runner.start()
    helpers.wait_for(lambda: not runner.running)

    assert runner.error == "OSError: disk full"
    assert feed.closed and capture.closed
    partial = read_snirf(capture_path(target))
    assert len(partial.times) == 100
    runner.stop()
    discard_capture(target)
    assert not capture_path(target).exists()


def test_positions_set_during_a_capture_give_hb_and_reach_the_capture(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    dataset = new_dataset(tmp_path / "bids", "study", "motor")
    target = recording_path(dataset, "01", "motor", 1)
    feed = helpers.recording_feed(
        replace(recording, montage=None), [240, len(recording.times) - 240]
    )
    capture = Capture(capture_path(target), feed.info, "01")
    session = Session(feed, SETTINGS, capture=capture, background_fits=False)
    session.step()
    assert "hb" not in session.snapshot().taps

    montage = save_positions(target, recording.channels, montage=recording.montage)
    session.step([SetPositions(montage)])

    assert "hb" in session.snapshot().taps
    session.close()
    captured = read_snirf(capture_path(target)).montage
    assert (captured.sources, captured.detectors) == (montage.sources, montage.detectors)
    finish_capture(target)
    assert read_bids_recording(target).montage == montage
