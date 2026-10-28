"""The message bar: the session's newest message, with the recent ones for its tooltip."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.session.snapshot import Level, Message, Snapshot

HISTORY = 20  # messages in the tooltip

_STATUS = {Level.INFO: None, Level.WARNING: Status.WARNING, Level.ERROR: Status.BAD}


@dataclass(frozen=True, slots=True)
class MessageView:
    """The newest message.

    - ``number``: the message's number in the session (0 for one the app made).
    - ``time``: ``"at 12.0 s"``; ``""`` when posted before any sample.
    - ``history``: the newest ``HISTORY`` messages, newest first, as
      ``"#12 warning at 12.0 s: …"``.
    """

    number: int
    status: Status | None
    text: str
    time: str
    history: tuple[str, ...]


def message_view(snapshot: Snapshot) -> MessageView | None:
    """Return the snapshot's newest message; None before any."""
    if not snapshot.messages:
        return None
    newest = snapshot.messages[-1]
    history = tuple(_history_line(message) for message in reversed(snapshot.messages[-HISTORY:]))
    return MessageView(newest.number, _STATUS[newest.level], newest.text, _time(newest), history)


def _time(message: Message) -> str:
    return "" if message.time_seconds is None else f"at {seconds(message.time_seconds)}"


def _history_line(message: Message) -> str:
    time = _time(message)
    return f"#{message.number} {message.level}{' ' + time if time else ''}: {message.text}"
