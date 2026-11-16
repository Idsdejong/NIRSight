"""LSL discovery and non-blocking input. Only this source layer imports mne-lsl.

Names and markers come from the sender. One rule picks the columns: when a stream mixes raw
wavelength channels with others (Aurora's frame counter, HbO and HbR), only the raw ones are
read (``raw_channels``). Inlets can be supplied directly to ``LslSource`` for tests without a
network.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from threading import Lock
from typing import Any

import numpy as np
from mne_lsl.lsl import StreamInlet, resolve_streams

from fnirs_analyses.core.channels import ChannelInfo, describe_channels, parse_pair
from fnirs_analyses.sources.base import Chunk, SourceInfo

CLOCK_FLAGS = ("clocksync",)
CLOCK_REFRESH_SECONDS = 5.0
PULL_SAMPLES = 1024
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LslStream:
    """A discovered stream, with enough identity to resolve it again."""

    name: str
    stype: str
    source_id: str
    hostname: str
    n_channels: int
    sfreq: float

    @property
    def irregular(self) -> bool:
        """Return whether the stream has no regular sample rate."""
        return self.sfreq == 0


def discover(timeout_seconds: float = 1.0) -> tuple[LslStream, ...]:
    """Return network streams, regular first, then by name and host."""
    streams = (
        LslStream(s.name, s.stype, s.source_id, s.hostname, s.n_channels, s.sfreq)
        for s in resolve_streams(timeout=timeout_seconds)
    )
    return tuple(sorted(streams, key=lambda s: (s.irregular, s.name, s.hostname, s.source_id)))


def same_host_markers(data: LslStream, streams: Sequence[LslStream]) -> LslStream | None:
    """Return an irregular single-channel same-host stream, preferring type Markers, then name.

    A stream of more channels (Aurora's two-column trigger echo) is never chosen: every one of
    its markers would be dropped."""
    candidates = [
        s for s in streams if s.irregular and s.hostname == data.hostname and s.n_channels == 1
    ]
    return min(
        candidates, key=lambda s: (s.stype.lower() != "markers", s.name, s.source_id), default=None
    )


def marker_values(
    samples: Sequence[Sequence[object]] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return a kept mask (n,) and the kept values (k,) as str, for single-channel markers.

    Text is kept as sent, without surrounding space; empty text is dropped. A number that is
    whole is written without a decimal part (``"3"``, not ``"3.0"``), any other finite number as
    Python's ``repr`` of the float.
    """
    kept = np.zeros(len(samples), dtype=bool)
    values = []
    for index, sample in enumerate(samples):
        if len(sample) != 1:
            continue
        value = _marker_text(sample[0])
        if value:
            kept[index] = True
            values.append(value)
    return kept, np.asarray(values, dtype=np.str_)


def _marker_text(item: object) -> str:
    if isinstance(item, bytes):
        item = item.decode("utf-8", errors="replace")
    if isinstance(item, str):
        return item.strip()
    try:
        number = float(item)
    except TypeError, ValueError:
        return ""
    if not math.isfinite(number):
        return ""
    return str(int(number)) if number.is_integer() else repr(number)


def raw_channels(names: Sequence[str]) -> tuple[tuple[ChannelInfo, ...], tuple[int, ...] | None]:
    """Return the channels a stream's columns give, and which columns they are (None: all).

    When some columns but not all are raw wavelength channels (a pair and a wavelength, such as
    ``S1-D1:760``), only those are kept, renamed ``S1_D1 760``: Aurora's stream adds a frame
    counter, HbO and HbR to the raw ones. Otherwise every column is kept as named.
    """
    channels = describe_channels(names)
    raw = [c for c in channels if parse_pair(c.pair) is not None and c.wavelength_nm is not None]
    if not raw or len(raw) == len(channels):
        return channels, None
    kept = describe_channels([f"{c.pair} {c.measure}" for c in raw])
    return kept, tuple(c.index for c in raw)


def _inlet(stream: LslStream, timeout: float) -> Any:
    found = resolve_streams(
        timeout=timeout,
        minimum=1,
        **({"source_id": stream.source_id} if stream.source_id else {"name": stream.name}),
    )
    found = [s for s in found if s.name == stream.name and s.hostname == stream.hostname]
    if len(found) != 1:
        raise ConnectionError(
            f"Cannot find LSL stream {stream.name} on host {stream.hostname}; "
            "discover streams again"
        )
    inlet = StreamInlet(found[0], processing_flags=CLOCK_FLAGS)
    try:
        inlet.open_stream(timeout=timeout)
    except Exception:
        inlet.close_stream()
        raise
    return inlet


class LslSource:
    """A never-exhausted Source. Polling and clock-offset refresh belong to the reader thread."""

    def __init__(
        self,
        info: SourceInfo,
        inlet: Any,
        markers: Any = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        columns: Sequence[int] | None = None,
    ) -> None:
        """``columns``: the stream columns ``info.channels`` describe, in order; None for all."""
        self.info = info
        self._inlet = inlet
        self._markers = markers
        self._columns = None if columns is None else np.asarray(columns, dtype=np.intp)
        self._clock = clock
        self._last_time = -math.inf
        self._offset: float | None = None
        self._refresh = -math.inf
        self._lock = Lock()

    @classmethod
    def open(
        cls,
        stream: LslStream,
        markers: LslStream | None,
        *,
        timeout_seconds: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> LslSource:
        """Open resolved streams with clocksync only; refuse irregular or textual data."""
        if not stream.sfreq > 0:
            raise ValueError("The data stream has an irregular rate; pick a regular data stream")
        inlet = _inlet(stream, timeout_seconds)
        marker_inlet = None
        try:
            if inlet.dtype == "string":
                raise ValueError("The data stream contains text; pick a numeric data stream")
            metadata = inlet.get_sinfo(timeout=timeout_seconds)
            names = metadata.get_channel_names() or []
            names = [
                names[k] if k < len(names) and names[k] else f"channel {k + 1}"
                for k in range(stream.n_channels)
            ]
            channels, columns = raw_channels(names)
            if markers is not None:
                marker_inlet = _inlet(markers, timeout_seconds)
            info = SourceInfo(
                stream.name,
                "lsl",
                channels,
                stream.sfreq,
                None,
                None if markers is None else markers.name,
                None,
                ignored_columns=0 if columns is None else len(names) - len(columns),
            )
            return cls(info, inlet, marker_inlet, clock=clock, columns=columns)
        except Exception:
            inlet.close_stream()
            if marker_inlet is not None:
                marker_inlet.close_stream()
            raise

    @property
    def exhausted(self) -> bool:
        """Return False; a live stream has no end."""
        return False

    @property
    def clock_offset_seconds(self) -> float | None:
        """Return the last data inlet clock correction, safely across threads."""
        with self._lock:
            return self._offset

    def poll(self) -> Chunk:
        """Drain available pulls as float64 copies; drop non-increasing sample times."""
        times, values = self._pull_data()
        marker_times, markers = self._pull_markers()
        self._refresh_offset()
        return Chunk(times, values, marker_times, markers)

    def close(self) -> None:
        """Close both inlets."""
        self._inlet.close_stream()
        if self._markers is not None:
            self._markers.close_stream()

    def _pull_data(self) -> tuple[np.ndarray, np.ndarray]:
        times, values = [], []
        while True:
            data, stamps = self._inlet.pull_chunk(timeout=0.0, max_samples=PULL_SAMPLES)
            stamps = np.array(stamps, dtype=np.float64, copy=True)
            if len(stamps):
                previous = np.maximum.accumulate(
                    np.r_[self._last_time, np.where(np.isfinite(stamps), stamps, -math.inf)]
                )[:-1]
                kept = np.isfinite(stamps) & (stamps > previous)
                if not np.all(kept):
                    logger.warning(
                        "Dropped %d non-increasing or invalid LSL sample times",
                        np.count_nonzero(~kept),
                    )
                if np.any(kept):
                    times.append(stamps[kept])
                    pulled = np.array(data, dtype=np.float64, copy=True)[kept]
                    values.append(pulled if self._columns is None else pulled[:, self._columns])
                    self._last_time = float(stamps[kept][-1])
            if len(stamps) < PULL_SAMPLES:
                break
        if not times:
            return np.empty(0), np.empty((0, len(self.info.channels)))
        return np.concatenate(times), np.concatenate(values)

    def _pull_markers(self) -> tuple[np.ndarray, np.ndarray]:
        times, values = [], []
        if self._markers is not None:
            while True:
                data, stamps = self._markers.pull_chunk(timeout=0.0, max_samples=PULL_SAMPLES)
                kept, parsed = marker_values(data)
                if not np.all(kept):
                    logger.warning(
                        "Dropped %d LSL markers: expected one non-empty value",
                        np.count_nonzero(~kept),
                    )
                times.append(np.array(stamps, dtype=np.float64, copy=True)[kept])
                values.append(parsed)
                if len(stamps) < PULL_SAMPLES:
                    break
        return (
            np.concatenate(times) if times else np.empty(0),
            np.concatenate(values) if values else np.empty(0, dtype=np.str_),
        )

    def _refresh_offset(self) -> None:
        now = self._clock()
        if now - self._refresh < CLOCK_REFRESH_SECONDS:
            return
        self._refresh = now
        try:
            offset = self._inlet.time_correction(timeout=0.0)
        except TimeoutError:
            return
        with self._lock:
            self._offset = float(offset)
