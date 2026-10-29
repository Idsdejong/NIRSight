"""Replay a recorded fNIRS dataset as a live LSL stream.

From any consumer's perspective (Turbo-Satori, local Python scripts), the
stream is indistinguishable from Aurora's live output.  This lets the team
develop and test analysis pipelines without the hardware.
"""

from __future__ import annotations

import json
import socket
import time

import mne
import numpy as np
from mne_lsl.lsl import StreamInfo, StreamOutlet, local_clock
from scipy.io import loadmat

from fnirs_streaming.markers import load_triggers, marker_stream_info
from fnirs_streaming.session_start import wait_for_start
from fnirs_streaming.stream_info import stream_summary

# EDIT THESE CONSTANTS
# Any format MNE can read, or a Homer .nirs file.
INPUT_FILE = "data/NIRS-FingerTappingDataset_Published2025/S01/S01R2_TRIM.nirs"
STREAM_NAME = "Aurora"  # match Aurora's name so consumers need no change
STREAM_TYPE = "NIRS"  # must be "NIRS" for Turbo-Satori
# "enter": wait for Enter, after Turbo-Satori/monitor/recorder have connected (LSL
# keeps no history, so a later reader misses trigger 1); "consumers": start once
# every stream has a reader; "now": start at once.
START = "enter"
LOOP = True  # restart from beginning when file ends
SEND_TRIGGERS = True  # publish the file's triggers on a separate marker stream
MARKER_STREAM_NAME = f"{STREAM_NAME} Triggers"  # check Aurora's actual name in the lab
HEARTBEAT_INTERVAL_SECONDS = 30.0


def read_nirs(path: str) -> tuple[np.ndarray, list[str], float]:
    """Read a Homer ``.nirs`` file, which MNE cannot load.

    Returns the same tuple as :func:`load_fnirs_data`. Channels are named
    ``S<source>_D<detector> <wavelength>`` from ``SD.MeasList`` and ``SD.Lambda``.
    """
    contents = loadmat(path)
    probe = contents["SD"][0, 0]
    wavelengths = np.ravel(probe["Lambda"])
    channel_names = [
        f"S{source}_D{detector} {wavelengths[wavelength - 1]:g}"
        for source, detector, _, wavelength in probe["MeasList"].astype(int)
    ]
    data = np.asarray(contents["d"], dtype=np.float32)
    sfreq = 1.0 / float(np.median(np.diff(np.ravel(contents["t"]))))
    return data, channel_names, sfreq


def load_fnirs_data(path: str) -> tuple[np.ndarray, list[str], float]:
    """Load an fNIRS file and return ``(data, channel_names, sfreq)``.

    *data* has shape ``(n_samples, n_channels)`` in float32.
    Supports any format MNE can read (SNIRF, NIRX, etc.) and Homer ``.nirs`` files.
    """
    if path.lower().endswith(".nirs"):
        return read_nirs(path)
    raw = mne.io.read_raw(path, preload=True, verbose=False)
    data = raw.get_data().T.astype(np.float32)  # (n_samples, n_channels)
    channel_names = raw.ch_names
    sfreq = raw.info["sfreq"]
    return data, channel_names, sfreq


def triggers_by_sample(
    triggers: list[tuple[float, int]], sfreq: float, n_samples: int
) -> dict[int, list[int]]:
    """Map each trigger to the index of its nearest sample (sample *i* is at ``i / sfreq``)."""
    by_sample: dict[int, list[int]] = {}
    for onset, value in triggers:
        index = min(max(round(onset * sfreq), 0), n_samples - 1)
        by_sample.setdefault(index, []).append(value)
    return by_sample


def main() -> int:
    print(f"Loading {INPUT_FILE} ...", flush=True)
    data, channel_names, sfreq = load_fnirs_data(INPUT_FILE)
    n_samples, n_channels = data.shape
    triggers = load_triggers(INPUT_FILE) if SEND_TRIGGERS else []
    trigger_samples = triggers_by_sample(triggers, sfreq, n_samples)
    duration = n_samples / sfreq if sfreq > 0 else 0.0

    print(
        f"  {n_channels} channels, {n_samples} samples, "
        f"{sfreq} Hz, {duration:.1f}s",
        flush=True,
    )

    info = StreamInfo(
        name=STREAM_NAME,
        stype=STREAM_TYPE,
        n_channels=n_channels,
        sfreq=sfreq,
        dtype="float32",
        source_id=f"{socket.gethostname()}-fnirs-replay-v1",
    )
    info.set_channel_names(channel_names)
    info.set_channel_types("misc")
    info.set_channel_units("none")

    outlet = StreamOutlet(info, chunk_size=1, max_buffered=30)
    print(json.dumps(stream_summary(outlet.get_sinfo()), indent=2, sort_keys=True), flush=True)

    marker_outlet = None
    if triggers:
        source_id = f"{socket.gethostname()}-fnirs-replay-markers-v1"
        marker_outlet = StreamOutlet(marker_stream_info(MARKER_STREAM_NAME, source_id))
        values = sorted({value for _, value in triggers})
        print(
            f"Trigger stream '{MARKER_STREAM_NAME}': {len(triggers)} triggers per loop, "
            f"values {values}",
            flush=True,
        )
    outlets = {"data": outlet}
    if marker_outlet is not None:
        outlets["triggers"] = marker_outlet
    try:
        wait_for_start(outlets, START)
    except KeyboardInterrupt:
        return 0
    print(
        f"Replay stream is active (loop={'on' if LOOP else 'off'}). "
        "Press Ctrl+C to stop.",
        flush=True,
    )

    started = time.perf_counter()
    global_index = 0
    loop_count = 0
    last_heartbeat = started

    try:
        while True:
            loop_count += 1
            for file_index in range(n_samples):
                deadline = started + global_index / sfreq
                remaining = deadline - time.perf_counter()
                if remaining > 0:
                    time.sleep(remaining)

                # Data and its triggers share one timestamp, so they align exactly.
                stamp = local_clock()
                outlet.push_sample(data[file_index], stamp)
                for value in trigger_samples.get(file_index, ()):
                    marker_outlet.push_sample(np.array([value], dtype=np.int32), stamp)
                global_index += 1

                now = time.perf_counter()
                if now - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    elapsed = now - started
                    print(
                        f"  {global_index:>10} samples | "
                        f"{elapsed:>8.1f}s elapsed | loop {loop_count}",
                        flush=True,
                    )
                    last_heartbeat = now

            if not LOOP:
                break
    except KeyboardInterrupt:
        pass

    elapsed = time.perf_counter() - started
    print(
        f"\nStopped after {global_index} samples, "
        f"{elapsed:.1f}s, {loop_count} loop(s).",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
