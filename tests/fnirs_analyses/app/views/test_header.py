"""Tests for app/views/header.py: the chips, the view presets, the file transport and the state."""

from __future__ import annotations

import dataclasses

import pytest

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.header import BUILT_IN, IN_USE, header_view
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED
from fnirs_analyses.session.commands import MAX_SPEED
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Progress, RunState, Snapshot
from tests.fnirs_analyses import helpers

SETTINGS = SessionSettings(helpers.SYNTHETIC_PROTOCOL, FirstSeconds(20.0))


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


@pytest.fixture
def snapshot(recording: Recording) -> Snapshot:
    return helpers.session_at(recording, 50.0, SETTINGS)


def with_stream(snapshot: Snapshot, **changes: object) -> Snapshot:
    return dataclasses.replace(snapshot, stream=dataclasses.replace(snapshot.stream, **changes))


def replaying(
    snapshot: Snapshot, speed: float = 1.0, paused: bool = False, position: float = 50.0
) -> Snapshot:
    return with_stream(snapshot, progress=Progress(position, 120.0, speed, paused))


def test_the_chips_name_the_source_and_protocol(snapshot: Snapshot) -> None:
    view = header_view(snapshot, None)

    assert (view.source_kind, view.source_name) == ("File", "synthetic")
    assert view.source_details == "8 channels · 4.00 Hz · triggers from file"
    assert view.protocol == "synthetic"


def test_a_source_without_triggers_has_no_marker_stream(recording: Recording) -> None:
    silent = dataclasses.replace(recording, triggers=())

    view = header_view(helpers.session_at(silent, 50.0), None)

    assert view.source_details == "8 channels · 4.00 Hz · no marker stream"
    assert view.protocol == "none"


def test_a_marker_stream_is_named(snapshot: Snapshot) -> None:
    streamed = dataclasses.replace(
        snapshot, source=dataclasses.replace(snapshot.source, marker_source="Markers")
    )

    assert header_view(streamed, None).source_details.endswith(
        "triggers from marker stream Markers"
    )


def test_the_built_in_presets_are_offered_with_the_one_in_use_selected(
    snapshot: Snapshot,
) -> None:
    view = header_view(snapshot, None)

    assert [(choice.group, choice.name) for choice in view.presets] == [
        (BUILT_IN, REFERENCE.name),
        (BUILT_IN, TS_INSPIRED.name),
    ]
    assert view.presets[view.selected_preset].preset == REFERENCE


def test_a_preset_in_use_but_not_offered_is_added(snapshot: Snapshot) -> None:
    own = dataclasses.replace(REFERENCE, name="Mine")
    changed = dataclasses.replace(
        snapshot, settings=dataclasses.replace(snapshot.settings, view_preset=own)
    )

    view = header_view(changed, None)

    assert view.presets[-1].group == IN_USE
    assert view.presets[view.selected_preset].preset == own


def test_a_session_without_a_file_source_has_no_transport(snapshot: Snapshot) -> None:
    assert header_view(snapshot, None).transport is None


@pytest.mark.parametrize(
    ("speed", "index"), [(1.0, 0), (2.0, 1), (10.0, 2), (MAX_SPEED, 3), (5.0, None)]
)
def test_the_speed_selects_its_segment(snapshot: Snapshot, speed: float, index: int | None) -> None:
    transport = header_view(replaying(snapshot, speed), None).transport

    assert transport.speed_index == index


def test_the_transport_shows_the_position(snapshot: Snapshot) -> None:
    transport = header_view(replaying(snapshot, position=30.0), None).transport

    assert transport.fraction == pytest.approx(0.25)
    assert transport.position == "30.0 / 120.0 s"
    assert transport.can_pause
    assert not transport.paused


def test_a_playing_replay_shows_the_backlog(snapshot: Snapshot) -> None:
    view = header_view(replaying(with_stream(snapshot, backlog_seconds=0.25)), None)

    assert view.state == "Playing · backlog 0.2 s"
    assert view.state_status is None


def test_a_paused_replay_says_so(snapshot: Snapshot) -> None:
    paused = replaying(
        with_stream(snapshot, state=RunState.PAUSED, backlog_seconds=0.0), paused=True
    )

    view = header_view(paused, None)

    assert view.state == "Paused · backlog 0.0 s"
    assert view.transport.paused


def test_a_finished_replay_can_no_longer_pause(snapshot: Snapshot) -> None:
    view = header_view(replaying(with_stream(snapshot, state=RunState.FINISHED)), None)

    assert view.state == "Finished"
    assert not view.transport.can_pause


def test_a_stream_without_samples_is_waiting(snapshot: Snapshot) -> None:
    assert header_view(with_stream(snapshot, state=RunState.WAITING), None).state == (
        "Waiting for data"
    )


def test_a_running_session_without_a_replay_is_receiving(snapshot: Snapshot) -> None:
    receiving = with_stream(snapshot, backlog_seconds=1.5)

    assert header_view(receiving, None).state == "Receiving · backlog 1.5 s"


def test_a_failed_feed_is_shown_as_bad(snapshot: Snapshot) -> None:
    failed = with_stream(snapshot, state=RunState.FAILED, error="RuntimeError: device lost")

    view = header_view(failed, None)

    assert view.state == "Failed: RuntimeError: device lost"
    assert view.state_status is Status.BAD


def test_a_runner_error_wins(snapshot: Snapshot) -> None:
    view = header_view(replaying(snapshot), "ValueError: times don't increase")

    assert view.state == "Failed: ValueError: times don't increase"
    assert view.state_status is Status.BAD
