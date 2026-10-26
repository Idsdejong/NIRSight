"""Trigger (marker) streams: format, and reading triggers from recorded files.

Triggers travel on their own LSL stream next to the data stream, the usual LSL
convention: type ``"Markers"``, irregular rate, one ``int32`` channel holding
the trigger value, timestamped on the same LSL clock as the data samples.

Values follow Turbo-Satori: 1 is rest/baseline (it also ends a task block) and
2-10 are task conditions. A Homer ``.nirs`` file stores condition *k* in column
*k* of its ``s`` matrix, so the column number is sent as the value unchanged.

Aurora's own trigger stream name, type and format are not documented; check
them with ``inspect_streams.py`` in the lab and adjust the constants of the
scripts that use this module.
"""

from __future__ import annotations

import mne
import numpy as np
from mne_lsl.lsl import StreamInfo, resolve_streams
from scipy.io import loadmat

MARKER_STREAM_TYPE = "Markers"
REST_TRIGGER = 1


def marker_stream_info(name: str, source_id: str) -> StreamInfo:
    """Describe a trigger stream: one ``int32`` value per marker, irregular rate."""
    info = StreamInfo(
        name=name,
        stype=MARKER_STREAM_TYPE,
        n_channels=1,
        sfreq=0.0,
        dtype="int32",
        source_id=source_id,
    )
    info.set_channel_names(["trigger"])
    return info


def find_marker_stream(
    name: str | None, stype: str | None, hostname: str, timeout: float
) -> StreamInfo | None:
    """Resolve the trigger stream to pair with a data stream, or None if there is none.

    When several match, the one on the data stream's host is preferred.
    """
    streams = resolve_streams(timeout=timeout, name=name, stype=stype)
    same_host = [info for info in streams if info.hostname == hostname]
    return (same_host or streams or [None])[0]


def read_nirs_triggers(path: str) -> list[tuple[float, int]]:
    """Return ``(onset_seconds, value)`` for every mark in a ``.nirs`` ``s`` matrix.

    Onsets are seconds from the first sample; the value is the 1-based column
    (condition) number. Sorted by onset.
    """
    contents = loadmat(path)
    times = np.ravel(contents["t"])
    marks = np.asarray(contents.get("s", np.zeros((len(times), 0))), dtype=float)
    if marks.ndim == 1:
        marks = marks[:, None]
    if marks.shape[0] != len(times):
        marks = marks.T
    rows, columns = np.nonzero(marks)
    onsets = times[rows] - times[0]
    return sorted((float(onset), int(column) + 1) for onset, column in zip(onsets, columns))


def load_triggers(path: str) -> list[tuple[float, int]]:
    """Return the triggers of a recorded file as ``(seconds_from_first_sample, value)``.

    ``.nirs`` files use :func:`read_nirs_triggers`; other formats use MNE
    annotations whose description is an integer (others are skipped).
    """
    if path.lower().endswith(".nirs"):
        return read_nirs_triggers(path)
    raw = mne.io.read_raw(path, preload=False, verbose=False)
    # Onsets are relative to the measurement start; make them relative to the first sample.
    offset = raw.first_time if raw.annotations.orig_time is not None else 0.0
    triggers, skipped = [], set()
    for onset, description in zip(raw.annotations.onset, raw.annotations.description):
        try:
            triggers.append((float(onset) - offset, int(float(description))))
        except ValueError:
            skipped.add(description)
    if skipped:
        print(f"Skipping non-numeric annotations: {sorted(skipped)}", flush=True)
    return sorted(triggers)
