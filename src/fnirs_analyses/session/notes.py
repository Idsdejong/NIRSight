"""Session event notes, keeping reported state outside the engine's processing path."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.processing.pipeline import Tap
from fnirs_analyses.session.snapshot import Level
from fnirs_analyses.sources.base import FeedStatus


class EventNotes:
    """Post changes once: unavailable taps, frozen flags, source failure and completion."""

    def __init__(self, post: Callable[[Level, str], None]) -> None:
        self._post = post
        self._unavailable: dict[Tap, str] = {}
        self._flags: BaselineQuality | None = None
        self._error: str | None = None
        self._finished = False

    def unavailable(self, taps: Mapping[Tap, str]) -> None:
        """Post a changed unavailable-tap reason."""
        if taps and taps != self._unavailable:
            self._post(
                Level.WARNING, f"Unavailable taps {', '.join(taps)}: {next(iter(taps.values()))}"
            )
        self._unavailable = dict(taps)

    def changes(self, flags: BaselineQuality | None, feed: FeedStatus, samples: int) -> None:
        """Post newly frozen flags, a new feed error and the end of a file."""
        if flags is not None and flags is not self._flags:
            self._flags = flags
            counts = ", ".join(f"{n} {flag}" for flag, n in flags.counts().items())
            self._post(Level.INFO, f"Quality flags from the baseline: {counts}")
        if feed.error is not None and feed.error != self._error:
            self._error = feed.error
            self._post(Level.ERROR, f"Source stopped: {feed.error}")
        if feed.exhausted and not self._finished:
            self._finished = True
            self._post(Level.INFO, f"Source finished after {samples} samples")
