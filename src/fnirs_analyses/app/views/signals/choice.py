"""GUI-only signal and window choices, retaining a choice while its tap is unavailable."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.session.snapshot import TAPS, Snapshot, Tap


class SignalKind(StrEnum):
    """The three signal families offered by the sidebar."""

    RAW = "raw"
    OD = "od"
    HB = "hb"


KIND_LABELS = {
    SignalKind.RAW: "Raw intensity",
    SignalKind.OD: "Optical density",
    SignalKind.HB: "Hemoglobin (µM)",
}
WINDOWS = ((10.0, "10 s"), (30.0, "30 s"), (60.0, "60 s"), (120.0, "120 s"), (None, "Whole run"))


@dataclass(frozen=True, slots=True)
class SignalsChoice:
    """App state for signal family, filtering, hidden measures and the trailing window."""

    kind: SignalKind = SignalKind.HB
    filtered: bool = True
    hidden_measures: frozenset[str] = frozenset({"hbt"})
    window_seconds: float | None = 60.0


def chosen_tap(choice: SignalsChoice) -> Tap:
    """Return the requested pipeline tap."""
    if choice.kind == SignalKind.HB:
        return "filtered" if choice.filtered else "hb"
    return "raw" if choice.kind == SignalKind.RAW else "od"


def shown_tap(choice: SignalsChoice, snapshot: Snapshot) -> Tap:
    """Return the chosen tap or the latest available preceding tap."""
    index = TAPS.index(chosen_tap(choice))
    return next(tap for tap in reversed(TAPS[: index + 1]) if tap in snapshot.taps)
