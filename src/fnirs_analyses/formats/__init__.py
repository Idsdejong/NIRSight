"""File formats: readers that return a core Recording, the incremental SNIRF writer and BIDS
datasets (``bids/``).

May import: core. Third-party: numpy, scipy.io, h5py. No other module reads or writes these files.

To add a format, write a reader that returns a Recording and register its file extension in
``READERS``.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.formats.snirf import read_snirf

READERS: dict[str, Callable[[str | os.PathLike[str]], Recording]] = {
    ".nirs": read_nirs,
    ".snirf": read_snirf,
}


def read_recording(path: str | os.PathLike[str]) -> Recording:
    """Return the recording in a file, read by the reader registered for its extension."""
    suffix = Path(path).suffix.lower()
    if suffix not in READERS:
        supported = ", ".join(READERS)
        raise ValueError(f"Can't read {Path(path).name}: supported file types are {supported}")
    return READERS[suffix](path)
