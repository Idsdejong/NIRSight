"""Shared helpers for reporting LSL stream metadata."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from mne_lsl.lsl import StreamInfo, resolve_streams


def _dtype_name(dtype: Any) -> str:
    if isinstance(dtype, str):
        return dtype
    return np.dtype(dtype).name


def stream_summary(info: StreamInfo, *, include_channels: bool = True) -> dict[str, Any]:
    """Return stable, JSON-serializable fields from an LSL StreamInfo."""
    summary: dict[str, Any] = {
        "name": info.name,
        "type": info.stype,
        "source_id": info.source_id,
        "hostname": info.hostname,
        "channel_count": info.n_channels,
        "nominal_srate_hz": info.sfreq,
        "data_type": _dtype_name(info.dtype),
    }
    if include_channels:
        summary["channel_names"] = info.get_channel_names()
        summary["channel_types"] = info.get_channel_types()
        summary["channel_units"] = info.get_channel_units()
    return summary


def select_stream(
    name: str | None,
    stype: str | None,
    source_id: str | None,
    timeout: float,
) -> StreamInfo:
    """Resolve exactly one LSL stream; raise RuntimeError if none or several match."""
    streams = resolve_streams(timeout=timeout, name=name, stype=stype, source_id=source_id)
    if not streams:
        raise RuntimeError("No matching LSL stream was found")
    if len(streams) > 1:
        candidates = [stream_summary(info, include_channels=False) for info in streams]
        raise RuntimeError(
            "More than one stream matched; edit STREAM_NAME, STREAM_TYPE, or SOURCE_ID:\n"
            + json.dumps(candidates, indent=2, sort_keys=True)
        )
    return streams[0]
