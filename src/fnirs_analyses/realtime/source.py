"""Where live samples come from: the StreamSource protocol and its LSL implementation."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from mne_lsl.lsl import StreamInfo, StreamInlet

from fnirs_streaming.stream_info import select_stream


class StreamSource(Protocol):
    name: str
    stream_type: str
    sfreq: float
    channel_names: list[str]

    def poll(self) -> tuple[np.ndarray, np.ndarray]:
        """Return the samples that arrived since the last call, without blocking.

        Returns ``(times, values)`` with shapes ``(n,)`` and ``(n, len(channel_names))``.
        """
        ...

    def close(self) -> None: ...


class LslSource:
    """A :class:`StreamSource` reading one LSL stream through its own inlet.

    LSL serves every inlet independently, so this runs alongside Turbo-Satori.
    """

    def __init__(self, inlet: StreamInlet, info: StreamInfo) -> None:
        self._inlet = inlet
        self._n_channels = info.n_channels
        self.name = info.name
        self.stream_type = info.stype
        self.sfreq = info.sfreq
        self.channel_names = info.get_channel_names() or [
            f"channel {index}" for index in range(info.n_channels)
        ]

    @classmethod
    def connect(
        cls,
        name: str | None,
        stype: str | None,
        source_id: str | None,
        timeout: float,
    ) -> LslSource:
        """Resolve exactly one matching stream and open an inlet on it (blocks)."""
        inlet = StreamInlet(select_stream(name, stype, source_id, timeout))
        try:
            inlet.open_stream(timeout=timeout)
            info = inlet.get_sinfo(timeout=timeout)
        except BaseException:
            inlet.close_stream()
            raise
        return cls(inlet, info)

    def poll(self) -> tuple[np.ndarray, np.ndarray]:
        samples, timestamps = self._inlet.pull_chunk(timeout=0.0, max_samples=4096)
        times = np.asarray(timestamps, dtype=np.float64)
        values = np.asarray(samples, dtype=np.float64).reshape(len(times), self._n_channels)
        return times, values

    def close(self) -> None:
        self._inlet.close_stream()
