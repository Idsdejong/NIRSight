"""The Now card: what the model says now, its warm-up, why it waits, or why it can't run.

With markers the model predicts only during trials; between them the card says so and shows the
last prediction.

Under the baseline-markers rule the baseline ends only at the next non-baseline marker, so until
then the warm-up can't say when the first prediction comes; it estimates it for first N s only.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.app.views.common import Definition, Status
from fnirs_analyses.app.views.formatting import marker_text, probability, seconds
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineWindow
from fnirs_analyses.core.events import Marker, Role
from fnirs_analyses.session.snapshot import NO_CLASS, ModelState, ModelStatus, Snapshot

BLOCKED_NOTE = "Load another model, or change the session to match."
WAITING_NOTE = (
    "The baseline window is unknown, so nothing is predicted; earlier predictions and scores stay."
)
BETWEEN_TRIALS_NOTE = "The model predicts only during trials, the windows it was trained on."


class NowKind(StrEnum):
    """Which layout the Now card shows."""

    NO_MODEL = "no model"
    BLOCKED = "blocked"
    STOPPED = "stopped"  # stopped before the first prediction
    WARMING_UP = "warming up"
    WAITING = "waiting"  # the baseline window became unknown after predictions began
    BETWEEN_TRIALS = "between trials"  # with markers, no trial in force now
    PREDICTING = "predicting"  # running or stopped, with a prediction


@dataclass(frozen=True, slots=True)
class ExpectedLine:
    """The expected class now: its name (``–`` when none), how it was found or why scoring is off,
    and whether the prediction matches it (``status`` None when not scored)."""

    class_name: str
    detail: str
    status: Status | None
    verdict: str


@dataclass(frozen=True, slots=True)
class NowView:
    """The Now card; fields a kind doesn't use stay empty.

    - ``time``: the newest sample, ``"215.0 s"``.
    - ``headline``: the predicted class, ``"Warming up"``, ``"Waiting for the baseline"``,
      ``"Between trials"``, ``"Blocked"`` or ``"No model"``.
    - ``color``, ``probability``, ``since``, ``expected``: with a prediction.
    - ``subline``: ``"first prediction at 30.0 s"``, the blocked reason, …
    - ``progress``: towards the first prediction, 0–1; None when unknown.
    """

    kind: NowKind
    time: str
    headline: str
    color: str = ""
    probability: str = ""
    since: str = ""
    subline: str = ""
    progress: float | None = None
    expected: ExpectedLine | None = None
    definitions: tuple[Definition, ...] = ()
    note: str = ""


def now_view(snapshot: Snapshot, colors: tuple[str, ...]) -> NowView:
    """Return the Now card for ``snapshot``; ``colors`` are the class colors."""
    time = seconds(snapshot.stream.newest_time)
    model = snapshot.model
    if model is None:
        return NowView(
            NowKind.NO_MODEL,
            time,
            "No model",
            subline="Load a model to classify",
            note="Models are fitted outside the program for now.",
        )
    if model.state is ModelState.BLOCKED:
        reason = model.blocked_reason or ""
        return NowView(NowKind.BLOCKED, time, "Blocked", subline=reason, note=BLOCKED_NOTE)
    if model.state is ModelState.WAITING:
        return _waiting(snapshot, model, time)
    if model.state is ModelState.BETWEEN_TRIALS:
        return _between_trials(snapshot, model, time)
    if model.now is None and model.state is ModelState.STOPPED:
        return NowView(NowKind.STOPPED, time, "Stopped", subline="Stopped before a prediction")
    if model.now is None:
        return _warm_up(snapshot, model, time)
    return _predicting(snapshot, model, colors, time)


# predicting


def _predicting(
    snapshot: Snapshot, model: ModelStatus, colors: tuple[str, ...], time: str
) -> NowView:
    now = model.now
    names = model.info.classes.names
    window = model.info.window
    ends = model.predictions.ends
    if model.state is ModelState.STOPPED:
        predicting = Definition(
            "Predicting", "stopped", f"· {len(ends)} predictions up to {seconds(float(ends[-1]))}"
        )
    else:
        baseline = snapshot.baseline.window
        if baseline is None:
            after = ""
        elif _held_out(model):
            after = f"· after the time trained on and a {window.window_seconds:g} s window"
        else:
            after = (
                f"· after the baseline ({baseline.describe()}) and the first "
                f"{window.window_seconds:g} s window"
            )
        during = " during trials" if model.gated else ""
        predicting = Definition(
            "Predicting",
            f"every {window.step_seconds:g} s{during} since {seconds(float(ends[0]))}",
            after,
        )
    return NowView(
        NowKind.PREDICTING,
        time,
        names[now.predicted],
        color=colors[now.predicted],
        probability=probability(now.probability),
        since=f"since {seconds(now.since_seconds)}",
        expected=_expected(snapshot, model),
        definitions=(predicting,),
    )


def _expected(snapshot: Snapshot, model: ModelStatus) -> ExpectedLine:
    if model.scoring_off is not None:
        return ExpectedLine("–", model.scoring_off, None, "")
    if model.expected is None:
        return ExpectedLine("–", "", None, "")
    expected = model.expected
    marker = expected.marker
    if marker is None:
        detail = "no marker yet"
    else:
        value = marker_text(marker.value, snapshot.settings.markers)
        detail = f"marker {value} at {seconds(marker.time)}"
    if expected.expected == NO_CLASS:
        return ExpectedLine("–", f"{detail} · not scored", None, "")
    name = model.info.classes.names[expected.expected]
    if expected.expected == model.now.predicted:
        return ExpectedLine(name, detail, Status.GOOD, "matches")
    return ExpectedLine(name, detail, Status.BAD, "differs")


# waiting


def _waiting(snapshot: Snapshot, model: ModelStatus, time: str) -> NowView:
    subline, _, definitions = _unresolved(snapshot)
    now = model.now
    name = model.info.classes.names[now.predicted]
    last = Definition(
        "Last prediction",
        f"{name} {probability(now.probability)} at {seconds(now.end_seconds)}",
        f"· {len(model.predictions)} predictions",
    )
    return NowView(
        NowKind.WAITING,
        time,
        "Waiting for the baseline",
        subline=subline,
        definitions=(*definitions[:1], last),
        note=WAITING_NOTE,
    )


# between trials


def _between_trials(snapshot: Snapshot, model: ModelStatus, time: str) -> NowView:
    newest = snapshot.stream.newest_time
    marker = None
    if newest is not None:
        marker = next((m for m in reversed(snapshot.markers) if m.time <= newest), None)
    if model.scoring_off is not None:
        subline = model.scoring_off
    elif marker is None:
        subline = "no marker yet; predicts from the first trial"
    else:
        value = marker_text(marker.value, snapshot.settings.markers)
        subline = (
            f"marker {value} at {seconds(marker.time)} is in no class; predicts again at the "
            "next trial"
        )
    definitions: tuple[Definition, ...] = ()
    now = model.now
    if now is not None:
        name = model.info.classes.names[now.predicted]
        definitions = (
            Definition(
                "Last prediction",
                f"{name} {probability(now.probability)} at {seconds(now.end_seconds)}",
                f"· {len(model.predictions)} predictions",
            ),
        )
    return NowView(
        NowKind.BETWEEN_TRIALS,
        time,
        "Between trials",
        subline=subline,
        definitions=definitions,
        note=BETWEEN_TRIALS_NOTE,
    )


# warm-up


def _warm_up(snapshot: Snapshot, model: ModelStatus, time: str) -> NowView:
    window = model.info.window
    note = (
        f"No prediction until the baseline and the first {window.window_seconds:g} s window "
        "are full."
    )
    if _held_out(model):
        note = (
            "The model was trained on this recording: no prediction until a "
            f"{window.window_seconds:g} s window after the time trained on is full."
        )
    baseline = snapshot.baseline.window
    first_end = model.first_prediction_seconds
    if baseline is None or first_end is None:
        subline, progress, definitions = _unresolved(snapshot)
        return NowView(
            NowKind.WARMING_UP,
            time,
            "Warming up",
            subline=subline,
            progress=progress,
            definitions=definitions,
            note=note,
        )
    start = first_end - window.window_seconds
    first_window = Definition("First window", f"fills from {start:.1f} to {first_end:.1f} s")
    return NowView(
        NowKind.WARMING_UP,
        time,
        "Warming up",
        subline=f"first prediction at {seconds(first_end)}",
        progress=_fraction(snapshot.stream.newest_time, first_end),
        definitions=(_baseline(snapshot, baseline), first_window),
        note=note,
    )


def _held_out(model: ModelStatus) -> bool:
    """Return whether the first prediction waits for the end of the time trained on."""
    first = model.first_prediction_seconds
    return first is not None and first != model.first_end_seconds


def _baseline(snapshot: Snapshot, window: BaselineWindow) -> Definition:
    rule = f"· {_rule_text(snapshot)}"
    if snapshot.baseline.complete:
        return Definition("Baseline", window.describe(), rule)
    length = window.end - window.start
    newest = snapshot.stream.newest_time
    done = 0.0 if newest is None else min(max(newest - window.start, 0.0), length)
    return Definition("Baseline", f"{done:.1f} of {length:.1f} s", rule)


def _rule_text(snapshot: Snapshot) -> str:
    rule = snapshot.settings.baseline_rule
    marker = _baseline_marker(snapshot)
    if isinstance(rule, BaselineMarkers) and marker is not None:
        return f"{rule.describe()}, {marker_text(marker.value, snapshot.settings.markers)}"
    return rule.describe()


def _baseline_marker(snapshot: Snapshot) -> Marker | None:
    values = set(snapshot.settings.markers.values_with_role(Role.BASELINE))
    return next((marker for marker in snapshot.markers if marker.value in values), None)


def _unresolved(snapshot: Snapshot) -> tuple[str, float | None, tuple[Definition, ...]]:
    """Return the subline, progress and definitions while the baseline window is unknown."""
    rule = snapshot.settings.baseline_rule
    marker_map = snapshot.settings.markers
    newest = snapshot.stream.newest_time
    if newest is None or not isinstance(rule, BaselineMarkers):
        return "waiting for data", None, (Definition("Baseline", "waiting for data"),)
    values = marker_map.values_with_role(Role.BASELINE)
    if not values:
        text = "no marker has the baseline role: map one in Session, or use first N s"
        return text, None, (Definition("Baseline", "unknown", "· baseline markers"),)
    marker = _baseline_marker(snapshot)
    if marker is None:
        text = f"waiting for marker {marker_text(values[0], marker_map)}"
        return text, None, (Definition("Baseline", text, "· baseline markers"),)
    elapsed = max(newest - marker.time, 0.0)
    value = marker_text(marker.value, marker_map)
    baseline = Definition(
        "Baseline", f"{elapsed:.1f} s since {value}", "· ends at the next other marker"
    )
    return "first prediction once the baseline ends at the next other marker", None, (baseline,)


def _fraction(newest: float | None, target: float) -> float:
    if newest is None or target <= 0:
        return 0.0
    return min(max(newest / target, 0.0), 1.0)
