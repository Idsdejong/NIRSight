"""Tests for session/stream_status.py: the run state's order. The session tests cover the rest."""

from __future__ import annotations

from fnirs_analyses.session.snapshot import RunState
from fnirs_analyses.session.stream_status import run_state
from fnirs_analyses.sources.base import FeedStatus
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers


def paused_source() -> FileSource:
    source = FileSource(helpers.as_recording(helpers.synthetic_recording()))
    source.pause()
    return source


def test_an_error_comes_before_everything() -> None:
    status = FeedStatus(error="RuntimeError: device lost", exhausted=True)

    assert run_state(status, paused_source(), 0) is RunState.FAILED


def test_finished_comes_before_paused() -> None:
    assert run_state(FeedStatus(exhausted=True), paused_source(), 10) is RunState.FINISHED


def seeking_source(paused: bool) -> FileSource:
    source = FileSource(helpers.as_recording(helpers.synthetic_recording()))
    if paused:
        source.pause()
    source.seek(30.0)
    return source


def test_finished_comes_before_seeking() -> None:
    assert run_state(FeedStatus(exhausted=True), seeking_source(False), 10) is RunState.FINISHED


def test_seeking_comes_before_paused_and_waiting() -> None:
    assert run_state(FeedStatus(), seeking_source(True), 0) is RunState.SEEKING


def test_paused_comes_before_waiting() -> None:
    assert run_state(FeedStatus(), paused_source(), 0) is RunState.PAUSED


def test_waiting_until_the_first_sample_then_running() -> None:
    assert run_state(FeedStatus(), None, 0) is RunState.WAITING
    assert run_state(FeedStatus(), None, 1) is RunState.RUNNING
