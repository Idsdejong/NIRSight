"""GUI-only Response choices and the signal the event averages read."""

from __future__ import annotations

from dataclasses import dataclass, field

from fnirs_analyses.core.epochs import EpochWindow, Spread
from fnirs_analyses.session.snapshot import Snapshot, Tap

SPREADS = ((Spread.SD, "SD"), (Spread.SE, "SE"), (Spread.NONE, "None"))


@dataclass(frozen=True, slots=True)
class ResponseChoice:
    """The event-average window, the band around the mean, earlier trials as faint lines, and
    whether HbT is drawn."""

    window: EpochWindow = field(default_factory=EpochWindow)
    spread: Spread = Spread.SD
    earlier_trials: bool = False
    show_hbt: bool = False


def response_tap(snapshot: Snapshot) -> Tap | None:
    """Return the tap the averages read: the view preset's filtered Hb, else Hb; None without
    Hb."""
    for tap in ("filtered", "hb"):
        if tap in snapshot.taps:
            return tap
    return None
