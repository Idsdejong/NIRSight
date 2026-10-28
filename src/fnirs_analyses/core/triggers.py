"""Triggers: trigger values at times, kept in time order.

Markers can arrive late, so ``TriggerLog.add`` inserts each trigger at its place in time rather than
at the end. The engine knows trigger values only; names and roles come from the protocol.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class Trigger:
    """A trigger value at a time in s, on the clock of whatever holds it."""

    time: float
    value: int


class TriggerLog:
    """Triggers in time order; triggers with equal times keep their arrival order."""

    def __init__(self, triggers: Iterable[Trigger] = ()) -> None:
        self._times: list[float] = []
        self._triggers: list[Trigger] = []
        self._cached: tuple[Trigger, ...] | None = ()
        for trigger in triggers:
            self._insert(trigger)

    def __len__(self) -> int:
        return len(self._triggers)

    def add(self, times: Sequence[float] | np.ndarray, values: Sequence[int] | np.ndarray) -> None:
        """Insert triggers given as parallel sequences of times (s) and values."""
        if len(times) != len(values):
            raise ValueError(
                f"TriggerLog.add: got {len(times)} times and {len(values)} values; "
                "pass one value per time"
            )
        for time, value in zip(times, values, strict=True):
            self._insert(Trigger(float(time), int(value)))

    @property
    def triggers(self) -> tuple[Trigger, ...]:
        """Return all triggers in time order, as a tuple that is safe to hand to another thread."""
        if self._cached is None:
            self._cached = tuple(self._triggers)
        return self._cached

    @property
    def last(self) -> Trigger | None:
        """Return the latest trigger in time, or None when there is none."""
        return self._triggers[-1] if self._triggers else None

    def between(self, start: float, end: float) -> tuple[Trigger, ...]:
        """Return the triggers with ``start <= time < end``, in time order."""
        first = bisect_left(self._times, start)
        stop = bisect_left(self._times, end)
        return tuple(self._triggers[first:stop])

    def label_at(self, time: float) -> int | None:
        """Return the value of the latest trigger at or before ``time``; None if there is none."""
        index = bisect_right(self._times, time)
        return self._triggers[index - 1].value if index else None

    def _insert(self, trigger: Trigger) -> None:
        index = bisect_right(self._times, trigger.time)
        self._times.insert(index, trigger.time)
        self._triggers.insert(index, trigger)
        self._cached = None
