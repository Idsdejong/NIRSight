"""Smooth scrolling for the signal window: between snapshots the shown end time glides at the
data's rate instead of jumping one sample at a time, a short lag behind the newest sample so the
curves always reach the right edge. Wall times are passed in, so the class has no clock."""

from __future__ import annotations

from collections import deque

HISTORY_SECONDS = 3.0  # wall seconds of data updates the rate is estimated from
LAG_STEPS = 1.5  # the lag behind the newest sample, in mean data steps between updates
MAX_LAG_SECONDS = 1.0  # stream seconds; a faster replay hitches rather than lag more
GAIN = 4.0  # per wall second: how fast the shown end corrects toward its target
MAX_FRAME_SECONDS = 0.1  # a longer pause between frames advances as if it were this long
SNAP_SECONDS = 3.0  # a larger error jumps to the newest sample: a seek, a restart, the tab shown


class Scroll:
    """The end time to show, following ``update``'s newest sample times."""

    def __init__(self) -> None:
        self._updates: deque[tuple[float, float]] = deque()  # (wall, newest) as newest grew
        self._newest = 0.0
        self._running = False
        self._shown: float | None = None
        self._frame: float | None = None  # the wall time of the last ``at``

    @property
    def running(self) -> bool:
        """Return whether more data are coming, so the end keeps moving."""
        return self._running

    def update(self, newest: float, wall: float, *, running: bool) -> None:
        """Note the newest sample time at ``wall``; ``running`` while more data are coming."""
        if not running or (self._updates and newest < self._updates[-1][1]):
            self._updates.clear()
        if running and (not self._updates or newest > self._updates[-1][1]):
            self._updates.append((wall, newest))
            while wall - self._updates[0][0] > HISTORY_SECONDS:
                self._updates.popleft()
        self._newest = newest
        self._running = running

    def at(self, wall: float) -> float:
        """Return the end time to show at ``wall``: never past the newest sample, never moving
        back while running, and the newest sample itself once the data stop."""
        previous, frame = self._shown, self._frame
        self._frame = wall
        newest = self._newest
        if (
            not self._running
            or len(self._updates) < 2
            or previous is None
            or frame is None
            or self._updates[0][0] == self._updates[-1][0]
        ):
            self._shown = newest
            return newest
        (first_wall, first), (last_wall, last) = self._updates[0], self._updates[-1]
        rate = (last - first) / (last_wall - first_wall)
        lag = min(MAX_LAG_SECONDS, LAG_STEPS * (last - first) / (len(self._updates) - 1))
        target = min(newest, last + (wall - last_wall) * rate - lag)
        if abs(target - previous) > SNAP_SECONDS:
            shown = newest  # the glide resumes once the target catches up
        else:
            step = min(max(wall - frame, 0.0), MAX_FRAME_SECONDS)
            shown = max(previous, previous + (rate + GAIN * (target - previous)) * step)
        self._shown = min(shown, newest)
        return self._shown
