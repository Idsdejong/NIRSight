"""Where live samples come from: the StreamSource protocol and its LSL implementation."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from mne_lsl.lsl import StreamInfo, StreamInlet

from fnirs_streaming.markers import find_marker_stream
from fnirs_streaming.stream_info import select_stream


class StreamSource(Protocol):
    name: str
    stream_type: str
    sfreq: float
    channel_names: list[str]
    marker_stream: str | None
    """Name of the trigger stream read next to the data, or None without one."""

    def poll(self) -> tuple[np.ndarray, np.ndarray]:
        """Return the samples that arrived since the last call, without blocking.

        Returns ``(times, values)`` with shapes ``(n,)`` and ``(n, len(channel_names))``.
        """
        ...

    def poll_markers(self) -> tuple[np.ndarray, np.ndarray]:
        """Return the triggers that arrived since the last call as ``(times, values)``.

        Times are on the same clock as :meth:`poll`; values are integers.
        """
        ...

    def close(self) -> None: ...


def _trigger_value(sample: object) -> int | None:
    """Read a marker sample as an integer trigger (numeric or numeric-string streams)."""
    try:
        return int(float(sample))
    except (TypeError, ValueError):
        return None


class LslSource:
    """A :class:`StreamSource` reading one LSL stream, and its trigger stream if any.

    LSL serves every inlet independently, so this runs alongside Turbo-Satori.
    """

    def __init__(
        self, inlet: StreamInlet, info: StreamInfo, marker_inlet: StreamInlet | None = None
    ) -> None:
        self._inlet = inlet
        self._marker_inlet = marker_inlet
        self._n_channels = info.n_channels
        self.name = info.name
        self.stream_type = info.stype
        self.sfreq = info.sfreq
        self.channel_names = info.get_channel_names() or [
            f"channel {index}" for index in range(info.n_channels)
        ]
        self.marker_stream = None if marker_inlet is None else marker_inlet.get_sinfo().name

    @classmethod
    def connect(
        cls,
        name: str | None,
        stype: str | None,
        source_id: str | None,
        timeout: float,
        marker_name: str | None = None,
        marker_type: str | None = "Markers",
        marker_timeout: float = 2.0,
    ) -> LslSource:
        """Resolve exactly one matching stream and open an inlet on it (blocks).

        Also opens the trigger stream on the same host, if one matches
        ``marker_name``/``marker_type``; ``marker_type=None`` skips triggers.
        """
        inlet = StreamInlet(select_stream(name, stype, source_id, timeout))
        marker_inlet = None
        try:
            inlet.open_stream(timeout=timeout)
            info = inlet.get_sinfo(timeout=timeout)
            if marker_type is not None:
                found = find_marker_stream(marker_name, marker_type, info.hostname, marker_timeout)
                if found is not None:
                    marker_inlet = StreamInlet(found)
                    marker_inlet.open_stream(timeout=timeout)
        except BaseException:
            inlet.close_stream()
            if marker_inlet is not None:
                marker_inlet.close_stream()
            raise
        return cls(inlet, info, marker_inlet)

    def poll(self) -> tuple[np.ndarray, np.ndarray]:
        samples, timestamps = self._inlet.pull_chunk(timeout=0.0, max_samples=4096)
        times = np.array(timestamps, dtype=np.float64)  # copy: mne-lsl reuses its buffer
        values = np.asarray(samples, dtype=np.float64).reshape(len(times), self._n_channels)
        return times, values

    def poll_markers(self) -> tuple[np.ndarray, np.ndarray]:
        if self._marker_inlet is None:
            return np.empty(0), np.empty(0, dtype=np.int64)
        samples, timestamps = self._marker_inlet.pull_chunk(timeout=0.0)
        triggers = [
            (float(time), value)
            for time, sample in zip(timestamps, samples, strict=True)
            if (value := _trigger_value(sample[0])) is not None
        ]
        times = np.array([time for time, _ in triggers], dtype=np.float64)
        return times, np.array([value for _, value in triggers], dtype=np.int64)

    def close(self) -> None:
        self._inlet.close_stream()
        if self._marker_inlet is not None:
            self._marker_inlet.close_stream()
