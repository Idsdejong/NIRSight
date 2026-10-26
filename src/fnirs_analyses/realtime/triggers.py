"""Triggers received next to the data, and the rest baseline they mark.

Values follow Turbo-Satori (see ``fnirs_streaming.markers``): 1 is rest, and the
next trigger after it ends the rest block.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_streaming.markers import REST_TRIGGER


@dataclass(frozen=True, slots=True)
class Trigger:
    time: float
    """Seconds since the monitor's first sample (the pipeline's time axis)."""
    value: int


class TriggerLog:
    """Every trigger received this session, in arrival order."""

    def __init__(self) -> None:
        self.triggers: list[Trigger] = []

    def __len__(self) -> int:
        return len(self.triggers)

    def add(self, times: np.ndarray, values: np.ndarray) -> None:
        self.triggers.extend(
            Trigger(float(time), int(value)) for time, value in zip(times, values, strict=True)
        )

    def between(self, start: float, end: float) -> list[Trigger]:
        """Return the triggers with ``start < time <= end`` (as a plot window)."""
        return [trigger for trigger in self.triggers if start < trigger.time <= end]

    @property
    def last(self) -> Trigger | None:
        return self.triggers[-1] if self.triggers else None


def rest_block(triggers: Sequence[Trigger]) -> tuple[float, float] | None:
    """Return ``(start, end)`` of the first rest block, or None while there is none.

    The block runs from the first rest trigger to the next trigger of any value.
    """
    for index, trigger in enumerate(triggers):
        if trigger.value == REST_TRIGGER:
            later = [other.time for other in triggers[index + 1 :] if other.time > trigger.time]
            return (trigger.time, later[0]) if later else None
    return None
