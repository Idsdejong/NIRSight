"""Tests for app/views/messages.py: the newest message, its status and time, and the history."""

from __future__ import annotations

import dataclasses

import pytest

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.messages import HISTORY, message_view
from fnirs_analyses.session.snapshot import Level, Message, Snapshot
from tests.fnirs_analyses import helpers


@pytest.fixture
def snapshot() -> Snapshot:
    return helpers.session_at(helpers.as_recording(helpers.synthetic_recording()), 10.0)


def with_messages(snapshot: Snapshot, *messages: Message) -> Snapshot:
    return dataclasses.replace(snapshot, messages=messages)


@pytest.mark.parametrize(
    ("level", "status"),
    [(Level.INFO, None), (Level.WARNING, Status.WARNING), (Level.ERROR, Status.BAD)],
)
def test_the_level_sets_the_status(snapshot: Snapshot, level: Level, status: Status | None) -> None:
    view = message_view(with_messages(snapshot, Message(3, level, "Something", 12.0)))

    assert view.status is status
    assert (view.number, view.text, view.time) == (3, "Something", "at 12.0 s")


def test_a_message_before_any_sample_has_no_time(snapshot: Snapshot) -> None:
    view = message_view(with_messages(snapshot, Message(1, Level.INFO, "Bundle loaded", None)))

    assert view.time == ""
    assert view.history == ("#1 info: Bundle loaded",)


def test_the_history_holds_the_newest_messages_newest_first(snapshot: Snapshot) -> None:
    messages = [Message(n, Level.WARNING, f"message {n}", float(n)) for n in range(1, 31)]

    view = message_view(with_messages(snapshot, *messages))

    assert len(view.history) == HISTORY
    assert view.history[0] == "#30 warning at 30.0 s: message 30"
    assert view.history[-1] == "#11 warning at 11.0 s: message 11"


def test_no_messages_give_no_view(snapshot: Snapshot) -> None:
    assert message_view(with_messages(snapshot)) is None


def test_a_session_posts_its_baseline(snapshot: Snapshot) -> None:
    assert message_view(snapshot).text.startswith("Baseline")
