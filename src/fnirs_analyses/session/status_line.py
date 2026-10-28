"""A one-line summary of a snapshot, for headless runs.

``141.0 / 349.7 s · running · backlog 0.0 s · baseline 0.0–20.0 s · 47 good, 1 check, 0 bad ·
trigger 3 · task at 140.0 s``. To show more (a prediction, later), add a part to ``status_line``.
"""

from __future__ import annotations

from fnirs_analyses.session.snapshot import RunState, Snapshot

SEPARATOR = " · "


def status_line(snapshot: Snapshot) -> str:
    """Return a one-line summary of a snapshot for headless runs: time, state, backlog, baseline,
    quality flags and the latest trigger, joined by " · "."""
    return SEPARATOR.join(
        [
            _time(snapshot),
            _state(snapshot),
            _backlog(snapshot),
            _baseline(snapshot),
            _quality(snapshot),
            _trigger(snapshot),
        ]
    )


def _time(snapshot: Snapshot) -> str:
    newest = snapshot.stream.newest_time
    length = snapshot.source.length_seconds
    shown = "–" if newest is None else f"{newest:.1f}"
    return f"{shown} s" if length is None else f"{shown} / {length:.1f} s"


def _state(snapshot: Snapshot) -> str:
    stream = snapshot.stream
    if stream.state is RunState.FAILED:
        return f"{stream.state}: {stream.error}"
    return str(stream.state)


def _backlog(snapshot: Snapshot) -> str:
    backlog = snapshot.stream.backlog_seconds
    return "backlog –" if backlog is None else f"backlog {backlog:.1f} s"


def _baseline(snapshot: Snapshot) -> str:
    window = snapshot.baseline.window
    if window is None:
        return "baseline pending"
    if snapshot.baseline.complete:
        return f"baseline {window.start:.1f}–{window.end:.1f} s"
    length = window.end - window.start
    newest = snapshot.stream.newest_time
    done = 0.0 if newest is None else min(max(newest - window.start, 0.0), length)
    return f"baseline {done:.1f} of {length:.1f} s"


def _quality(snapshot: Snapshot) -> str:
    quality = snapshot.quality
    if quality.unavailable is not None:
        return "quality unavailable"
    if quality.baseline is None:
        return "flags pending"
    return ", ".join(f"{n} {flag}" for flag, n in quality.baseline.counts().items())


def _trigger(snapshot: Snapshot) -> str:
    if not snapshot.triggers:
        return "no triggers"
    trigger = snapshot.triggers[-1]
    protocol = snapshot.settings.protocol
    value = str(trigger.value) if protocol is None else protocol.display(trigger.value)
    return f"trigger {value} at {trigger.time:.1f} s"
