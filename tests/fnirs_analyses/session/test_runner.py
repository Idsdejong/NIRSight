"""Tests for session/runner.py: the thread matches direct stepping, commands, errors, stopping."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import SetMarkers
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import RunState
from fnirs_analyses.sources.base import Chunk
from fnirs_analyses.sources.file import MAX_SPEED, FileSource
from fnirs_analyses.sources.reader import SyncFeed
from tests.fnirs_analyses import helpers

SETTINGS = SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers())


class FailingFeed(helpers.ScriptedFeed):
    """A feed whose drain raises after its chunks."""

    def drain(self) -> list[Chunk]:
        chunks = super().drain()
        if not chunks:
            raise RuntimeError("device lost")
        return chunks


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


def max_speed_session(recording: Recording) -> Session:
    return Session(SyncFeed(FileSource(recording, speed=MAX_SPEED)), SETTINGS)


def finished(runner: SessionRunner) -> bool:
    latest = runner.latest
    return latest is not None and latest.stream.state is RunState.FINISHED


def test_the_runner_reaches_the_directly_stepped_result(recording: Recording) -> None:
    direct = max_speed_session(recording)
    direct.step()
    expected = direct.snapshot()

    with SessionRunner(max_speed_session(recording), step_interval_seconds=0.001) as runner:
        helpers.wait_for(lambda: finished(runner))
        found = runner.latest

    assert list(found.taps) == list(expected.taps)
    for tap, view in found.taps.items():
        np.testing.assert_array_equal(view.values, expected.taps[tap].values, err_msg=tap)
    assert found.markers == expected.markers
    assert found.quality.baseline.flags == expected.quality.baseline.flags


class BurstFeed(helpers.ScriptedFeed):
    """A feed whose first drain hands out every chunk, as a reader that caught up fast would."""

    def drain(self) -> list[Chunk]:
        chunks = []
        while found := super().drain():
            chunks.extend(found)
        return chunks


def test_the_runner_does_not_wait_while_the_session_is_behind(recording: Recording) -> None:
    feed = BurstFeed(FileSource(recording).info, helpers.recording_chunks(recording, [8] * 60))
    session = Session(feed, SETTINGS)

    # Four steps of 30 s each; with the 60 s interval between them this would take minutes.
    with SessionRunner(session, step_interval_seconds=60.0) as runner:
        helpers.wait_for(lambda: finished(runner))

        assert runner.sequence == 4


def test_submitted_commands_reach_the_session(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, [480]))

    with SessionRunner(session, step_interval_seconds=0.001) as runner:
        runner.submit(SetMarkers(helpers.SYNTHETIC_MARKERS))

        helpers.wait_for(
            lambda: (
                runner.latest is not None
                and runner.latest.settings.markers is helpers.SYNTHETIC_MARKERS
            )
        )


def test_the_sequence_counts_snapshots_and_steps_go_on_after_the_end(
    recording: Recording,
) -> None:
    with SessionRunner(max_speed_session(recording), step_interval_seconds=0.001) as runner:
        helpers.wait_for(lambda: finished(runner))
        sequence = runner.sequence

        helpers.wait_for(lambda: runner.sequence > sequence + 2)

        assert runner.running


def test_an_error_in_a_step_stops_the_thread_and_closes_the_session(recording: Recording) -> None:
    chunks = helpers.recording_chunks(recording, [480])
    feed = FailingFeed(FileSource(recording).info, chunks)
    runner = SessionRunner(Session(feed))

    runner.start()
    helpers.wait_for(lambda: not runner.running)

    assert feed.closed
    assert runner.error == "RuntimeError: device lost"
    assert runner.latest.stream.n_samples == 480
    runner.stop()


def test_stop_closes_the_session_and_can_be_repeated(recording: Recording) -> None:
    feed = helpers.recording_feed(recording, [480])
    runner = SessionRunner(Session(feed))
    runner.start()
    helpers.wait_for(lambda: runner.sequence > 0)

    runner.stop()
    runner.stop()

    assert not runner.running
    assert feed.closed


def test_stop_without_start_closes_the_session(recording: Recording) -> None:
    feed = helpers.recording_feed(recording, [480])

    SessionRunner(Session(feed)).stop()

    assert feed.closed
    assert feed.drain() != []


def test_the_context_manager_starts_and_stops(recording: Recording) -> None:
    feed = helpers.recording_feed(recording, [480])

    with SessionRunner(Session(feed)) as runner:
        assert runner.running

    assert not runner.running
    assert feed.closed
