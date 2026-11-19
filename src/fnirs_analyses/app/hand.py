"""The robotic hand follows the model's newest prediction while Classify predicts always.

On each new snapshot the main window passes it to ``Hand.follow``. While a model runs with
"Predict: Always", every new prediction orders the hand to show its class for ``hold_seconds``
(``HOLD_STEPS`` model steps, at least ``MIN_HOLD_SECONDS``); ``fnirs_bci`` decides what a class
moves from its name and labels, and a class that names nothing it knows opens the hand. When the
predictions stop (a paused replay, a stopped model) the hold runs out and the hand opens; with
"During trials", no model or no session it is released. The follower starts on the first order and
connects by itself; with no hand connected nothing happens. The app holds one ``Hand`` and closes
it when it quits.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fnirs_analyses.session.snapshot import ModelState, Snapshot
from fnirs_bci import HandFollower, HandStatus

HOLD_STEPS = 3  # a prediction holds the hand this many model steps, so one late step is no gap
MIN_HOLD_SECONDS = 3.0


@dataclass(frozen=True, slots=True)
class HandOrder:
    """What the hand shows: the predicted class's ``name`` and ``labels``, from the prediction
    whose window ends at ``end_seconds``, for ``hold_seconds`` unless a newer one comes."""

    name: str
    labels: tuple[str, ...]
    end_seconds: float
    hold_seconds: float


def hand_order(snapshot: Snapshot | None) -> HandOrder | None:
    """Return the newest prediction's order while the model runs and predicts always; None
    otherwise."""
    model = None if snapshot is None else snapshot.model
    if (
        model is None
        or not model.predict_always
        or model.state is not ModelState.RUNNING
        or model.now is None
    ):
        return None
    name, labels = model.info.classes.classes[model.now.predicted]
    hold = max(MIN_HOLD_SECONDS, HOLD_STEPS * model.info.window.step_seconds)
    return HandOrder(name, labels, model.now.end_seconds, hold)


class Hand:
    """Holds the hand follower, started on the first order; ``start_follower`` makes it (tests
    pass a fake)."""

    def __init__(self, start_follower: Callable[[], HandFollower] = HandFollower) -> None:
        self._start_follower = start_follower
        self._follower: HandFollower | None = None
        self._last_end: float | None = None
        self._status = HandStatus()

    def follow(self, snapshot: Snapshot | None) -> None:
        """Order the hand from ``snapshot``'s newest prediction, once per prediction; release it
        when there is no order."""
        order = hand_order(snapshot)
        if order is None:
            self._last_end = None
            if self._follower is not None:
                self._follower.release()
            return
        if order.end_seconds == self._last_end:
            return  # no new prediction: the hold runs out unless one comes
        self._last_end = order.end_seconds
        if self._follower is None:
            self._follower = self._start_follower()
        self._follower.follow_class(order.name, order.labels, order.hold_seconds)

    def news(self) -> tuple[str, bool] | None:
        """Return a message when the hand connected or was lost since the last call, and whether
        it is good news; None otherwise. A hand that was never found makes no news."""
        if self._follower is None:
            return None
        status = self._follower.status
        previous, self._status = self._status, status
        if status.port is not None and status.port != previous.port:
            return f"Robotic hand connected on {status.port}", True
        if previous.port is not None and status.port is None:
            return f"Robotic hand on {previous.port} lost: {status.error}; reconnecting", False
        return None

    def close(self) -> None:
        """Open the hand and release it; safe to call again."""
        follower, self._follower = self._follower, None
        if follower is not None:
            follower.close()
