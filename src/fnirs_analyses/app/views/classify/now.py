"""The Now card: what the model says now, its warm-up, why it waits, or why it can't run.

Under the protocol rule the baseline ends only at the next trigger, so until then the warm-up gives
"about" times from the protocol's baseline duration, when it has one.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.app.views.common import Definition, Status
from fnirs_analyses.app.views.formatting import probability, seconds, trigger_text
from fnirs_analyses.core.baseline import BaselineWindow, ProtocolBaseline
from fnirs_analyses.core.protocol import Role
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.session.snapshot import NO_CLASS, ModelState, ModelStatus, Snapshot

BLOCKED_NOTE = "Load another bundle, or change the session to match."
WAITING_NOTE = (
    "The baseline window is unknown, so nothing is predicted; earlier predictions and scores stay."
)


class NowKind(StrEnum):
    """Which layout the Now card shows."""

    NO_MODEL = "no model"
    BLOCKED = "blocked"
    STOPPED = "stopped"  # stopped before the first prediction
    WARMING_UP = "warming up"
    WAITING = "waiting"  # the baseline window became unknown after predictions began
    PREDICTING = "predicting"  # running or stopped, with a prediction


@dataclass(frozen=True, slots=True)
class ExpectedLine:
    """The expected class now: its name (``–`` when none), how it was found, and whether the
    prediction matches it (``status`` None when not scored).

    While scoring is off, ``term`` is ``"Refers to"`` and ``class_name`` the moment the newest
    prediction describes, ``end − D``.
    """

    class_name: str
    detail: str
    status: Status | None
    verdict: str
    term: str = "Expected"


@dataclass(frozen=True, slots=True)
class NowView:
    """The Now card; fields a kind doesn't use stay empty.

    - ``time``: the newest sample, ``"215.0 s"``.
    - ``headline``: the predicted class, ``"Warming up"``, ``"Waiting for the baseline"``,
      ``"Blocked"`` or ``"No model"``.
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
            subline="Load a bundle to classify",
            note="Bundles are trained in Python with train_bundle.py.",
        )
    if model.state is ModelState.BLOCKED:
        reason = model.blocked_reason or ""
        return NowView(NowKind.BLOCKED, time, "Blocked", subline=reason, note=BLOCKED_NOTE)
    if model.state is ModelState.WAITING:
        return _waiting(snapshot, model, time)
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
    names = model.bundle.classes.names
    window = model.bundle.window
    ends = model.predictions.ends
    if model.state is ModelState.STOPPED:
        predicting = Definition(
            "Predicting", "stopped", f"· {len(ends)} predictions up to {seconds(float(ends[-1]))}"
        )
    else:
        baseline = snapshot.baseline.window
        after = (
            ""
            if baseline is None
            else f"· after the baseline ({baseline.describe()}) and the first "
            f"{window.window_seconds:g} s window"
        )
        predicting = Definition(
            "Predicting", f"every {window.step_seconds:g} s since {seconds(float(ends[0]))}", after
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
    delay = model.bundle.window.delay_seconds
    if model.scoring_off is not None:
        moment = seconds(model.now.end_seconds - delay)
        detail = f"{delay:g} s label delay · {model.scoring_off}"
        return ExpectedLine(moment, detail, None, "", term="Refers to")
    if model.expected is None:
        return ExpectedLine("–", "", None, "")
    expected = model.expected
    trigger = expected.trigger
    if trigger is None:
        detail = "no trigger yet"
    else:
        value = trigger_text(trigger.value, snapshot.settings.protocol)
        detail = f"trigger {value} at {seconds(trigger.time)} + {delay:g} s delay"
    if expected.expected == NO_CLASS:
        return ExpectedLine("–", f"{detail} · not scored", None, "")
    name = model.bundle.classes.names[expected.expected]
    if expected.expected == model.now.predicted:
        return ExpectedLine(name, detail, Status.GOOD, "matches")
    return ExpectedLine(name, detail, Status.BAD, "differs")


# waiting


def _waiting(snapshot: Snapshot, model: ModelStatus, time: str) -> NowView:
    subline, _, definitions = _unresolved(snapshot, model)
    now = model.now
    name = model.bundle.classes.names[now.predicted]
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


# warm-up


def _warm_up(snapshot: Snapshot, model: ModelStatus, time: str) -> NowView:
    window = model.bundle.window
    note = (
        f"No prediction until the baseline and the first {window.window_seconds:g} s window "
        "are full."
    )
    baseline = snapshot.baseline.window
    first_end = model.first_end_seconds
    if baseline is None or first_end is None:
        subline, progress, definitions = _unresolved(snapshot, model)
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
    protocol = snapshot.settings.protocol
    trigger = _baseline_trigger(snapshot)
    if isinstance(rule, ProtocolBaseline) and trigger is not None:
        return f"{rule.describe()}, {trigger_text(trigger.value, protocol)}"
    return rule.describe()


def _baseline_trigger(snapshot: Snapshot) -> Trigger | None:
    protocol = snapshot.settings.protocol
    if protocol is None:
        return None
    values = set(protocol.values_with_role(Role.BASELINE))
    return next((trigger for trigger in snapshot.triggers if trigger.value in values), None)


def _unresolved(
    snapshot: Snapshot, model: ModelStatus
) -> tuple[str, float | None, tuple[Definition, ...]]:
    """Return the subline, progress and definitions while the baseline window is unknown."""
    rule = snapshot.settings.baseline_rule
    protocol = snapshot.settings.protocol
    newest = snapshot.stream.newest_time
    if newest is None or not isinstance(rule, ProtocolBaseline):
        return "waiting for data", None, (Definition("Baseline", "waiting for data"),)
    if protocol is None:
        text = "needs a protocol: add one in Session, or use first N s"
        return text, None, (Definition("Baseline", "unknown", "· protocol baseline"),)
    values = protocol.values_with_role(Role.BASELINE)
    if not values:
        text = f"protocol {protocol.name} has no baseline trigger: use first N s in Session"
        return text, None, (Definition("Baseline", "unknown", "· protocol baseline"),)
    trigger = _baseline_trigger(snapshot)
    if trigger is None:
        text = f"waiting for trigger {trigger_text(values[0], protocol)}"
        return text, None, (Definition("Baseline", text, "· protocol baseline"),)
    elapsed = max(newest - trigger.time, 0.0)
    value = trigger_text(trigger.value, protocol)
    baseline = Definition(
        "Baseline", f"{elapsed:.1f} s since {value}", "· ends at the next trigger"
    )
    entry = protocol.entry(trigger.value)
    if entry is None or entry.duration_seconds is None:
        return "first prediction once the baseline ends at the next trigger", None, (baseline,)
    window = model.bundle.window
    first = window.first_end(trigger.time + entry.duration_seconds)
    start = first - window.window_seconds
    first_window = Definition("First window", f"fills from about {start:.1f} to {first:.1f} s")
    return (
        f"first prediction at about {first:.1f} s",
        _fraction(newest, first),
        (baseline, first_window),
    )


def _fraction(newest: float | None, target: float) -> float:
    if newest is None or target <= 0:
        return 0.0
    return min(max(newest / target, 0.0), 1.0)
