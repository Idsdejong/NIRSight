"""Stream LSL data to disk in SNIRF format for long recording sessions."""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path

import h5py
import numpy as np
from mne_lsl.lsl import StreamInlet, resolve_streams

from fnirs_streaming.stream_info import stream_summary

# EDIT THESE CONSTANTS
STREAM_NAME = None  # None discovers any single stream
STREAM_TYPE = None
SOURCE_ID = None
CONNECTION_TIMEOUT_SECONDS = 5.0
RECORD_DURATION_SECONDS: float | None = None  # None = until Ctrl+C
OUTPUT_DIR = "recordings"  # already in .gitignore
HEARTBEAT_INTERVAL_SECONDS = 10.0

# HDF5 chunk size (rows) for resizable datasets.
_CHUNK_ROWS = 1024

# Pattern: S<source>_D<detector> <wavelength>
_NIRS_CHANNEL_RE = re.compile(
    r"^S(\d+)_D(\d+)\s+(\d+(?:\.\d+)?)$", re.IGNORECASE
)


def parse_snirf_channels(
    channel_names: list[str],
) -> tuple[list[dict[str, int | float]], list[float]]:
    """Parse ``S#_D# <wavelength>`` channel names into SNIRF measurement entries.

    Returns ``(measurements, wavelengths)`` where *measurements* is a list of
    dicts with ``source_index``, ``detector_index``, and ``wavelength_index``
    (all 1-based as SNIRF requires), and *wavelengths* is the sorted list of
    unique wavelengths found.
    """
    raw_entries: list[tuple[int, int, float]] = []
    wavelength_set: set[float] = set()

    for name in channel_names:
        match = _NIRS_CHANNEL_RE.match(name.strip())
        if match:
            src = int(match.group(1))
            det = int(match.group(2))
            wl = float(match.group(3))
            raw_entries.append((src, det, wl))
            wavelength_set.add(wl)
        else:
            # Non-matching channels get placeholder indices.
            raw_entries.append((0, 0, 0.0))

    wavelengths = sorted(wavelength_set)
    wl_index_map = {wl: idx + 1 for idx, wl in enumerate(wavelengths)}

    measurements = []
    for src, det, wl in raw_entries:
        measurements.append({
            "source_index": src,
            "detector_index": det,
            "wavelength_index": wl_index_map.get(wl, 0),
        })

    return measurements, wavelengths


def _select_stream():
    """Resolve exactly one matching LSL stream or raise."""
    streams = resolve_streams(
        timeout=CONNECTION_TIMEOUT_SECONDS,
        name=STREAM_NAME,
        stype=STREAM_TYPE,
        source_id=SOURCE_ID,
    )
    if not streams:
        raise RuntimeError("No matching LSL stream was found")
    if len(streams) > 1:
        candidates = [stream_summary(info, include_channels=False) for info in streams]
        raise RuntimeError(
            "More than one stream matched; edit STREAM_NAME, STREAM_TYPE, or SOURCE_ID:\n"
            + json.dumps(candidates, indent=2, sort_keys=True)
        )
    return streams[0]


def _write_snirf_metadata(
    f: h5py.File,
    *,
    measurements: list[dict[str, int | float]],
    wavelengths: list[float],
    stream_name: str,
    sfreq: float,
) -> None:
    """Write SNIRF-required metadata groups after recording completes."""
    nirs = f.require_group("/nirs1")

    # measurementList — one group per channel (1-indexed)
    for idx, meas in enumerate(measurements, start=1):
        grp = nirs.require_group(f"data1/measurementList{idx}")
        grp.attrs["sourceIndex"] = meas["source_index"]
        grp.attrs["detectorIndex"] = meas["detector_index"]
        grp.attrs["wavelengthIndex"] = meas["wavelength_index"]
        grp.attrs["dataType"] = 1  # CW amplitude
        grp.attrs["dataTypeIndex"] = 1

    # probe — wavelengths only (no geometry from LSL)
    probe = nirs.require_group("probe")
    if wavelengths:
        probe.create_dataset("wavelengths", data=np.array(wavelengths, dtype=np.float64))

    # metaDataTags
    meta = nirs.require_group("metaDataTags")
    meta.create_dataset(
        "SubjectID", data="unknown", dtype=h5py.string_dtype()
    )
    meta.create_dataset(
        "MeasurementDate",
        data=datetime.now(tz=UTC).strftime("%Y-%m-%d"),
        dtype=h5py.string_dtype(),
    )
    meta.create_dataset(
        "MeasurementTime",
        data=datetime.now(tz=UTC).strftime("%H:%M:%S"),
        dtype=h5py.string_dtype(),
    )
    meta.create_dataset(
        "LengthUnit", data="mm", dtype=h5py.string_dtype()
    )
    meta.create_dataset(
        "TimeUnit", data="s", dtype=h5py.string_dtype()
    )
    meta.create_dataset(
        "FrequencyUnit", data="Hz", dtype=h5py.string_dtype()
    )

    # formatVersion at the root
    if "formatVersion" not in f:
        f.create_dataset("formatVersion", data="1.1", dtype=h5py.string_dtype())

    # Store the original stream name so replay_stream.py can reuse it.
    if "nirs1/metaDataTags/sourceName" not in f:
        meta.create_dataset(
            "sourceName", data=stream_name, dtype=h5py.string_dtype()
        )


def main() -> int:
    try:
        resolved = _select_stream()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    inlet = StreamInlet(resolved, max_buffered=60)
    inlet.open_stream(timeout=CONNECTION_TIMEOUT_SECONDS)
    info = inlet.get_sinfo(timeout=CONNECTION_TIMEOUT_SECONDS)
    summary = stream_summary(info)
    print(json.dumps({"recording_from": summary}, indent=2, sort_keys=True), flush=True)

    channel_names = info.get_channel_names()
    n_channels = info.n_channels
    sfreq = info.sfreq
    measurements, wavelengths = parse_snirf_channels(channel_names)

    # Prepare output file.
    out_dir = Path(OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"recording_{timestamp_str}.snirf"

    print(f"Writing to {out_path}", flush=True)

    sample_count = 0
    started = time.perf_counter()
    last_heartbeat = started

    with h5py.File(out_path, "w") as f:
        # Create resizable datasets.
        data_grp = f.require_group("/nirs1/data1")
        ds_data = data_grp.create_dataset(
            "dataTimeSeries",
            shape=(0, n_channels),
            maxshape=(None, n_channels),
            dtype="float64",
            chunks=(_CHUNK_ROWS, n_channels),
        )
        ds_time = data_grp.create_dataset(
            "time",
            shape=(0,),
            maxshape=(None,),
            dtype="float64",
            chunks=(_CHUNK_ROWS,),
        )

        try:
            while True:
                if (
                    RECORD_DURATION_SECONDS is not None
                    and time.perf_counter() - started >= RECORD_DURATION_SECONDS
                ):
                    break

                samples, timestamps = inlet.pull_chunk(timeout=0.5, max_samples=4096)
                if len(timestamps) == 0:
                    continue

                chunk_data = np.asarray(samples, dtype=np.float64)
                chunk_time = np.asarray(timestamps, dtype=np.float64)
                n_new = chunk_data.shape[0]

                # Append to resizable datasets.
                old_len = ds_data.shape[0]
                ds_data.resize(old_len + n_new, axis=0)
                ds_data[old_len:] = chunk_data
                ds_time.resize(old_len + n_new, axis=0)
                ds_time[old_len:] = chunk_time

                sample_count += n_new

                now = time.perf_counter()
                if now - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    elapsed = now - started
                    print(
                        f"  {sample_count:>10} samples | {elapsed:>8.1f}s elapsed",
                        flush=True,
                    )
                    last_heartbeat = now

        except KeyboardInterrupt:
            pass
        finally:
            inlet.close_stream()
            _write_snirf_metadata(
                f,
                measurements=measurements,
                wavelengths=wavelengths,
                stream_name=info.name,
                sfreq=sfreq,
            )

    elapsed = time.perf_counter() - started
    file_size_mb = out_path.stat().st_size / (1024 * 1024)
    report = {
        "file": str(out_path),
        "samples": sample_count,
        "duration_seconds": round(elapsed, 2),
        "file_size_mb": round(file_size_mb, 3),
    }
    print(json.dumps(report, indent=2, sort_keys=True), flush=True)
    return 0 if sample_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
