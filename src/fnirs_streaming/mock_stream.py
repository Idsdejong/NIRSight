"""Publish a synthetic LSL stream for transport testing only."""

from __future__ import annotations

import json
import math
import socket
import time

import numpy as np
from mne_lsl.lsl import StreamInfo, StreamOutlet, local_clock

from fnirs_streaming.markers import REST_TRIGGER, marker_stream_info
from fnirs_streaming.session_start import wait_for_start
from fnirs_streaming.stream_info import stream_summary

# EDIT THESE CONSTANTS
STREAM_NAME = "Aurora"  # match Aurora's name so Turbo-Satori finds it
STREAM_TYPE = "NIRS"  # Turbo-Satori filters on this — must be "NIRS"
N_CHANNELS = 8
SAMPLE_RATE_HZ = 10.0
DURATION_SECONDS: float | None = None  # None runs until Ctrl+C
# "enter": wait for Enter, after Turbo-Satori/monitor/recorder have connected (LSL
# keeps no history, so a later reader misses trigger 1); "consumers": start once
# every stream has a reader; "now": start at once.
START = "enter"
# Alternating rest (1) / task (2) triggers every interval, from t = 0; None sends none.
TRIGGER_INTERVAL_SECONDS: float | None = 20.0
MARKER_STREAM_NAME = f"{STREAM_NAME} Triggers"
TASK_TRIGGER = 2


def synthetic_sample(index: int, n_channels: int, sfreq: float) -> np.ndarray:
    """Create one deterministic, finite mock sample."""
    seconds = index / sfreq
    channel_phase = np.arange(n_channels, dtype=np.float32) * (math.pi / n_channels)
    return np.asarray(
        1.0 + 0.05 * np.sin(2.0 * math.pi * 0.2 * seconds + channel_phase),
        dtype=np.float32,
    )

def mock_trigger(index: int, sfreq: float, interval: float | None) -> int | None:
    """Return the trigger sent with sample ``index``: rest and task blocks alternate.

    Each block lasts ``interval`` seconds and starts with its trigger, rest first.
    """
    if interval is None:
        return None
    block_samples = max(round(interval * sfreq), 1)
    block, offset = divmod(index, block_samples)
    if offset:
        return None
    return REST_TRIGGER if block % 2 == 0 else TASK_TRIGGER


def main() -> int:
    if N_CHANNELS < 1:
        raise SystemExit("N_CHANNELS must be at least 1")
    if SAMPLE_RATE_HZ <= 0:
        raise SystemExit("SAMPLE_RATE_HZ must be greater than zero")
    if DURATION_SECONDS is not None and DURATION_SECONDS < 0:
        raise SystemExit("DURATION_SECONDS cannot be negative")

    info = StreamInfo(
        name=STREAM_NAME,
        stype=STREAM_TYPE,
        n_channels=N_CHANNELS,
        sfreq=SAMPLE_RATE_HZ,
        dtype="float32",
        source_id=f"{socket.gethostname()}-fnirs-streaming-mock-v1",
    )
    # Generate realistic S#_D# channel names so Turbo-Satori accepts the stream.
    # With N_CHANNELS channels, pair each source-detector combo at 760 nm and 850 nm.
    n_pairs = max(1, N_CHANNELS // 2)
    channel_names = []
    for pair in range(n_pairs):
        src = pair + 1
        det = 1
        channel_names.append(f"S{src}_D{det} 760")
        channel_names.append(f"S{src}_D{det} 850")
    channel_names = channel_names[:N_CHANNELS]  # trim to exact count
    info.set_channel_names(channel_names)
    info.set_channel_types("fnirs_cw_amplitude")
    info.set_channel_units("V")
    outlet = StreamOutlet(info, chunk_size=1, max_buffered=30)
    marker_outlet = None
    if TRIGGER_INTERVAL_SECONDS is not None:
        source_id = f"{socket.gethostname()}-fnirs-streaming-mock-markers-v1"
        marker_outlet = StreamOutlet(marker_stream_info(MARKER_STREAM_NAME, source_id))

    print(json.dumps(stream_summary(outlet.get_sinfo()), indent=2, sort_keys=True), flush=True)
    if marker_outlet is not None:
        print(
            f"Trigger stream '{MARKER_STREAM_NAME}': {REST_TRIGGER} (rest) and "
            f"{TASK_TRIGGER} (task) every {TRIGGER_INTERVAL_SECONDS:g} s",
            flush=True,
        )
    outlets = {"data": outlet}
    if marker_outlet is not None:
        outlets["triggers"] = marker_outlet
    try:
        wait_for_start(outlets, START)
    except KeyboardInterrupt:
        return 0
    print("Synthetic transport-test stream is active. Press Ctrl+C to stop.", flush=True)

    started = time.perf_counter()
    index = 0
    try:
        while DURATION_SECONDS is None or time.perf_counter() - started < DURATION_SECONDS:
            deadline = started + index / SAMPLE_RATE_HZ
            remaining = deadline - time.perf_counter()
            if remaining > 0:
                time.sleep(remaining)
            stamp = local_clock()
            outlet.push_sample(synthetic_sample(index, N_CHANNELS, SAMPLE_RATE_HZ), stamp)
            trigger = mock_trigger(index, SAMPLE_RATE_HZ, TRIGGER_INTERVAL_SECONDS)
            if trigger is not None and marker_outlet is not None:
                marker_outlet.push_sample(np.array([trigger], dtype=np.int32), stamp)
            index += 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
