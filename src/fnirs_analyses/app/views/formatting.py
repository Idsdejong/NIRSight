"""Numbers, times and trigger values as docs/program/ui.md writes them.

An unknown value is always ``–``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import Protocol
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


def values_text(values: Sequence[int]) -> str:
    """Return sorted values as ``"1–8"`` when they run without a gap (three or more), else
    ``"1, 3, 9"``."""
    if len(values) >= 3 and values[-1] - values[0] == len(values) - 1:
        return f"{values[0]}–{values[-1]}"
    return ", ".join(str(value) for value in values)


def trigger_text(value: int, protocol: Protocol | None) -> str:
    """Return a trigger value with its protocol name: ``"3 · name"``; the value alone without a
    protocol or an entry."""
    return str(value) if protocol is None else protocol.display(value)


def baseline_text(snapshot: Snapshot) -> str:
    """Return the baseline rule and its resolved window, or why it is waiting."""
    window = snapshot.baseline.window
    waiting = (
        "waiting for its trigger"
        if isinstance(snapshot.settings.baseline_rule, ProtocolBaseline)
        else "waiting for its first sample"
    )
    bounds = waiting if window is None else window.describe()
    return f"{snapshot.settings.baseline_rule.describe()}, {bounds}"
