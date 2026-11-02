"""Numbers, times and marker values as docs/program/ui.md writes them.

An unknown value is always ``–``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.session.snapshot import Snapshot

UNKNOWN = "–"


def _known(value: float | None) -> bool:
    return value is not None and not math.isnan(value)


def number(value: float | None, spec: str = ".2f") -> str:
    """Return ``value`` formatted with ``spec``; ``–`` for None or NaN."""
    return format(value, spec) if _known(value) else UNKNOWN


def seconds(value: float | None, digits: int = 1) -> str:
    """Return a time or duration with its unit: ``"215.0 s"``; ``–`` for None or NaN."""
    return f"{value:.{digits}f} s" if _known(value) else UNKNOWN


def probability(value: float | None) -> str:
    """Return a probability with two decimals: ``"P 1.00"``; ``"P –"`` when unknown."""
    return f"P {number(value)}"


def percent(fraction: float | None) -> str:
    """Return a fraction (0–1) as a whole percentage: ``"52 %"``; ``–`` when unknown."""
    return f"{fraction * 100:.0f} %" if _known(fraction) else UNKNOWN


def count(n: int, of: int) -> str:
    """Return ``"16 of 19"``."""
    return f"{n} of {of}"


def values_text(values: Sequence[str]) -> str:
    """Return values joined as ``"1, 3, rest"``."""
    return ", ".join(values)


def marker_text(value: str, marker_map: MarkerMap) -> str:
    """Return a marker value with its name: ``"3 · name"``; the value alone when unmapped."""
    return marker_map.display(value)


def baseline_text(snapshot: Snapshot) -> str:
    """Return the baseline rule and its resolved window, or why it is waiting."""
    window = snapshot.baseline.window
    waiting = (
        "waiting for its markers"
        if isinstance(snapshot.settings.baseline_rule, BaselineMarkers)
        else "waiting for its first sample"
    )
    bounds = waiting if window is None else window.describe()
    return f"{snapshot.settings.baseline_rule.describe()}, {bounds}"
