"""Windows: the grid of window ends, the samples in each window and the class at each end.

Training, batch and live use these functions, so their windows are the same. End *k* is always
computed as ``first_end + k · step_seconds``, never as a running sum, so every path gets the same
floats. The window for end ``e`` holds the samples with ``e − W ≤ t < e``; it is complete once a
sample with ``t ≥ e`` exists.

The label of end ``e`` is read at ``e − D``. Those label times sit half a step off the baseline
end (``b + (k + ½) · S``): protocols put their triggers on whole steps after the baseline, so a
label time never lands on a trigger, where sample snapping would decide the label by chance.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.classify.tasks import NO_CLASS, Classes
from fnirs_analyses.core.json_files import check_keys, require_number
from fnirs_analyses.core.triggers import Trigger

_FIELDS = ("window_seconds", "step_seconds", "delay_seconds")


@dataclass(frozen=True, slots=True)
class WindowSpec:
    """Window length W, step S and label delay D, in s: W > 0, S > 0, D ≥ 0, all finite."""

    window_seconds: float = 10.0
    step_seconds: float = 1.0
    delay_seconds: float = 5.0

    def __post_init__(self) -> None:
        for name in _FIELDS:
            object.__setattr__(self, name, require_number(getattr(self, name), name))
        if not all(math.isfinite(getattr(self, name)) for name in _FIELDS):
            raise ValueError(f"Window settings must be finite; got {self}")
        if not (self.window_seconds > 0 and self.step_seconds > 0 and self.delay_seconds >= 0):
            raise ValueError(
                f"Windows need a length and a step > 0 s and a delay ≥ 0 s; got "
                f"{self.window_seconds:g}, {self.step_seconds:g} and {self.delay_seconds:g} s"
            )

    def first_end(self, baseline_end: float) -> float:
        """Return the first window end in s: the first ``e ≥ b + W`` whose label time ``e − D``
        is ``b + (k + ½) · S`` for a whole ``k``, with ``b`` the baseline end."""
        return baseline_end + self._first_offset()

    def _first_offset(self) -> float:
        """Return ``D + (k + ½) · S`` for the smallest whole ``k`` that makes it ≥ W."""
        step, delay, width = self.step_seconds, self.delay_seconds, self.window_seconds
        k = math.ceil((width - delay) / step - 0.5)
        # The division can round either way; step to the exact answer with the offset's own
        # expression.
        while delay + (k - 0.5) * step >= width:
            k -= 1
        while delay + (k + 0.5) * step < width:
            k += 1
        return delay + (k + 0.5) * step

    def to_dict(self) -> dict[str, object]:
        """Return ``{"window_seconds", "step_seconds", "delay_seconds"}``."""
        return {name: getattr(self, name) for name in _FIELDS}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> WindowSpec:
        """Return the spec stored by ``to_dict()``; unknown and missing keys are errors."""
        check_keys(data, _FIELDS, "The window settings")
        return cls(**{name: require_number(data[name], name) for name in _FIELDS})


def grid_ends(
    first_end: float, step_seconds: float, start_index: int, newest_time: float
) -> np.ndarray:
    """Return the ends ``first_end + k · step`` for ``k ≥ start_index`` with end ≤ ``newest_time``.

    The result is ``(m,)`` float64 in s, in order.
    """
    count = max(0, math.floor((newest_time - first_end) / step_seconds) + 2)
    ends = first_end + np.arange(start_index, count) * step_seconds
    return ends[ends <= newest_time]


def first_index_after(first_end: float, step_seconds: float, time: float) -> int:
    """Return the smallest ``k ≥ 0`` with ``first_end + k · step > time``."""
    k = max(0, math.floor((time - first_end) / step_seconds))
    # The division can round either way; step to the exact answer with the grid's own expression.
    while k > 0 and first_end + (k - 1) * step_seconds > time:
        k -= 1
    while first_end + k * step_seconds <= time:
        k += 1
    return k


def window_bounds(
    times: np.ndarray, ends: np.ndarray, window_seconds: float
) -> tuple[np.ndarray, np.ndarray]:
    """Return the index starts and stops of the samples with ``e − W ≤ t < e``, per end.

    ``times`` is ``(n,)`` increasing; both results are ``(m,)`` int, so window ``i`` is
    ``times[starts[i]:stops[i]]``.
    """
    ends = np.asarray(ends, dtype=np.float64)
    starts = np.searchsorted(times, ends - window_seconds, side="left")
    stops = np.searchsorted(times, ends, side="left")
    return starts, stops


def expected_classes(
    classes: Classes, triggers: Sequence[Trigger], ends: np.ndarray, delay_seconds: float
) -> np.ndarray:
    """Return the class index of the label at ``e − D`` per end, ``(m,)`` int.

    The label at ``u`` is the value of the latest trigger with time ≤ ``u``; ``NO_CLASS`` where
    there is none yet or its value is in no class. ``triggers`` are in time order.
    """
    ends = np.asarray(ends, dtype=np.float64)
    trigger_times = np.array([trigger.time for trigger in triggers], dtype=np.float64)
    trigger_values = np.array([trigger.value for trigger in triggers], dtype=np.int64)
    index = np.searchsorted(trigger_times, ends - delay_seconds, side="right") - 1
    result = np.full(len(ends), NO_CLASS, dtype=np.int64)
    if not len(triggers):
        return result
    labels = trigger_values[np.maximum(index, 0)]
    for value in np.unique(trigger_values):
        result[(index >= 0) & (labels == value)] = classes.index_of(int(value))
    return result


def label_margins(
    triggers: Sequence[Trigger], ends: np.ndarray, delay_seconds: float
) -> np.ndarray:
    """Return the distance in s from each label time ``e − D`` to the nearest trigger, ``(m,)``;
    inf without triggers. Triggers are in time order. A small margin means sample snapping can
    decide the label."""
    labels = np.asarray(ends, dtype=np.float64) - delay_seconds
    if not len(triggers):
        return np.full(len(labels), np.inf)
    trigger_times = np.array([trigger.time for trigger in triggers], dtype=np.float64)
    after = np.searchsorted(trigger_times, labels)
    before = trigger_times[np.maximum(after - 1, 0)]
    later = trigger_times[np.minimum(after, len(trigger_times) - 1)]
    return np.minimum(np.abs(labels - before), np.abs(labels - later))


def trigger_in_force(triggers: Sequence[Trigger], time: float) -> Trigger | None:
    """Return the latest trigger with time ≤ ``time``; None before the first. Triggers in order."""
    times = [trigger.time for trigger in triggers]
    index = int(np.searchsorted(times, time, side="right")) - 1
    return triggers[index] if index >= 0 else None
