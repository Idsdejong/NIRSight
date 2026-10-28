"""Tests for session/status_line.py: a finished synthetic run and each part's states."""

from __future__ import annotations

from dataclasses import replace

import pytest

from fnirs_analyses.core.baseline import BaselineWindow, ProtocolBaseline
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import BaselineStatus, RunState, Snapshot
from fnirs_analyses.session.status_line import status_line
from tests.fnirs_analyses import helpers


@pytest.fixture
def finished() -> Snapshot:
    recording = helpers.as_recording(helpers.synthetic_recording())
    settings = SessionSettings(helpers.SYNTHETIC_PROTOCOL, ProtocolBaseline())
    session = Session(helpers.recording_feed(recording, [480]), settings)
    session.step()
    return session.snapshot()


def parts(snapshot: Snapshot) -> list[str]:
    return status_line(snapshot).split(" · ")


def test_a_finished_run(finished: Snapshot) -> None:
    # The synthetic baseline is flat, so its SCI is NaN and every pair is flagged bad.
    assert status_line(finished) == (
        "119.8 / 119.8 s · finished · backlog 0.0 s · baseline 0.0–20.0 s · "
        "0 good, 0 check, 4 bad · trigger 2 · rest at 105.0 s"
    )


def test_before_any_sample(finished: Snapshot) -> None:
    stream = replace(
        finished.stream, state=RunState.WAITING, newest_time=None, backlog_seconds=None
    )
    snapshot = replace(
        finished,
        stream=stream,
        source=replace(finished.source, length_seconds=None),
        baseline=BaselineStatus(None, complete=False),
        quality=replace(finished.quality, baseline=None),
        triggers=(),
    )

    assert status_line(snapshot) == (
        "– s · waiting · backlog – · baseline pending · flags pending · no triggers"
    )


def test_an_incomplete_baseline_shows_how_far_it_is(finished: Snapshot) -> None:
    snapshot = replace(
        finished,
        stream=replace(finished.stream, newest_time=12.0),
        baseline=BaselineStatus(BaselineWindow(0.0, 20.0), complete=False),
    )

    assert parts(snapshot)[3] == "baseline 12.0 of 20.0 s"


def test_unavailable_quality(finished: Snapshot) -> None:
    quality = replace(finished.quality, baseline=None, unavailable="one wavelength")

    assert parts(replace(finished, quality=quality))[4] == "quality unavailable"


def test_a_failed_run_shows_its_error(finished: Snapshot) -> None:
    stream = replace(finished.stream, state=RunState.FAILED, error="RuntimeError: device lost")

    assert parts(replace(finished, stream=stream))[1] == "failed: RuntimeError: device lost"


def test_a_trigger_without_a_protocol_shows_its_value(finished: Snapshot) -> None:
    snapshot = replace(
        finished,
        settings=replace(finished.settings, protocol=None),
        triggers=finished.triggers[:2],
    )

    assert parts(snapshot)[-1] == "trigger 3 at 20.0 s"
