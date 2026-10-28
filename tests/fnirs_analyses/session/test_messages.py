"""Tests for session/messages.py: numbering, the newest MAX_MESSAGES, and logging."""

from __future__ import annotations

import logging

import pytest

from fnirs_analyses.session.messages import MAX_MESSAGES, MessageLog
from fnirs_analyses.session.snapshot import Level, Message


def test_messages_are_numbered_from_one() -> None:
    log = MessageLog()

    log.post(Level.INFO, "first", None)
    log.post(Level.WARNING, "second", 2.5)

    assert log.messages == (
        Message(1, Level.INFO, "first", None),
        Message(2, Level.WARNING, "second", 2.5),
    )


def test_only_the_newest_messages_are_kept() -> None:
    log = MessageLog()

    for index in range(MAX_MESSAGES + 50):
        log.post(Level.INFO, f"message {index}", float(index))

    numbers = [message.number for message in log.messages]
    assert numbers == list(range(51, MAX_MESSAGES + 51))
    assert log.messages[-1].text == f"message {MAX_MESSAGES + 49}"


@pytest.mark.parametrize(
    ("level", "log_level"),
    [(Level.INFO, logging.INFO), (Level.WARNING, logging.WARNING), (Level.ERROR, logging.ERROR)],
)
def test_each_message_is_logged_at_its_level(
    caplog: pytest.LogCaptureFixture, level: Level, log_level: int
) -> None:
    with caplog.at_level(logging.INFO):
        MessageLog().post(level, "Source stopped", 1.0)

    assert [(record.levelno, record.message) for record in caplog.records] == [
        (log_level, "Source stopped")
    ]
