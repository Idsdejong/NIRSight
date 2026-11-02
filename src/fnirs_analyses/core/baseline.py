"""Baseline rules: which stretch of the session is the reference for OD and the quality flags.

The rule is a session setting (and part of a model), not a preset. ``FirstSeconds`` works without
markers; ``BaselineMarkers`` takes the stretch from the first baseline-role marker to the first
strictly later marker that isn't baseline-role. ``resolve()`` turns a rule into a window once its
bounds are known.

A rule is embedded in models and session settings, so it has no file header of its own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fnirs_analyses.core.events import Marker, MarkerMap, Role


@dataclass(frozen=True, slots=True)
class BaselineWindow:
    """The baseline: samples with ``start <= t < end``, in s on the clock of the times given."""

    start: float
    end: float

    def describe(self) -> str:
        """Return the window as the user reads it: ``"0.0–20.0 s"``."""
        return f"{self.start:.1f}–{self.end:.1f} s"


@dataclass(frozen=True, slots=True)
class FirstSeconds:
    """The first ``seconds`` s from the session's first sample."""

    seconds: float = 20.0

    def __post_init__(self) -> None:
        if not self.seconds > 0:
            raise ValueError(f"A first-seconds baseline needs a length > 0 s; got {self.seconds}")

    def describe(self) -> str:
        """Return the rule as the user reads it: ``"first 20 s"``."""
        return f"first {self.seconds:g} s"

    def to_dict(self) -> dict[str, object]:
        """Return ``{"kind": "first_seconds", "seconds": ...}``."""
        return {"kind": "first_seconds", "seconds": self.seconds}


@dataclass(frozen=True, slots=True)
class BaselineMarkers:
    """From the first baseline-role marker to the first strictly later marker that isn't
    baseline-role: consecutive baseline markers form one baseline."""

    def describe(self) -> str:
        """Return the rule as the user reads it: ``"baseline markers"``."""
        return "baseline markers"

    def to_dict(self) -> dict[str, object]:
        """Return ``{"kind": "baseline_markers"}``."""
        return {"kind": "baseline_markers"}


BaselineRule = FirstSeconds | BaselineMarkers


def baseline_rule_from_dict(data: Mapping[str, object]) -> BaselineRule:
    """Return the rule stored by ``to_dict()``; raise ``ValueError`` for an unknown kind."""
    kind = data.get("kind")
    if kind == "first_seconds":
        return FirstSeconds(float(data.get("seconds", 20.0)))
    if kind == "baseline_markers":
        return BaselineMarkers()
    raise ValueError(
        f"Unknown baseline rule kind {kind!r}; use 'first_seconds' or 'baseline_markers'"
    )


def resolve(
    rule: BaselineRule,
    first_time: float | None,
    markers: Sequence[Marker],
    marker_map: MarkerMap,
) -> BaselineWindow | None:
    """Return the baseline window once its bounds are known, else None.

    - ``first_time``: the session's first sample time, or None before any sample.
    - ``markers``: in time order, as ``MarkerLog.markers`` gives them.

    ``FirstSeconds(n)`` gives ``[first_time, first_time + n)``. ``BaselineMarkers`` starts at the
    first marker whose value has the role ``baseline`` and ends at the first strictly later marker
    whose value doesn't; it is None while either marker is missing.

    Whether the data have reached ``end`` is up to the caller: output that needs the baseline stays
    NaN until a sample with ``t >= end`` exists.
    """
    if isinstance(rule, FirstSeconds):
        return None if first_time is None else BaselineWindow(first_time, first_time + rule.seconds)
    return _marker_window(markers, set(marker_map.values_with_role(Role.BASELINE)))


def _marker_window(markers: Sequence[Marker], values: set[str]) -> BaselineWindow | None:
    start = next((marker for marker in markers if marker.value in values), None)
    if start is None:
        return None
    end = next(
        (marker for marker in markers if marker.time > start.time and marker.value not in values),
        None,
    )
    if end is None:
        return None
    return BaselineWindow(start.time, end.time)
