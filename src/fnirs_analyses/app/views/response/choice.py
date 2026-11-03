"""GUI-only Response choices and the signal the event averages read."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from fnirs_analyses.app.views.response.statistics import Correction, Statistic
from fnirs_analyses.core.epochs import EpochWindow, Spread
from fnirs_analyses.session.snapshot import Snapshot, Tap

SPREADS = ((Spread.SD, "SD"), (Spread.SE, "SE"), (Spread.NONE, "None"))
MEASURES = (("hbo", "HbO"), ("hbr", "HbR"), ("hbt", "HbT"))
DEFAULT_THRESHOLDS = (
    (Statistic.BETA, 0.1, 1.0),
    (Statistic.T, 2.0, 8.0),
    (Statistic.CORRELATION, 0.3, 1.0),
    (Statistic.ANTI_CORRELATION, 0.3, 1.0),
)


@dataclass(frozen=True, slots=True)
class ResponseChoice:
    """What the Response tab shows; none of it reaches the session.

    - Event averages: the window, the band around the mean, earlier trials as faint lines,
      whether HbT is drawn, the task conditions hidden and the rest values shown.
    - Map: the statistic, the measure, a ``(statistic, min, max)`` threshold per statistic, t's
      correction with its α (FDR's q), the contrast page shown (0-based) and conjunction.
    """

    window: EpochWindow = field(default_factory=EpochWindow)
    spread: Spread = Spread.SD
    earlier_trials: bool = False
    show_hbt: bool = False
    hidden: frozenset[str] = frozenset()
    shown_rest: frozenset[str] = frozenset()
    statistic: Statistic = Statistic.T
    measure: str = "hbo"
    thresholds: tuple[tuple[Statistic, float, float], ...] = DEFAULT_THRESHOLDS
    correction: Correction = Correction.NONE
    alpha: float = 0.05
    page: int = 0
    conjunction: bool = False

    def threshold(self, statistic: Statistic | None = None) -> tuple[float, float]:
        """Return ``(min, max)`` of ``statistic`` (default: the one shown)."""
        wanted = self.statistic if statistic is None else statistic
        return next((low, high) for name, low, high in self.thresholds if name is wanted)

    def with_threshold(self, low: float, high: float) -> ResponseChoice:
        """Return the choice with the shown statistic's threshold set to ``(low, high)``."""
        thresholds = tuple(
            (name, low, high) if name is self.statistic else (name, a, b)
            for name, a, b in self.thresholds
        )
        return replace(self, thresholds=thresholds)


def response_tap(snapshot: Snapshot) -> Tap | None:
    """Return the tap the averages read: the view preset's filtered Hb, else Hb; None without
    Hb."""
    for tap in ("filtered", "hb"):
        if tap in snapshot.taps:
            return tap
    return None
