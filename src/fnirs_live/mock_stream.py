"""Publish a synthetic LSL stream for transport testing only."""

from __future__ import annotations

import argparse
import json
import math
import socket
import time

import numpy as np
from mne_lsl.lsl import StreamInfo, StreamOutlet

from fnirs_live.stream_info import stream_summary


def synthetic_sample(index: int, n_channels: int, sfreq: float) -> np.ndarray:
    """Create one deterministic, finite mock sample."""
    seconds = index / sfreq
    channel_phase = np.arange(n_channels, dtype=np.float32) * (math.pi / n_channels)
    return np.asarray(
        1.0 + 0.05 * np.sin(2.0 * math.pi * 0.2 * seconds + channel_phase),
        dtype=np.float32,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="fnirs-live-mock")
    parser.add_argument("--channels", type=int, default=8)
    parser.add_argument("--rate", type=float, default=10.0, help="Sampling rate in Hz")
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="Run time in seconds; zero means until Ctrl+C",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.channels < 1:
        raise SystemExit("--channels must be at least 1")
    if args.rate <= 0:
        raise SystemExit("--rate must be greater than zero")
    if args.duration < 0:
        raise SystemExit("--duration cannot be negative")

    info = StreamInfo(
        name=args.name,
        stype="NIRS-mock",
        n_channels=args.channels,
        sfreq=args.rate,
        dtype="float32",
        source_id=f"{socket.gethostname()}-fnirs-live-mock-v1",
    )
    info.set_channel_names([f"mock-{index + 1:02d}" for index in range(args.channels)])
    info.set_channel_types("misc")
    info.set_channel_units("none")
    outlet = StreamOutlet(info, chunk_size=1, max_buffered=30)

    print(json.dumps(stream_summary(outlet.get_sinfo()), indent=2, sort_keys=True), flush=True)
    print("Synthetic transport-test stream is active. Press Ctrl+C to stop.", flush=True)

    started = time.perf_counter()
    index = 0
    try:
        while args.duration == 0 or time.perf_counter() - started < args.duration:
            deadline = started + index / args.rate
            remaining = deadline - time.perf_counter()
            if remaining > 0:
                time.sleep(remaining)
            outlet.push_sample(synthetic_sample(index, args.channels, args.rate))
            index += 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
