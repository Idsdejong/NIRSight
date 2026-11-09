"""Tests for session/stream_status.py: the run state's order. The session tests cover the rest."""

from __future__ import annotations

from fnirs_analyses.session.snapshot import RunState
from fnirs_analyses.session.stream_status import run_state
from fnirs_analyses.sources.base import FeedStatus
from fnirs_analyses.sources.file import FileSource, Progress
from tests.fnirs_analyses import helpers


def paused() -> Progress:
    source = FileSource(helpers.as_recording(helpers.synthetic_recording()))
    source.pause()
    return source.progress


def test_an_error_comes_before_everything() -> None:
    status = FeedStatus(error="RuntimeError: device lost", exhausted=True)

    assert run_state(status, paused(), 0) is RunState.FAILED


def test_finished_comes_before_paused() -> None:
    assert run_state(FeedStatus(exhausted=True), paused(), 10) is RunState.FINISHED


def seeking(*, is_paused: bool) -> Progress:
    source = FileSource(helpers.as_recording(helpers.synthetic_recording()))
    if is_paused:
        source.pause()
    source.seek(30.0)
    return source.progress


def test_finished_comes_before_seeking() -> None:
    assert run_state(FeedStatus(exhausted=True), seeking(is_paused=False), 10) is RunState.FINISHED


def test_seeking_comes_before_paused_and_waiting() -> None:
    assert run_state(FeedStatus(), seeking(is_paused=True), 0) is RunState.SEEKING


def test_paused_comes_before_waiting() -> None:
    assert run_state(FeedStatus(), paused(), 0) is RunState.PAUSED


def test_waiting_until_the_first_sample_then_running() -> None:
    assert run_state(FeedStatus(), None, 0) is RunState.WAITING
    assert run_state(FeedStatus(), None, 1) is RunState.RUNNING
