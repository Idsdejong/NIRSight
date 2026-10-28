"""History: a growable, append-only store of samples.

The session keeps the raw samples, and later each processed tap, in a ``History``. Rows below the
published length are never written again: appending writes past them, and growing copies them into
a new buffer while the old one stays as it was. A view handed out earlier therefore keeps its
values, so snapshots can hold views instead of copies and another thread can read them while the
session thread appends.

``as_chunk()`` holds the checks every consumer of pushed chunks shares (History, the pipeline, the
quality tracker): shapes, finite times, and times that keep increasing.
"""

from __future__ import annotations

import numpy as np


class History:
    """Growable, append-only store of ``times (n,)`` and ``values (n, n_channels)``, float64.

    Times are in seconds and strictly increase. ``capacity`` is the number of rows allocated at
    first; the buffer grows to at least twice its size when it is full.
    """

    def __init__(self, n_channels: int, capacity: int = 256) -> None:
        if capacity < 1:
            raise ValueError(f"History capacity must be at least 1; got {capacity}")
        self._n_channels = n_channels
        self._times = np.empty(capacity)
        self._values = np.empty((capacity, n_channels))
        self._length = 0

    def __len__(self) -> int:
        return self._length

    @property
    def n_channels(self) -> int:
        """Return the number of value columns."""
        return self._n_channels

    @property
    def times(self) -> np.ndarray:
        """Return a read-only view of the times, ``(n,)`` in s."""
        return _read_only(self._times[: self._length])

    @property
    def values(self) -> np.ndarray:
        """Return a read-only view of the values, ``(n, n_channels)``."""
        return _read_only(self._values[: self._length])

    @property
    def last_time(self) -> float | None:
        """Return the time of the newest sample, or None when the history is empty."""
        if self._length == 0:
            return None
        return float(self._times[self._length - 1])

    def append(self, times: np.ndarray, values: np.ndarray) -> None:
        """Copy a chunk of ``times (k,)`` and ``values (k, n_channels)`` onto the end.

        An empty chunk does nothing. Times must be finite and strictly increase, within the chunk
        and after the last stored time. The input arrays are neither kept nor changed.
        """
        times, values = as_chunk(times, values, self._n_channels, self.last_time, "History.append")
        if len(times) == 0:
            return
        end = self._length + len(times)
        if end > len(self._times):
            self._grow(end)
        self._times[self._length : end] = times
        self._values[self._length : end] = values
        self._length = end

    def index_at(self, time: float) -> int:
        """Return the number of samples with ``t < time``."""
        return int(np.searchsorted(self._times[: self._length], time, side="left"))

    def slice(self, start: float, end: float) -> tuple[np.ndarray, np.ndarray]:
        """Return read-only views of the samples with ``start <= t < end``: times and values."""
        first, stop = self.index_at(start), self.index_at(end)
        return self.times[first:stop], self.values[first:stop]

    def _grow(self, needed: int) -> None:
        capacity = max(2 * len(self._times), needed)
        times = np.empty(capacity)
        values = np.empty((capacity, self._n_channels))
        times[: self._length] = self._times[: self._length]
        values[: self._length] = self._values[: self._length]
        self._times, self._values = times, values


def as_chunk(
    times: np.ndarray,
    values: np.ndarray,
    n_channels: int,
    last_time: float | None,
    where: str,
    hint: str = "",
) -> tuple[np.ndarray, np.ndarray]:
    """Return times and values as float64 arrays, checked to continue a stream of samples.

    Raise ValueError, starting with ``where`` ("History.append"), unless times are (k,) and values
    (k, n_channels), times are finite, and they strictly increase within the chunk and after
    ``last_time``. ``hint`` ends the message about order ("To recompute, build a new pipeline").
    """
    times = np.asarray(times, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    if times.ndim != 1 or values.ndim != 2 or values.shape != (len(times), n_channels):
        raise ValueError(
            f"{where}: expected times (k,) and values (k, {n_channels}); "
            f"got {times.shape} and {values.shape}"
        )
    if len(times) == 0:
        return times, values
    if not np.all(np.isfinite(times)):
        raise ValueError(f"{where}: times must be finite; the chunk holds NaN or inf")
    steps = np.diff(times, prepend=-np.inf if last_time is None else last_time)
    if np.any(steps <= 0):
        bad = int(np.argmax(steps <= 0))
        previous = last_time if bad == 0 else float(times[bad - 1])
        ending = f". {hint}" if hint else ""
        raise ValueError(
            f"{where}: times must increase; got {float(times[bad])} after {previous}{ending}"
        )
    return times, values


def _read_only(view: np.ndarray) -> np.ndarray:
    view.flags.writeable = False
    return view
