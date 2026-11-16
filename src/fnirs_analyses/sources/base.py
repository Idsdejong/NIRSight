"""What every source provides: its info, and chunks of samples and markers.

A ``Source`` is polled without blocking; a ``ChunkFeed`` (``SourceReader`` with a thread,
``SyncFeed`` without) hands the polled chunks to the session. Times stay on the source's own
clock (file time, or LSL time); the session subtracts its first sample's time.

To add a source kind, write a class with the ``Source`` members and a ``SourceKind`` value.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np

from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.montage import Montage

SourceKind = Literal["file", "lsl"]


@dataclass(frozen=True, slots=True)
class SourceInfo:
    """What a source provides.

    - ``name``: the file name or the LSL stream's name.
    - ``sfreq``: the nominal sample rate in Hz.
    - ``montage``: None when the source has no optode positions.
    - ``marker_source``: ``"file"``, a marker stream's name, or None when no markers can come.
    - ``length_seconds``: the recording's length for files, None for streams.
    - ``participant_age_years``: from the dataset's ``participants.tsv``; None when unknown.
    - ``ignored_columns``: the stream's columns left out of ``channels`` because they are not raw
      wavelength channels (a frame counter, HbO and HbR).
    """

    name: str
    kind: SourceKind
    channels: tuple[ChannelInfo, ...]
    sfreq: float
    montage: Montage | None
    marker_source: str | None
    length_seconds: float | None
    participant_age_years: int | None = None
    ignored_columns: int = 0


@dataclass(frozen=True, slots=True, eq=False)
class Chunk:
    """Samples and markers that are new since the previous poll; arrays are not to be changed.

    - ``times``: ``(n,)`` s on the source's clock; ``values``: ``(n, n_channels)``.
    - ``marker_times``: ``(m,)`` s on the source's clock; ``marker_values``: ``(m,)`` str.
    - ``arrival_time``: when the feed received the chunk, on the feed's clock; NaN until stamped.
    """

    times: np.ndarray
    values: np.ndarray
    marker_times: np.ndarray
    marker_values: np.ndarray
    arrival_time: float = math.nan

    def __post_init__(self) -> None:
        if self.times.ndim != 1 or self.values.ndim != 2 or len(self.values) != len(self.times):
            raise ValueError(
                f"Chunk: expected times (n,) and values (n, n_channels); "
                f"got {self.times.shape} and {self.values.shape}"
            )
        if self.marker_times.shape != self.marker_values.shape or self.marker_times.ndim != 1:
            raise ValueError(
                f"Chunk: expected marker times and values of one shape (m,); "
                f"got {self.marker_times.shape} and {self.marker_values.shape}"
            )

    @classmethod
    def empty(cls, n_channels: int) -> Chunk:
        """Return a chunk without samples or markers."""
        return cls(
            times=np.empty(0),
            values=np.empty((0, n_channels)),
            marker_times=np.empty(0),
            marker_values=np.empty(0, dtype=np.str_),
        )

    @property
    def is_empty(self) -> bool:
        """Return whether the chunk has neither samples nor markers."""
        return len(self.times) == 0 and len(self.marker_times) == 0


@dataclass(frozen=True, slots=True)
class FeedStatus:
    """How a feed is doing.

    - ``queue_length``: chunks received but not drained yet.
    - ``newest_time``: the newest sample time received, on the source's clock; None before any.
    - ``error``: why reading stopped, e.g. ``"RuntimeError: device lost"``; None while fine.
    - ``exhausted``: the source has nothing more and every chunk was drained.
    """

    queue_length: int = 0
    newest_time: float | None = None
    error: str | None = None
    exhausted: bool = False


class Source(Protocol):
    """A file or stream that is polled for new samples and markers."""

    @property
    def info(self) -> SourceInfo:
        """Return what the source provides."""
        ...

    @property
    def exhausted(self) -> bool:
        """Return whether every sample and marker has been handed out (never, for streams)."""
        ...

    def poll(self) -> Chunk:
        """Return what is new since the last call, without blocking."""
        ...

    def close(self) -> None:
        """Release what the source holds."""
        ...


class ChunkFeed(Protocol):
    """Hands a source's chunks to the session, stamped with their arrival time."""

    @property
    def info(self) -> SourceInfo:
        """Return what the source provides."""
        ...

    def drain(self) -> list[Chunk]:
        """Return the chunks received since the last call, oldest first."""
        ...

    def status(self) -> FeedStatus:
        """Return the queue length, the newest sample time, any error and exhaustion."""
        ...

    def close(self) -> None:
        """Stop reading and close the source."""
        ...
