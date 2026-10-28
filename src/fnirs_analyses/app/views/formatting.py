"""Numbers, times and trigger values as ui.md writes them; an unknown value is always ``–``."""

from __future__ import annotations

import math

from fnirs_analyses.core.protocol import Protocol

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


def trigger_text(value: int, protocol: Protocol | None) -> str:
    """Return a trigger value with its protocol name: ``"3 · name"``; the value alone without a
    protocol or an entry."""
    return str(value) if protocol is None else protocol.display(value)
