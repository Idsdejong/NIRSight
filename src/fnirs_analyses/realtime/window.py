"""Fixed-size windows holding the newest samples of a live stream."""

from __future__ import annotations

import numpy as np


def push_samples(
    buffer: np.ndarray,
    count: int,
    times: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, int]:
    """Append samples to a fixed-size window buffer, dropping the oldest when full.

    ``buffer`` has shape ``(capacity, 1 + n_channels)``; rows ``[:count]`` hold a
    timestamp followed by one value per channel, oldest first. ``values`` has shape
    ``(n,)`` for one channel or ``(n, n_channels)``. Returns a new ``(buffer, count)``;
    the input is not modified.
    """
    capacity = len(buffer)
    chunk = np.column_stack((times, values))[-capacity:]
    keep = min(count, capacity - len(chunk))
    updated = np.full_like(buffer, np.nan)
    updated[:keep] = buffer[count - keep : count]
    updated[keep : keep + len(chunk)] = chunk
    return updated, keep + len(chunk)


class SampleWindow:
    """The newest ``capacity`` samples of a multi-channel signal."""

    def __init__(self, capacity: int, n_channels: int) -> None:
        self._buffer = np.full((capacity, 1 + n_channels), np.nan)
        self._count = 0

    def __len__(self) -> int:
        return self._count

    def push(self, times: np.ndarray, values: np.ndarray) -> None:
        """Append a chunk of ``times`` ``(n,)`` and ``values`` ``(n, n_channels)``."""
        self._buffer, self._count = push_samples(self._buffer, self._count, times, values)

    def last(self, seconds: float, end: float | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Return ``(times, values)`` for the ``seconds`` up to ``end``.

        ``end`` defaults to the newest sample; an earlier ``end`` shows a frozen view.
        """
        rows = self._buffer[: self._count]
        if not len(rows):
            return np.empty(0), np.empty((0, self._buffer.shape[1] - 1))
        end = rows[-1, 0] if end is None else end
        keep = (rows[:, 0] > end - seconds) & (rows[:, 0] <= end)
        return rows[keep, 0], rows[keep, 1:]
