"""How the input is doing: the run state and the stream status of a session, from its intake and
its feed. Pure functions; the session calls them for each snapshot."""

from __future__ import annotations

from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.snapshot import RunState, StreamStatus
from fnirs_analyses.sources.base import FeedStatus
from fnirs_analyses.sources.file import FileSource

STALLED_SECONDS = 5.0


def run_state(
    feed_status: FeedStatus,
    transport: FileSource | None,
    n_samples: int,
    idle_seconds: float | None = None,
) -> RunState:
    """Return the run state: failed, then finished, seeking, paused, waiting for a sample, or
    running."""
    if feed_status.error is not None:
        return RunState.FAILED
    if feed_status.exhausted:
        return RunState.FINISHED
    progress = None if transport is None else transport.progress
    if progress is not None and progress.seek_to_seconds is not None:
        return RunState.SEEKING
    if progress is not None and progress.paused:
        return RunState.PAUSED
    if n_samples == 0:
        return RunState.WAITING
    if transport is None and idle_seconds is not None and idle_seconds >= STALLED_SECONDS:
        return RunState.STALLED
    return RunState.RUNNING


def stream_status(
    intake: Intake,
    feed_status: FeedStatus,
    transport: FileSource | None,
    *,
    now: float | None = None,
    clock_offset_seconds: float | None = None,
) -> StreamStatus:
    """Return the stream status; the backlog is the newest received sample minus the newest
    processed one, ≥ 0."""
    last_time = intake.raw.last_time
    newest_received = None
    if feed_status.newest_time is not None:
        newest_received = intake.session_time(feed_status.newest_time)
    backlog = None
    if last_time is not None and newest_received is not None:
        backlog = max(0.0, newest_received - last_time)
    idle = (
        None
        if now is None or intake.last_arrival is None or last_time is None
        else max(0.0, now - intake.last_arrival)
    )
    return StreamStatus(
        state=run_state(feed_status, transport, len(intake.raw), idle),
        n_samples=len(intake.raw),
        newest_time=last_time,
        received_rate_hz=intake.received_rate_hz(),
        gaps=intake.gaps,
        backlog_seconds=backlog,
        queue_length=feed_status.queue_length,
        error=feed_status.error,
        progress=None if transport is None else transport.progress,
        idle_seconds=idle,
        clock_offset_seconds=clock_offset_seconds,
    )
