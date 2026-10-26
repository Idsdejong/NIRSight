"""Passively monitor an LSL stream and report transport-level statistics."""

from __future__ import annotations

import json
import time

import numpy as np
from mne_lsl.lsl import StreamInlet

from fnirs_streaming.stream_info import select_stream, stream_summary

# EDIT THESE CONSTANTS
STREAM_NAME = None  # None discovers any single stream of STREAM_TYPE; e.g. "Aurora"
STREAM_TYPE = "NIRS"  # not None: a trigger (Markers) stream may run alongside
SOURCE_ID = None
CONNECTION_TIMEOUT_SECONDS = 5.0
MONITOR_DURATION_SECONDS = 10.0


def main() -> int:
    if MONITOR_DURATION_SECONDS <= 0:
        raise SystemExit("MONITOR_DURATION_SECONDS must be greater than zero")

    try:
        resolved = select_stream(STREAM_NAME, STREAM_TYPE, SOURCE_ID, CONNECTION_TIMEOUT_SECONDS)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    inlet = StreamInlet(
        resolved,
        max_buffered=max(30, int(MONITOR_DURATION_SECONDS) + 5),
    )
    inlet.open_stream(timeout=CONNECTION_TIMEOUT_SECONDS)
    info = inlet.get_sinfo(timeout=CONNECTION_TIMEOUT_SECONDS)
    print(json.dumps({"connected_to": stream_summary(info)}, indent=2, sort_keys=True))

    started = time.perf_counter()
    sample_count = 0
    first_timestamp = None
    previous_timestamp = None
    last_timestamp = None
    maximum_gap = 0.0
    gap_count = 0
    minima = None
    maxima = None

    try:
        while time.perf_counter() - started < MONITOR_DURATION_SECONDS:
            remaining = MONITOR_DURATION_SECONDS - (time.perf_counter() - started)
            samples, timestamps = inlet.pull_chunk(timeout=min(0.5, remaining), max_samples=4096)
            if len(timestamps) == 0:
                continue

            timestamps = np.asarray(timestamps, dtype=np.float64)
            if first_timestamp is None:
                first_timestamp = float(timestamps[0])

            if previous_timestamp is None:
                deltas = np.diff(timestamps)
            else:
                deltas = np.diff(np.concatenate(([previous_timestamp], timestamps)))
            if deltas.size:
                maximum_gap = max(maximum_gap, float(np.max(deltas)))
                if info.sfreq > 0:
                    gap_count += int(np.count_nonzero(deltas > 1.5 / info.sfreq))

            previous_timestamp = float(timestamps[-1])
            last_timestamp = previous_timestamp
            sample_count += len(timestamps)

            array = np.asarray(samples)
            if np.issubdtype(array.dtype, np.number):
                chunk_min = np.nanmin(array, axis=0)
                chunk_max = np.nanmax(array, axis=0)
                minima = chunk_min if minima is None else np.minimum(minima, chunk_min)
                maxima = chunk_max if maxima is None else np.maximum(maxima, chunk_max)
    except KeyboardInterrupt:
        pass
    finally:
        inlet.close_stream()

    elapsed = time.perf_counter() - started
    timestamp_span = (
        last_timestamp - first_timestamp
        if first_timestamp is not None and last_timestamp is not None
        else 0.0
    )
    observed_rate = (sample_count - 1) / timestamp_span if timestamp_span > 0 else None
    report = {
        "wall_time_seconds": elapsed,
        "samples_received": sample_count,
        "timestamp_span_seconds": timestamp_span,
        "observed_rate_hz": observed_rate,
        "maximum_timestamp_gap_seconds": maximum_gap,
        "gaps_over_1.5_sample_periods": gap_count if info.sfreq > 0 else None,
        "channel_minimum": minima.tolist() if minima is not None else None,
        "channel_maximum": maxima.tolist() if maxima is not None else None,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if sample_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
