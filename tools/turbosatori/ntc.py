"""Read Turbo-Satori's ``.ntc`` exports: HbO, HbR and HbT per channel and sample.

Layout (little-endian): int16 version (1), int32 sources, detectors and samples (14 bytes), then
float64 values stored series-major: HbO for every channel, then HbR, then HbT, each ``samples``
long. Channels are in the order TS received the pairs. These files are TS's output, so only the
TS audits and tests read them; the program never does, and they are no ``Recording``.
See docs/development/turbosatori/replication.md for the export format and evidence.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_HEADER = np.dtype(
    [("version", "<i2"), ("sources", "<i4"), ("detectors", "<i4"), ("samples", "<i4")]
)
_SERIES = 3  # HbO, HbR, HbT


@dataclass(frozen=True, slots=True, eq=False)
class NtcFile:
    """One ``.ntc`` file: the counts, and HbO, HbR and HbT ``(n_samples, n_channels)``."""

    n_sources: int
    n_detectors: int
    hbo: np.ndarray
    hbr: np.ndarray
    hbt: np.ndarray


def read_ntc(path: str | os.PathLike[str]) -> NtcFile:
    """Return the contents of a ``.ntc`` file; raise ``ValueError`` when its size doesn't fit."""
    data = Path(path).read_bytes()
    if len(data) < _HEADER.itemsize:
        raise ValueError(f"{path}: {len(data)} bytes is too short for a .ntc header")
    head = np.frombuffer(data, _HEADER, count=1)[0]
    if head["version"] != 1:
        raise ValueError(f"{path}: .ntc version {head['version']} is not supported; expected 1")
    n_samples = int(head["samples"])
    values = np.frombuffer(data, "<f8", offset=_HEADER.itemsize)
    if n_samples <= 0 or len(values) % (_SERIES * n_samples):
        raise ValueError(
            f"{path}: {len(values)} values don't make 3 series of {n_samples} samples per channel"
        )
    series = values.reshape(_SERIES, -1, n_samples).transpose(0, 2, 1).astype(float)
    return NtcFile(int(head["sources"]), int(head["detectors"]), *series)
