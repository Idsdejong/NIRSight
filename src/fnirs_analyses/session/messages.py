"""The session's message log: numbered events for the snapshot, also sent to ``logging``."""

from __future__ import annotations

import logging

from fnirs_analyses.session.snapshot import Level, Message

logger = logging.getLogger(__name__)

MAX_MESSAGES = 100

_LOG_LEVELS = {Level.INFO: logging.INFO, Level.WARNING: logging.WARNING, Level.ERROR: logging.ERROR}


class MessageLog:
    """The newest ``MAX_MESSAGES`` messages, numbered from 1 over the session."""

    def __init__(self) -> None:
        self._messages: list[Message] = []
        self._count = 0

    @property
    def messages(self) -> tuple[Message, ...]:
        """Return the kept messages, oldest first."""
        return tuple(self._messages[-MAX_MESSAGES:])

    @property
    def history(self) -> tuple[Message, ...]:
        """Return the entire event history for a recording started mid-session."""
        return tuple(self._messages)

    def post(self, level: Level, text: str, time_seconds: float | None) -> None:
        """Add a message at the newest sample's session time, and log it at its level."""
        self._count += 1
        self._messages.append(Message(self._count, level, text, time_seconds))
        logger.log(_LOG_LEVELS[level], "%s", text)
