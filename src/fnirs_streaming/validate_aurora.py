"""Validate that an LSL stream looks like a properly configured NIRSport2/Aurora output."""

from __future__ import annotations

import json
import re
import time

import numpy as np
from mne_lsl.lsl import StreamInlet, resolve_streams

from fnirs_streaming.stream_info import stream_summary

# EDIT THESE CONSTANTS
DISCOVERY_TIMEOUT_SECONDS = 5.0
STREAM_NAME = None  # None = discover all; set once Aurora's name is known
MONITOR_SECONDS = 5.0  # brief sample to confirm data flows

# Expected NIRSport2 sample-rate range (Hz).
_MIN_SRATE = 3.0
_MAX_SRATE = 240.0

# Pattern: S<source>_D<detector> <wavelength_or_type>
_NIRS_CHANNEL_RE = re.compile(
    r"^S(\d+)_D(\d+)\s+(\d+(?:\.\d+)?|hbo|hbr|hbt)$", re.IGNORECASE
)


def parse_nirs_channel(name: str) -> dict[str, str | int | float] | None:
    """Parse an fNIRS channel name like ``S1_D2 760`` into its components.

    Returns a dict with keys ``source``, ``detector``, and ``wavelength``
    (numeric) or ``chromophore`` (string), or *None* if the name does not
    match the expected pattern.
    """
    match = _NIRS_CHANNEL_RE.match(name.strip())
    if match is None:
        return None
    source = int(match.group(1))
    detector = int(match.group(2))
    label = match.group(3)
    try:
        wavelength = float(label)
        return {"source": source, "detector": detector, "wavelength": wavelength}
    except ValueError:
        return {"source": source, "detector": detector, "chromophore": label.lower()}


def _validate_one(info, *, monitor_seconds: float) -> dict:
    """Validate a single resolved stream."""
    summary = stream_summary(info)
    warnings: list[str] = []

    # --- metadata checks ---
    stype = (info.stype or "").upper()
    if "NIRS" not in stype:
        warnings.append(f"Stream type is '{info.stype}', expected to contain 'NIRS'")

    if info.sfreq <= 0:
        warnings.append("Nominal sample rate is zero or negative")
    elif not (_MIN_SRATE <= info.sfreq <= _MAX_SRATE):
        warnings.append(
            f"Sample rate {info.sfreq} Hz outside expected NIRSport2 range "
            f"({_MIN_SRATE}–{_MAX_SRATE} Hz)"
        )

    channel_names = info.get_channel_names()
    parsed = [parse_nirs_channel(name) for name in channel_names]
    nirs_count = sum(1 for p in parsed if p is not None)
    if nirs_count == 0:
        warnings.append("No channel names match S#_D# <wavelength|hbo|hbr> pattern")
    elif nirs_count < len(channel_names):
        warnings.append(
            f"Only {nirs_count}/{len(channel_names)} channels match NIRS naming pattern"
        )

    # --- brief data pull ---
    data_report: dict = {}
    try:
        inlet = StreamInlet(info, max_buffered=max(30, int(monitor_seconds) + 5))
        inlet.open_stream(timeout=DISCOVERY_TIMEOUT_SECONDS)

        started = time.perf_counter()
        sample_count = 0
        all_finite = True

        while time.perf_counter() - started < monitor_seconds:
            remaining = monitor_seconds - (time.perf_counter() - started)
            samples, timestamps = inlet.pull_chunk(
                timeout=min(0.5, remaining), max_samples=4096
            )
            if len(timestamps) == 0:
                continue
            sample_count += len(timestamps)
            array = np.asarray(samples)
            if np.issubdtype(array.dtype, np.number) and not np.isfinite(array).all():
                all_finite = False

        inlet.close_stream()

        elapsed = time.perf_counter() - started
        observed_rate = sample_count / elapsed if elapsed > 0 else None
        data_report = {
            "samples_received": sample_count,
            "wall_seconds": round(elapsed, 2),
            "observed_rate_hz": round(observed_rate, 2) if observed_rate else None,
            "all_values_finite": all_finite,
        }
        if sample_count == 0:
            warnings.append("No samples received during monitoring period")
        if not all_finite:
            warnings.append("Some sample values are non-finite (NaN or Inf)")
    except RuntimeError as error:
        data_report = {"error": str(error)}
        warnings.append(f"Failed to pull data: {error}")

    return {
        "stream": summary,
        "nirs_channels_matched": nirs_count,
        "data": data_report,
        "warnings": warnings,
        "paste_into_scripts": {
            "STREAM_NAME": info.name,
            "SOURCE_ID": info.source_id,
        },
    }


def main() -> int:
    streams = resolve_streams(
        timeout=DISCOVERY_TIMEOUT_SECONDS,
        name=STREAM_NAME,
    )
    if not streams:
        print(json.dumps({"error": "No LSL streams found"}, indent=2))
        return 1

    reports = [_validate_one(s, monitor_seconds=MONITOR_SECONDS) for s in streams]
    print(json.dumps(reports, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
