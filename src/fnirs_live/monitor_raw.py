"""Passively monitor an LSL stream and report transport-level statistics."""

from __future__ import annotations

import argparse
import json
import time

import numpy as np
from mne_lsl.lsl import StreamInlet, resolve_streams

from fnirs_live.stream_info import stream_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", help="Exact LSL stream name")
    parser.add_argument("--type", dest="stype", help="Exact LSL stream type")
    parser.add_argument("--source-id", help="Exact LSL source ID")
    parser.add_argument("--timeout", type=float, default=5.0, help="Connection timeout in seconds")
    parser.add_argument("--duration", type=float, default=10.0, help="Monitoring time in seconds")
    return parser


def _select_stream(args: argparse.Namespace):
    streams = resolve_streams(
        timeout=args.timeout,
        name=args.name,
        stype=args.stype,
        source_id=args.source_id,
    )
    if not streams:
        raise RuntimeError("No matching LSL stream was found")
    if len(streams) > 1:
        candidates = [stream_summary(info, include_channels=False) for info in streams]
        raise RuntimeError(
            "More than one stream matched; select one with --name, --type, or --source-id:\n"
            + json.dumps(candidates, indent=2, sort_keys=True)
        )
    return streams[0]


def main() -> int:
    args = build_parser().parse_args()
    if args.duration <= 0:
        raise SystemExit("--duration must be greater than zero")

    try:
        resolved = _select_stream(args)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    inlet = StreamInlet(resolved, max_buffered=max(30, int(args.duration) + 5))
    inlet.open_stream(timeout=args.timeout)
    info = inlet.get_sinfo(timeout=args.timeout)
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
        while time.perf_counter() - started < args.duration:
            remaining = args.duration - (time.perf_counter() - started)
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
