"""Baseline rules: which stretch of the session is the reference for OD and the quality flags.

The rule is a session setting (and part of a bundle), not a preset. ``FirstSeconds`` works without
triggers; ``ProtocolBaseline`` takes the block started by the protocol's ``baseline`` trigger.
``resolve()`` turns a rule into a window once its bounds are known.

A rule is embedded in bundles and session settings, so it has no file header of its own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fnirs_analyses.core.protocol import Protocol, Role
from fnirs_analyses.core.triggers import Trigger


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
class ProtocolBaseline:
    """The block started by the first trigger whose protocol role is ``baseline``."""

    def describe(self) -> str:
        """Return the rule as the user reads it: ``"protocol baseline"``."""
        return "protocol baseline"

    def to_dict(self) -> dict[str, object]:
        """Return ``{"kind": "protocol"}``."""
        return {"kind": "protocol"}


BaselineRule = FirstSeconds | ProtocolBaseline


def baseline_rule_from_dict(data: Mapping[str, object]) -> BaselineRule:
    """Return the rule stored by ``to_dict()``; raise ``ValueError`` for an unknown kind."""
    kind = data.get("kind")
    if kind == "first_seconds":
        return FirstSeconds(float(data.get("seconds", 20.0)))
    if kind == "protocol":
        return ProtocolBaseline()
    raise ValueError(f"Unknown baseline rule kind {kind!r}; use 'first_seconds' or 'protocol'")


def resolve(
    rule: BaselineRule,
    first_time: float | None,
    triggers: Sequence[Trigger],
    protocol: Protocol | None,
) -> BaselineWindow | None:
    """Return the baseline window once its bounds are known, else None.

    - ``first_time``: the session's first sample time, or None before any sample.
    - ``triggers``: in time order, as ``TriggerLog.triggers`` gives them.

    ``FirstSeconds(n)`` gives ``[first_time, first_time + n)``. ``ProtocolBaseline`` takes the
    first trigger whose value has the role ``baseline`` and ends at the next trigger with a later
    time; it is None without a protocol, and while either trigger is missing.

    Whether the data have reached ``end`` is up to the caller: output that needs the baseline stays
    NaN until a sample with ``t >= end`` exists.
    """
    if isinstance(rule, FirstSeconds):
        return None if first_time is None else BaselineWindow(first_time, first_time + rule.seconds)
    if protocol is None:
        return None
    return _protocol_window(triggers, set(protocol.values_with_role(Role.BASELINE)))


def _protocol_window(triggers: Sequence[Trigger], values: set[int]) -> BaselineWindow | None:
    start = next((trigger for trigger in triggers if trigger.value in values), None)
    if start is None:
        return None
    end = next((trigger for trigger in triggers if trigger.time > start.time), None)
    if end is None:
        return None
    return BaselineWindow(start.time, end.time)
