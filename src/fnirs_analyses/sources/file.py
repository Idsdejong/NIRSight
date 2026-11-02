"""FileSource: a recording replayed at a set speed, with pause and progress.

Samples and markers are grouped into packets of ``chunk_seconds`` of file time, counted from the
first sample. The replay clock starts at the first ``poll()``; a packet is released once the
replay position has passed its end, so at 1× a sample at ``t`` comes out about ``chunk_seconds``
after ``t``, as from a device that sends chunks. At ``MAX_SPEED`` one poll returns everything
left.

``seek()`` catches up to a later position: the packets up to it go out over the next polls, at
most ``SEEK_SECONDS_PER_POLL`` of file time per poll whatever the speed or pause, so a reader never
gets the whole file at once. The replay never goes back; a new source rewinds.

The source lives on the reader thread while the session sets pause and speed, so a lock guards the
state.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.core.recording import Recording
from fnirs_analyses.sources.base import Chunk, SourceInfo

MAX_SPEED = math.inf
SEEK_SECONDS_PER_POLL = 10.0  # file time released per poll while catching up (~1000× at 10 ms)


@dataclass(frozen=True, slots=True)
class Progress:
    """Where a replay is, as of the last poll or setter.

    ``position_seconds`` counts from the recording's first sample and is at most
    ``length_seconds``; ``seek_to_seconds`` is the position a seek is catching up to, None
    otherwise.
    """

    position_seconds: float
    length_seconds: float
    speed: float
    paused: bool
    seek_to_seconds: float | None = None


class FileSource:
    """Replays a recording in packets of ``chunk_seconds`` at ``speed`` × real time.

    ``clock`` gives the real time in s; tests pass a fake one.
    """

    def __init__(
        self,
        recording: Recording,
        *,
        speed: float = 1.0,
        chunk_seconds: float = 0.25,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        _check_speed(speed)
        if not chunk_seconds > 0:
            raise ValueError(f"FileSource: chunk_seconds must be > 0; got {chunk_seconds}")
        self._recording = recording
        self._chunk_seconds = chunk_seconds
        self._clock = clock
        self.info = SourceInfo(
            name=recording.name,
            kind="file",
            channels=recording.channels,
            sfreq=recording.sfreq,
            montage=recording.montage,
            marker_source="file" if recording.markers else None,
            length_seconds=recording.duration_seconds,
            participant_age_years=recording.participant_age_years,
        )

        start = float(recording.times[0])
        self._marker_times = _read_only(np.array([m.time for m in recording.markers], dtype=float))
        self._marker_values = _read_only(
            np.array([m.value for m in recording.markers], dtype=np.str_)
        )
        self._sample_packets = np.floor((recording.times - start) / chunk_seconds)
        self._marker_packets = np.floor((self._marker_times - start) / chunk_seconds)

        self._lock = threading.Lock()
        self._speed = speed
        self._paused = False
        self._position = 0.0
        self._seek_to: float | None = None
        self._last_tick: float | None = None
        self._samples_out = 0
        self._markers_out = 0

    @property
    def exhausted(self) -> bool:
        """Return whether every sample and marker has been released."""
        with self._lock:
            samples_left = len(self._sample_packets) - self._samples_out
            markers_left = len(self._marker_packets) - self._markers_out
        return samples_left == 0 and markers_left == 0

    @property
    def progress(self) -> Progress:
        """Return the replay position, length, speed and pause state."""
        length = self.info.length_seconds
        with self._lock:
            return Progress(
                position_seconds=min(self._position, length),
                length_seconds=length,
                speed=self._speed,
                paused=self._paused,
                seek_to_seconds=None if self._seek_to is None else min(self._seek_to, length),
            )

    def poll(self) -> Chunk:
        """Return the samples and markers of the packets the replay has passed since last time."""
        with self._lock:
            if self._last_tick is None:
                self._last_tick = self._clock()
            self._advance()
            self._catch_up()
            packets = self._packets_passed()
            samples = slice(self._samples_out, _count_below(self._sample_packets, packets))
            markers = slice(self._markers_out, _count_below(self._marker_packets, packets))
            self._samples_out, self._markers_out = samples.stop, markers.stop
        return Chunk(
            times=self._recording.times[samples],
            values=self._recording.intensities[samples],
            marker_times=self._marker_times[markers],
            marker_values=self._marker_values[markers],
        )

    def pause(self) -> None:
        """Stop the replay clock."""
        with self._lock:
            self._advance()
            self._paused = True

    def resume(self) -> None:
        """Restart the replay clock."""
        with self._lock:
            self._advance()
            self._paused = False

    def set_speed(self, speed: float) -> None:
        """Set the speed: a factor > 0 of real time, or ``MAX_SPEED``."""
        _check_speed(speed)
        with self._lock:
            self._advance()
            self._speed = speed

    def seek(self, position_seconds: float) -> None:
        """Catch up to ``position_seconds`` (from the first sample; at or past the length, the
        end).

        The packets up to it go out over the next polls, at most ``SEEK_SECONDS_PER_POLL`` of
        file time per poll, whatever the speed or pause, and the replay clock waits meanwhile.
        Then the replay goes on at its speed, or stays paused. A position at or before the
        current one changes nothing: a replay never goes back. Raise ``ValueError`` for a
        negative or non-finite position.
        """
        if not (math.isfinite(position_seconds) and position_seconds >= 0):
            raise ValueError(
                f"FileSource: seek needs a finite position ≥ 0 s; got {position_seconds}"
            )
        length = self.info.length_seconds
        # The last packet is out only once the position has passed its end.
        target = length + self._chunk_seconds if position_seconds >= length else position_seconds
        with self._lock:
            self._advance()
            if target > self._position:
                self._seek_to = target

    def close(self) -> None:
        """Do nothing: a file source holds no resources."""

    def _advance(self) -> None:
        """Bring the position up to now with the current speed and pause state (under the lock).

        While seeking the clock waits: only the last tick moves.
        """
        if self._last_tick is None:
            return
        now = self._clock()
        if not self._paused and self._seek_to is None:
            if math.isinf(self._speed):
                self._position = math.inf
            else:
                self._position += (now - self._last_tick) * self._speed
        self._last_tick = now

    def _catch_up(self) -> None:
        """Move a seek on by at most ``SEEK_SECONDS_PER_POLL`` (under the lock)."""
        if self._seek_to is None:
            return
        self._position = min(self._seek_to, self._position + SEEK_SECONDS_PER_POLL)
        if self._position >= self._seek_to:
            self._seek_to = None

    def _packets_passed(self) -> float:
        """Return how many packets the position has passed; inf at max speed (under the lock)."""
        if math.isinf(self._position):
            return math.inf
        return math.floor(self._position / self._chunk_seconds)


def _count_below(packets: np.ndarray, limit: float) -> int:
    return int(np.searchsorted(packets, limit, side="left"))


def _check_speed(speed: float) -> None:
    if not speed > 0:
        raise ValueError(f"FileSource: speed must be > 0 or MAX_SPEED; got {speed}")


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
