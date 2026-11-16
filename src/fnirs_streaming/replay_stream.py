"""Replay a recorded fNIRS file as an Aurora stand-in: its data stream, its Trigger In and its
trigger echo, so a rehearsal without the device takes the same steps as a recording.

    uv run python -m fnirs_streaming.replay_stream [file]

It starts at once and loops. What it copies from the Aurora 2025.2.6 manual:

* **The data stream** (section 8.1.1, Figure 8.2), named ``Aurora``, type ``NIRS``: a frame
  counter, then ``n`` columns of raw signal at the lower wavelength, the same ``n`` pairs at the
  higher, then ``n`` HbO and ``n`` HbR columns, grouped per block. The time stamp of frame ``k``
  is the first frame's plus ``k / sfreq``.
* **Trigger In** (sections 5.2.3.3 and 5.6.1): it reads the stream named exactly ``TRIGGER_IN``
  (Aurora's default ``Trigger``) and stamps each trigger to the nearest frame. A value that is not
  an integer 0–255 becomes ``FALLBACK_TRIGGER``.
* **The trigger echo** (section 5.6.1): every trigger it gets goes out again on
  ``NIRStarTriggers``, two columns: seconds since the start and the value.

What is not Aurora's:

* HbO and HbR are zeros: the program reads only the raw columns.
* The column labels (``LABEL``, ``FRAME_LABEL``) are a guess from the XDF NIRS metadata's example
  (``S23-D06:750``), and so is the counter starting at 0. The real ones are what
  ``inspect_streams.py`` shows in the lab (``docs/development/lab-environment.md``); set them
  here when they differ.
* No ``NIRS-Meta-Data`` XML (optode positions, subject, serial number).
* Aurora writes its triggers into its own recording; this writes them to
  ``recordings/aurora_simulator_<UTC>_triggers.tsv`` on Ctrl+C, for the pilot's check that the
  program's marker times agree with the recorder's to within a frame.

``LAYOUT = "file"`` streams the file's channels as they are, without the extra columns.
``SEND_TRIGGERS`` also streams the file's own triggers, on ``MARKER_STREAM_NAME``.
"""

from __future__ import annotations

import csv
import json
import math
import socket
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import mne
import numpy as np
from mne_lsl.lsl import StreamInfo, StreamInlet, StreamOutlet, local_clock, resolve_streams
from scipy.io import loadmat

from fnirs_streaming.markers import load_triggers, marker_stream_info
from fnirs_streaming.session_start import wait_for_start
from fnirs_streaming.stream_info import stream_summary
from fnirs_streaming.validate_aurora import parse_nirs_channel

# EDIT THESE CONSTANTS
# Any format MNE can read, or a Homer .nirs file; the first argument overrides it.
INPUT_FILE = "data/bids/sport2/sub-Sub1/nirs/sub-Sub1_task-Motor_run-01_nirs.snirf"
STREAM_NAME = "Aurora"  # Aurora's default data stream name
STREAM_TYPE = "NIRS"  # must be "NIRS" for Turbo-Satori
LAYOUT = "aurora"  # "aurora": frame counter, raw blocks, HbO, HbR; "file": the file's channels
FRAME_LABEL = "Frame Counter"  # a guess; set to what inspect_streams.py shows
LABEL = "S{source}-D{detector}:{measure}"  # measure: 760, 850, HbO, HbR; a guess as well
TRIGGER_IN = "Trigger"  # Aurora's Trigger In name; the exact name, as in Aurora
FALLBACK_TRIGGER = 12  # what Aurora records for a value that isn't an integer 0–255
TRIGGER_ECHO = "NIRStarTriggers"  # Aurora's outgoing trigger stream
OUTPUT_DIR = "recordings"  # where the trigger file goes
# "now": start at once; "enter": wait for Enter; "consumers": start once every stream has a
# reader (LSL keeps no history, so a reader that connects later misses what came before).
START = "now"
LOOP = True  # restart from the beginning when the file ends
SEND_TRIGGERS = False  # also publish the file's own triggers on a separate marker stream
MARKER_STREAM_NAME = f"{STREAM_NAME} Triggers"
HEARTBEAT_INTERVAL_SECONDS = 30.0
RETRY_SECONDS = 1.0  # how long one search for the Trigger In stream lasts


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


def aurora_layout(names: list[str]) -> tuple[np.ndarray, list[str]]:
    """Return the file's columns in Aurora's order and the stream's labels.

    The columns are every pair at the lower wavelength, then the same pairs at the higher one.
    The labels are ``FRAME_LABEL``, those columns', then each pair's HbO and HbR. Raise
    ``ValueError`` when a name is not ``S#_D# <nm>`` or a pair lacks a wavelength.
    """
    position: dict[tuple[int, int], dict[float, int]] = {}
    for column, name in enumerate(names):
        parsed = parse_nirs_channel(name)
        if parsed is None or "wavelength" not in parsed:
            raise ValueError(f"Channel {name!r} is not S#_D# <nm>; use LAYOUT = 'file'")
        pair = (parsed["source"], parsed["detector"])
        position.setdefault(pair, {})[parsed["wavelength"]] = column
    wavelengths = sorted({nm for found in position.values() for nm in found})
    if len(wavelengths) != 2:
        raise ValueError(f"Aurora's layout needs two wavelengths, not {wavelengths}")
    for (source, detector), found in position.items():
        missing = [nm for nm in wavelengths if nm not in found]
        if missing:
            raise ValueError(f"Pair S{source}_D{detector} has no {missing[0]:g} nm channel")
    pairs = list(position)
    order = np.array([position[pair][nm] for nm in wavelengths for pair in pairs], dtype=np.intp)
    measures = [f"{nm:g}" for nm in wavelengths] + ["HbO", "HbR"]
    labels = [FRAME_LABEL] + [
        LABEL.format(source=source, detector=detector, measure=measure)
        for measure in measures
        for source, detector in pairs
    ]
    return order, labels


def aurora_sample(frame: int, row: np.ndarray, order: np.ndarray) -> np.ndarray:
    """Return one frame of Aurora's stream: the counter, the raw blocks, zeros for HbO and HbR."""
    return np.concatenate(([frame], row[order], np.zeros(len(order)))).astype(np.float32)


def trigger_value(raw: object) -> int:
    """Return the value Aurora records for ``raw``: itself when an integer 0–255, else
    ``FALLBACK_TRIGGER``."""
    try:
        number = float(raw)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return FALLBACK_TRIGGER
    if math.isfinite(number) and number.is_integer() and 0 <= number <= 255:
        return int(number)
    return FALLBACK_TRIGGER


def trigger_frame(stamp: float, start: float, sfreq: float) -> int:
    """Return the index of the frame nearest ``stamp`` (frame 0 is at ``start``)."""
    return max(round((stamp - start) * sfreq), 0)


@dataclass(frozen=True, slots=True)
class Received:
    """A trigger read on Trigger In: the frame it was stamped to, that frame's time in seconds
    since the start and its LSL time, the trigger's own LSL time, and the value recorded."""

    frame: int
    seconds: float
    frame_time: float
    sent_time: float
    value: int


class TriggerIn:
    """Reads the ``TRIGGER_IN`` stream on a thread, once it is found; echoes and keeps what it
    reads. The inlet recovers by itself when the sender restarts with the same source id."""

    def __init__(self, start: float, sfreq: float, echo: StreamOutlet) -> None:
        self.start, self.sfreq, self.echo = start, sfreq, echo
        self.received: list[Received] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def begin(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2 * RETRY_SECONDS)

    def _run(self) -> None:
        print(f"Trigger In: looking for a stream named {TRIGGER_IN!r} ...", flush=True)
        inlet = None
        while inlet is None and not self._stop.is_set():
            found = resolve_streams(timeout=RETRY_SECONDS, name=TRIGGER_IN)
            if found:
                inlet = StreamInlet(found[0], processing_flags=("clocksync",))
                inlet.open_stream(timeout=5.0)
                print(f"Trigger In: reading {TRIGGER_IN!r} from {found[0].hostname}", flush=True)
        while not self._stop.is_set():
            samples, stamps = inlet.pull_chunk(timeout=0.1)
            for sample, stamp in zip(samples, stamps):
                self._receive(sample[0], float(stamp))
        if inlet is not None:
            inlet.close_stream()

    def _receive(self, raw: object, stamp: float) -> None:
        frame = trigger_frame(stamp, self.start, self.sfreq)
        seconds = frame / self.sfreq
        value = trigger_value(raw)
        self.received.append(Received(frame, seconds, self.start + seconds, stamp, value))
        self.echo.push_sample(np.array([seconds, value], dtype=np.float64), self.start + seconds)
        print(f"  trigger {value} at frame {frame} ({seconds:.1f} s)", flush=True)


def write_triggers(received: list[Received], folder: Path, started: datetime) -> Path:
    """Write the triggers read to ``aurora_simulator_<UTC>_triggers.tsv`` in ``folder``."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"aurora_simulator_{started:%Y%m%dT%H%M%SZ}_triggers.tsv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerow(("frame", "seconds", "frame_lsl_time", "sent_lsl_time", "value"))
        for row in received:
            writer.writerow(
                (
                    row.frame,
                    f"{row.seconds:.3f}",
                    f"{row.frame_time:.6f}",
                    f"{row.sent_time:.6f}",
                    row.value,
                )
            )
    return path


def main() -> int:
    input_file = sys.argv[1] if len(sys.argv) > 1 else INPUT_FILE
    print(f"Loading {input_file} ...", flush=True)
    data, channel_names, sfreq = load_fnirs_data(input_file)
    n_samples, n_channels = data.shape
    triggers = load_triggers(input_file) if SEND_TRIGGERS else []
    trigger_samples = triggers_by_sample(triggers, sfreq, n_samples)
    print(
        f"  {n_channels} channels, {n_samples} samples, {sfreq:g} Hz, {n_samples / sfreq:.1f} s",
        flush=True,
    )

    if LAYOUT == "aurora":
        order, labels = aurora_layout(channel_names)
    elif LAYOUT == "file":
        order, labels = None, list(channel_names)
    else:
        raise SystemExit(f"LAYOUT must be 'aurora' or 'file', not {LAYOUT!r}")
    host = socket.gethostname()
    info = StreamInfo(STREAM_NAME, STREAM_TYPE, len(labels), sfreq, "float32", f"{host}-aurora-sim")
    info.set_channel_names(labels)
    info.set_channel_types("misc")
    info.set_channel_units("none")
    outlet = StreamOutlet(info, chunk_size=1, max_buffered=30)
    print(json.dumps(stream_summary(outlet.get_sinfo()), indent=2, sort_keys=True), flush=True)
    echo = StreamOutlet(
        StreamInfo(TRIGGER_ECHO, "Markers", 2, 0.0, "float64", f"{host}-aurora-sim-echo")
    )

    marker_outlet = None
    if triggers:
        marker_outlet = StreamOutlet(
            marker_stream_info(MARKER_STREAM_NAME, f"{host}-aurora-sim-markers")
        )
        values = sorted({value for _, value in triggers})
        print(
            f"File triggers on {MARKER_STREAM_NAME!r}: {len(triggers)} per loop, values {values}",
            flush=True,
        )
    outlets = {"data": outlet} | ({"triggers": marker_outlet} if marker_outlet else {})
    try:
        wait_for_start(outlets, START)
    except KeyboardInterrupt:
        return 0

    started_at = datetime.now(UTC)
    started = time.perf_counter()
    start_stamp = local_clock()
    trigger_in = TriggerIn(start_stamp, sfreq, echo)
    trigger_in.begin()
    print(
        f"Streaming {STREAM_NAME!r}, {len(labels)} columns (layout {LAYOUT}, "
        f"loop {'on' if LOOP else 'off'}). Press Ctrl+C to stop.",
        flush=True,
    )

    frame = 0
    loops = 0
    last_heartbeat = started
    try:
        while True:
            loops += 1
            for file_index in range(n_samples):
                remaining = started + frame / sfreq - time.perf_counter()
                if remaining > 0:
                    time.sleep(remaining)
                stamp = start_stamp + frame / sfreq
                row = data[file_index]
                sample = row if order is None else aurora_sample(frame, row, order)
                outlet.push_sample(sample, stamp)
                for value in trigger_samples.get(file_index, ()):
                    marker_outlet.push_sample(np.array([value], dtype=np.int32), stamp)
                frame += 1
                now = time.perf_counter()
                if now - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    print(
                        f"  {frame:>10} frames | {now - started:>8.1f} s | loop {loops} | "
                        f"{len(trigger_in.received)} triggers in",
                        flush=True,
                    )
                    last_heartbeat = now
            if not LOOP:
                break
    except KeyboardInterrupt:
        pass

    trigger_in.stop()
    print(f"\nStopped after {frame} frames, {time.perf_counter() - started:.1f} s.", flush=True)
    path = write_triggers(trigger_in.received, Path(OUTPUT_DIR), started_at)
    print(f"{len(trigger_in.received)} triggers read on Trigger In, written to {path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
