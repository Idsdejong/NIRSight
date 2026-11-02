"""The Session baseline rule and the baseline-markers option's window or why it cannot be used."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds, resolve
from fnirs_analyses.core.events import Role
from fnirs_analyses.session.snapshot import Snapshot

DEFAULT_FIRST_SECONDS = 20.0
BASELINE_NOTE = (
    "Sets the optical-density reference and the quality flags. A change recomputes the history "
    "now; a model trained with another rule is blocked."
)


class BaselineChoice(StrEnum):
    """Which baseline rule is in use."""

    MARKERS = "markers"
    FIRST = "first"


@dataclass(frozen=True, slots=True)
class BaselineView:
    """The baseline card.

    - ``markers_option``: ``"Baseline markers (1 · name): 0.0–20.0 s"``, or why it can't be used
      (then ``markers_enabled`` is False).
    - ``first_seconds``: N of the first-N-s rule: the current one, or the default.
    """

    markers_option: str
    markers_enabled: bool
    first_seconds: float
    selected: BaselineChoice
    note: str


def baseline_view(snapshot: Snapshot) -> BaselineView:
    """Return the baseline card for ``snapshot``."""
    rule = snapshot.settings.baseline_rule
    option, enabled = _markers_option(snapshot)
    first = rule.seconds if isinstance(rule, FirstSeconds) else DEFAULT_FIRST_SECONDS
    selected = BaselineChoice.FIRST if isinstance(rule, FirstSeconds) else BaselineChoice.MARKERS
    return BaselineView(option, enabled, first, selected, BASELINE_NOTE)


def _markers_option(snapshot: Snapshot) -> tuple[str, bool]:
    """Return the baseline-markers rule's option text and whether it can be chosen."""
    option = "Baseline markers"
    marker_map = snapshot.settings.markers
    values = marker_map.values_with_role(Role.BASELINE)
    if not values:
        return f"{option}: no marker has the baseline role", False
    if snapshot.source.marker_source is None:
        return f"{option}: needs markers, and this source has no marker stream", False
    start = next((marker for marker in snapshot.markers if marker.value in values), None)
    option += f" ({marker_map.display(values[0] if start is None else start.value)})"
    window = resolve(BaselineMarkers(), None, snapshot.markers, marker_map)
    if window is not None:
        return f"{option}: {window.describe()}", True
    if start is not None:
        return f"{option}: from {start.time:.1f} s to the next other marker", True
    return f"{option}: not found yet", True
