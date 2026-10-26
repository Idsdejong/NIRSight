"""Signal-quality and stream-health numbers for a live stream."""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ChannelStats:
    """Per-channel statistics over a window; each field has one value per channel."""

    last: np.ndarray
    mean: np.ndarray
    sd: np.ndarray
    cv_percent: np.ndarray


def channel_stats(values: np.ndarray) -> ChannelStats:
    """Return last value, mean, SD and coefficient of variation of ``(n, channels)``.

    NaNs are ignored. The coefficient of variation (SD / |mean| in %) is the usual
    raw-intensity quality measure; it is meaningless for zero-mean signals.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN channels
        mean = np.nanmean(values, axis=0)
        sd = np.nanstd(values, axis=0)
    last = values[-1] if len(values) else np.full(values.shape[1], np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        cv_percent = 100.0 * sd / np.abs(mean)
    return ChannelStats(last, mean, sd, cv_percent)


def observed_rate(times: np.ndarray) -> float | None:
    """Return the sample rate implied by ``times``, or None with fewer than two."""
    if len(times) < 2 or times[-1] <= times[0]:
        return None
    return (len(times) - 1) / float(times[-1] - times[0])


@dataclass
class StreamHealth:
    """Counts samples and timestamp gaps as chunks arrive."""

    sfreq: float
    samples: int = 0
    gaps: int = 0
    last_timestamp: float | None = None
    last_arrival: float | None = None

    def update(self, times: np.ndarray, now: float) -> None:
        """Record a chunk of LSL ``times`` that arrived at monotonic time ``now``."""
        if not len(times):
            return
        previous = [] if self.last_timestamp is None else [self.last_timestamp]
        deltas = np.diff(np.concatenate((previous, times)))
        if self.sfreq > 0:
            self.gaps += int(np.count_nonzero(deltas > 1.5 / self.sfreq))
        self.samples += len(times)
        self.last_timestamp = float(times[-1])
        self.last_arrival = now

    def stalled(self, now: float) -> bool:
        """Whether no data arrived for 2 s (or three sample periods, if longer)."""
        if self.last_arrival is None:
            return False
        limit = max(2.0, 3.0 / self.sfreq) if self.sfreq > 0 else 2.0
        return now - self.last_arrival > limit
