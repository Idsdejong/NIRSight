"""A one-line summary of a snapshot, for headless runs.

``141.0 / 349.7 s · running · backlog 0.0 s · baseline 0.0–20.0 s · 47 good, 1 check, 0 bad ·
marker 3 · task at 140.0 s``, followed by the model's parts when a model is loaded:
``task P 1.00 since 134.0 s · bal. acc 0.75 (chance 0.50, 9 trials) · 8 of 9 blocks``. To show more,
add a part to ``status_line``.
"""

from __future__ import annotations

import math

from fnirs_analyses.session.snapshot import (
    ModelState,
    ModelStatus,
    RunState,
    Snapshot,
    objective_trials,
    selection_objective,
)

SEPARATOR = " · "


def status_line(snapshot: Snapshot) -> str:
    """Return a one-line summary of a snapshot for headless runs: time, state, backlog, baseline,
    quality flags, the latest marker and the model's parts, joined by " · "."""
    return SEPARATOR.join(
        [
            _time(snapshot),
            _state(snapshot),
            _backlog(snapshot),
            _baseline(snapshot),
            _quality(snapshot),
            _marker(snapshot),
            *([] if snapshot.model is None else _model(snapshot.model)),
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


def _marker(snapshot: Snapshot) -> str:
    if not snapshot.markers:
        return "no markers"
    marker = snapshot.markers[-1]
    return f"marker {snapshot.settings.markers.display(marker.value)} at {marker.time:.1f} s"


def _model(model: ModelStatus) -> list[str]:
    """Return the model's parts: why it can't run, its warm-up, or its prediction (the last one
    while it waits for the baseline or between trials) and scores."""
    if model.state is ModelState.BLOCKED:
        return [f"model blocked: {model.blocked_reason}"]
    if model.state is ModelState.WARMING_UP:
        if model.first_prediction_seconds is None:
            return ["warming up, waiting for the baseline"]
        return [f"warming up, first prediction at {model.first_prediction_seconds:.1f} s"]
    parts = ["stopped"] if model.state is ModelState.STOPPED else []
    names = model.info.classes.names
    if model.state in (ModelState.WAITING, ModelState.BETWEEN_TRIALS):
        now = model.now
        parts.append(
            "waiting for the baseline" if model.state is ModelState.WAITING else "between trials"
        )
        if now is not None:
            name = names[now.predicted]
            parts.append(f"last {name} P {now.probability:.2f} at {now.end_seconds:.1f} s")
    elif model.now is not None:
        now = model.now
        parts.append(
            f"{names[now.predicted]} P {now.probability:.2f} since {now.since_seconds:.1f} s"
        )
    if model.scores is not None:
        trials, blocks = model.scores.trials, model.scores.blocks
        accuracy = _number(selection_objective(trials))
        count = objective_trials(trials)
        parts.append(f"bal. acc {accuracy} (chance {trials.chance:.2f}, {count} trials)")
        parts.append(f"{blocks.n_right} of {len(blocks.completed)} blocks")
    elif model.behaviour is not None:
        behaviour = model.behaviour
        shares = (
            f"{name} {100 * share:.0f} %"
            for name, share in zip(names, behaviour.share, strict=True)
        )
        parts.append(", ".join(shares))
        parts.append(f"{_number(behaviour.switches_per_minute, '.1f')} switches/min")
    return parts


def _number(value: float, spec: str = ".2f") -> str:
    return "–" if math.isnan(value) else format(value, spec)
