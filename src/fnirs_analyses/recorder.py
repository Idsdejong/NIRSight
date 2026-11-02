"""Recordings: a session's raw samples, triggers and montage, written incrementally to SNIRF.

The recorder knows no Session. Its caller supplies raw arrays, triggers and the montage in use.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from fnirs_analyses.core.montage import Montage
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from fnirs_analyses.sources.base import SourceInfo


@dataclass(frozen=True, slots=True)
class RecordingStatus:
    """The current or last recording, with counts, duration in s and any stopping error."""

    root: str
    folder: str | None
    seconds: float
    samples: int
    triggers: int
    error: str | None = None


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w.-]+", "_", name).strip("._") or "stream"


class Recorder:
    """Own one recording folder holding ``recording.snirf``. ``now`` supplies the wall-clock
    creation time for tests."""

    def __init__(
        self,
        root: str | Path,
        info: SourceInfo,
        *,
        montage: Montage | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.root = Path(root)
        self.created = now()
        stem = f"{self.created:%Y-%m-%d_%H-%M-%S}_{_safe_name(info.name)}"
        self.root.mkdir(parents=True, exist_ok=True)
        folder = self.root / stem
        number = 2
        while True:
            try:
                folder.mkdir()
                break
            except FileExistsError:
                folder = self.root / f"{stem}_{number}"
                number += 1
        self.folder = folder
        self.writer = SnirfWriter(
            folder / "recording.snirf",
            info.channels,
            info.sfreq,
            name=info.name,
            montage=montage,
            created=self.created,
        )
        self.montage = montage
        self.samples = 0
        self.triggers = 0
        self.seconds = 0.0
        self._flushed = -math.inf

    def set_montage(self, montage: Montage | None) -> None:
        """Store ``montage`` in the file when it differs from the one stored."""
        if montage != self.montage:
            self.writer.set_montage(montage)
            self.montage = montage

    def append(self, times: np.ndarray, values: np.ndarray) -> None:
        """Append new raw rows and flush every second of data."""
        self.writer.append(times, values)
        self.samples += len(times)
        if len(times):
            self.seconds = float(times[-1])
            if self.seconds - self._flushed >= 1.0:
                self.writer.flush()
                self._flushed = self.seconds

    def add_triggers(self, times: np.ndarray, values: np.ndarray) -> None:
        """Append new triggers, including late ones."""
        self.writer.add_triggers(times, values)
        self.triggers += len(times)

    def status(self, error: str | None = None) -> RecordingStatus:
        """Return a frozen progress view."""
        return RecordingStatus(
            str(self.root), str(self.folder), self.seconds, self.samples, self.triggers, error
        )

    def close(self) -> None:
        """Flush and close the SNIRF writer."""
        self.writer.close()
