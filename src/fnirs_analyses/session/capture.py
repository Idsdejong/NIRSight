"""The capture of a live session: its raw samples and markers, written to SNIRF as they arrive.

A capture is written to ``sourcedata/nirsight/<recording name>`` of the dataset, in session
seconds (the first sample at 0.0) and float64, with the markers as one stim group per value.
Stop finalizes it into the recording (``formats.bids.write.finalize_capture``); Discard deletes
it. A write error propagates, so the session runner stops the run and the file stays.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from fnirs_analyses.core.montage import Montage
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from fnirs_analyses.sources.base import SourceInfo

FLUSH_SECONDS = 1.0  # data written between flushes to disk


@dataclass(frozen=True, slots=True)
class CaptureStatus:
    """The capture so far: its file, the newest sample's session time in s, samples, markers."""

    path: str
    seconds: float
    samples: int
    markers: int


class Capture:
    """Own the capture SNIRF at ``path`` (which must not exist), named by ``subject``, with the
    source's channels, rate and positions. ``now`` gives the measurement date and time."""

    def __init__(
        self,
        path: str | os.PathLike[str],
        info: SourceInfo,
        subject: str,
        *,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._writer = SnirfWriter(
            self.path,
            info.channels,
            info.sfreq,
            name=subject,
            montage=info.montage,
            created=now(),
        )
        self._samples = 0
        self._markers = 0
        self._seconds = 0.0
        self._flushed = -math.inf

    def write(
        self,
        times: np.ndarray,
        values: np.ndarray,
        marker_times: np.ndarray,
        marker_values: np.ndarray,
    ) -> None:
        """Append new raw rows ``(n,)``/``(n, channels)`` and new markers, all in session s; flush
        once every ``FLUSH_SECONDS`` of data."""
        self._writer.append(times, values)
        self._writer.add_markers(marker_times, marker_values)
        self._samples += len(times)
        self._markers += len(marker_times)
        if len(times):
            self._seconds = float(times[-1])
        if self._seconds - self._flushed >= FLUSH_SECONDS:
            self._writer.flush()
            self._flushed = self._seconds

    def set_montage(self, montage: Montage | None) -> None:
        """Replace the positions in the capture's probe; the dataset's optode files are what a
        BIDS reader uses, so this only keeps the SNIRF consistent."""
        self._writer.set_montage(montage)

    def status(self) -> CaptureStatus:
        """Return the capture so far."""
        return CaptureStatus(str(self.path), self._seconds, self._samples, self._markers)

    def close(self) -> None:
        """Flush and close the file; safe to call again."""
        self._writer.close()
