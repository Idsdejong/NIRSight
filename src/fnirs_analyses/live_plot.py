"""Live-plot one raw channel of an LSL stream.

LSL serves every inlet independently, so this can run while Turbo-Satori reads
the same stream. Values are plotted exactly as received, without processing.
"""

from __future__ import annotations

import math
import signal
from collections.abc import Sequence

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation
from mne_lsl.lsl import StreamInfo, StreamInlet

from fnirs_streaming.stream_info import select_stream

# EDIT THESE CONSTANTS
STREAM_NAME = "Aurora"
STREAM_TYPE = "NIRS"
SOURCE_ID = None
CHANNEL = 0  # index or exact channel name, e.g. "S1_D1 760"
WINDOW_SECONDS = 60
REFRESH_MS = 250
CONNECTION_TIMEOUT_SECONDS = 5.0

_LINE_COLOR = "#2a78d6"
_GRID_COLOR = "#e1e0d9"


def resolve_channel(channel: int | str, channel_names: Sequence[str]) -> int:
    """Return the index of ``channel``, given as an index or an exact channel name.

    Raises ValueError listing the available channels if ``channel`` is not found.
    """
    if isinstance(channel, int):
        if 0 <= channel < len(channel_names):
            return channel
    elif channel in channel_names:
        return list(channel_names).index(channel)
    available = "\n".join(f"  {index}: {name}" for index, name in enumerate(channel_names))
    raise ValueError(f"Channel {channel!r} not found. Available channels:\n{available}")


def push_samples(
    buffer: np.ndarray,
    count: int,
    times: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, int]:
    """Append samples to a fixed-size window buffer, dropping the oldest when full.

    ``buffer`` has shape ``(capacity, 2)``; rows ``[:count]`` hold ``(time, value)``
    pairs, oldest first. Returns a new ``(buffer, count)``; the input is not modified.
    """
    capacity = len(buffer)
    chunk = np.column_stack((times, values))[-capacity:]
    keep = min(count, capacity - len(chunk))
    updated = np.full_like(buffer, np.nan)
    updated[:keep] = buffer[count - keep : count]
    updated[keep : keep + len(chunk)] = chunk
    return updated, keep + len(chunk)


class LivePlot:
    """A matplotlib figure showing the newest samples of one inlet channel."""

    def __init__(
        self,
        inlet: StreamInlet,
        info: StreamInfo,
        channel_index: int,
        channel_name: str,
        window_seconds: float,
    ) -> None:
        self.inlet = inlet
        self.channel_index = channel_index
        self.window_seconds = window_seconds
        self.buffer = np.full((math.ceil(window_seconds * info.sfreq), 2), np.nan)
        self.count = 0
        self.first_timestamp: float | None = None
        self._animation: FuncAnimation | None = None

        self.figure, self.axes = plt.subplots(figsize=(10, 4), layout="constrained")
        (self.line,) = self.axes.plot([], [], color=_LINE_COLOR, linewidth=1.5)
        self.axes.set_title(f"{info.name}  |  {channel_name}  |  {info.sfreq:g} Hz nominal")
        self.axes.set_xlabel("Seconds since first received sample")
        self.axes.set_ylabel("Raw value")
        self.axes.set_xlim(0, window_seconds)
        self.axes.grid(color=_GRID_COLOR, linewidth=0.75)
        self.axes.spines[["top", "right"]].set_visible(False)

    def update(self, _frame: object = None) -> None:
        """Pull the samples that have arrived, without blocking, and redraw."""
        samples, timestamps = self.inlet.pull_chunk(timeout=0.0, max_samples=4096)
        if len(timestamps) == 0:
            return
        if self.first_timestamp is None:
            self.first_timestamp = float(timestamps[0])

        self.buffer, self.count = push_samples(
            self.buffer,
            self.count,
            timestamps - self.first_timestamp,
            samples[:, self.channel_index],
        )
        window = self.buffer[: self.count]
        self.line.set_data(window[:, 0], window[:, 1])
        latest = window[-1, 0]
        self.axes.set_xlim(
            max(0.0, latest - self.window_seconds), max(self.window_seconds, latest)
        )
        self.axes.relim()
        self.axes.autoscale_view(scalex=False)

    def start(self, refresh_ms: int) -> None:
        """Call update() every ``refresh_ms`` while the GUI event loop runs."""
        # Keep a reference: matplotlib stops an animation that is garbage collected.
        self._animation = FuncAnimation(
            self.figure, self.update, interval=refresh_ms, cache_frame_data=False
        )


def main() -> int:
    if WINDOW_SECONDS <= 0:
        raise SystemExit("WINDOW_SECONDS must be greater than zero")
    if REFRESH_MS <= 0:
        raise SystemExit("REFRESH_MS must be greater than zero")

    try:
        resolved = select_stream(STREAM_NAME, STREAM_TYPE, SOURCE_ID, CONNECTION_TIMEOUT_SECONDS)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    inlet = StreamInlet(resolved)
    try:
        inlet.open_stream(timeout=CONNECTION_TIMEOUT_SECONDS)
        info = inlet.get_sinfo(timeout=CONNECTION_TIMEOUT_SECONDS)
        if info.sfreq <= 0:
            raise SystemExit("The stream has no nominal sample rate to size the window with")
        channel_names = info.get_channel_names() or [
            f"channel {index}" for index in range(info.n_channels)
        ]
        try:
            channel_index = resolve_channel(CHANNEL, channel_names)
        except ValueError as error:
            raise SystemExit(str(error)) from error

        plot = LivePlot(inlet, info, channel_index, channel_names[channel_index], WINDOW_SECONDS)
        plot.start(REFRESH_MS)
        # Tk swallows a KeyboardInterrupt raised inside a timer callback, so make
        # Ctrl+C close the window instead: both exits then reach the finally below.
        signal.signal(signal.SIGINT, lambda *_: plt.close(plot.figure))
        plt.show()
    except KeyboardInterrupt:
        pass  # Ctrl+C while still connecting
    finally:
        inlet.close_stream()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
