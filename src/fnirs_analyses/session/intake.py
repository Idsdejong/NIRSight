"""Intake: chunks onto the session's time axis, as the raw history, the markers and a gap count.

The session axis is seconds since the session's first sample. Sources keep their own clock, so the
intake subtracts the first sample's source time (the origin) from every sample and marker time.
Markers that arrive before the first sample wait for it.
"""

from __future__ import annotations

import numpy as np

from fnirs_analyses.core.events import MarkerLog
from fnirs_analyses.core.history import History
from fnirs_analyses.sources.base import Chunk

GAP_FACTOR = 1.5  # a step longer than 1.5 sample periods is a gap
RATE_WINDOW_SECONDS = 10.0  # the received rate is measured over the newest 10 s


class Intake:
    """Puts chunks on the session's time axis: the raw history, the markers and the gap count.

    - ``raw``: ``times (n,)`` in session s and ``values (n, n_channels)`` as the source gave them.
    - ``markers``: in session s, in time order (a ``MarkerLog``).
    - ``arrival_times``: when each sample's chunk arrived, on the feed's clock.
    """

    def __init__(self, n_channels: int, sfreq: float) -> None:
        if not sfreq > 0:
            raise ValueError(f"The intake needs a sample rate > 0 Hz; got {sfreq}")
        self.raw = History(n_channels)
        self.markers = MarkerLog()
        self._arrivals = History(1)
        self._sfreq = sfreq
        self._origin: float | None = None
        self._pending: list[tuple[np.ndarray, np.ndarray]] = []
        self._gaps = 0
        self.last_arrival: float | None = None

    @property
    def origin(self) -> float | None:
        """Return the first sample's source time in s; None before the first sample."""
        return self._origin

    @property
    def gaps(self) -> int:
        """Return the number of steps longer than ``GAP_FACTOR`` sample periods so far."""
        return self._gaps

    @property
    def arrival_times(self) -> np.ndarray:
        """Return a read-only ``(n,)`` view aligned with ``raw``: each sample's chunk
        ``arrival_time`` on the feed's clock, NaN for unstamped chunks."""
        return self._arrivals.values[:, 0]

    def receive(self, chunk: Chunk) -> tuple[np.ndarray, np.ndarray]:
        """Append a chunk's samples to ``raw`` and its markers to ``markers``, on the session axis;
        return the markers added, as session times ``(m,)`` and values ``(m,)`` (those waiting for
        the first sample included, once it comes).

        Raise ``ValueError`` when the sample times don't increase. An empty chunk changes nothing.
        """
        if not chunk.is_empty and np.isfinite(chunk.arrival_time):
            self.last_arrival = chunk.arrival_time
        if self._origin is None:
            if len(chunk.times) == 0:
                if len(chunk.marker_times):
                    self._pending.append((chunk.marker_times, chunk.marker_values))
                return np.empty(0), np.empty(0, dtype=np.str_)
            self._origin = float(chunk.times[0])
        received = [*self._pending, (chunk.marker_times, chunk.marker_values)]
        self._pending = []
        times = np.concatenate([marker_times for marker_times, _ in received]) - self._origin
        values = np.concatenate([marker_values for _, marker_values in received]).astype(np.str_)
        if len(times):
            self.markers.add(times, values)
        self._add_samples(chunk.times, chunk.values, chunk.arrival_time)
        return times, values

    def session_time(self, source_time: float) -> float | None:
        """Return a source time in session s; None before the first sample."""
        if self._origin is None:
            return None
        return source_time - self._origin

    def received_rate_hz(self) -> float | None:
        """Return the sample rate over the newest ``RATE_WINDOW_SECONDS`` of sample times.

        None with fewer than two samples in that stretch.
        """
        newest = self.raw.last_time
        if newest is None:
            return None
        first = self.raw.index_at(newest - RATE_WINDOW_SECONDS)
        count = len(self.raw) - first
        if count < 2:
            return None
        return (count - 1) / (newest - float(self.raw.times[first]))

    def _add_samples(self, times: np.ndarray, values: np.ndarray, arrival_time: float) -> None:
        previous = self.raw.last_time
        session_times = times - self._origin
        self.raw.append(session_times, values)
        if len(session_times) == 0:
            return
        self._arrivals.append(session_times, np.full((len(session_times), 1), arrival_time))
        if previous is None:
            steps = np.diff(session_times)
        else:
            steps = np.diff(session_times, prepend=previous)
        self._gaps += int(np.count_nonzero(steps > GAP_FACTOR / self._sfreq))
