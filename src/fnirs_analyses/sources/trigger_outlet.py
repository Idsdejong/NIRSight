"""An LSL outlet that sends trigger values: what the Experiment tab sends when its screen changes.

One int32 channel, irregular rate, type ``Markers``. A recorder such as Aurora reads it by its
name (its "Trigger In"), and the session reads it back as its marker stream, so the capture holds
the same markers. Only this source layer imports mne-lsl.
"""

from __future__ import annotations

import numpy as np
from mne_lsl.lsl import StreamInfo, StreamOutlet, local_clock

from fnirs_analyses.sources.lsl import LslStream

STREAM_TYPE = "Markers"


class TriggerOutlet:
    """An open outlet called ``name``; ``source_id`` defaults to ``"nirsight-<name>"``, so a
    reader that lost it finds it again after a restart."""

    def __init__(self, name: str, *, source_id: str | None = None) -> None:
        if not name.strip():
            raise ValueError("The trigger stream needs a name; use the recorder's Trigger In name")
        self._name = name
        info = StreamInfo(name, STREAM_TYPE, 1, 0.0, "int32", source_id or f"nirsight-{name}")
        self._outlet: StreamOutlet | None = StreamOutlet(info)
        sent = self._outlet.get_sinfo()
        self._stream = LslStream(name, STREAM_TYPE, sent.source_id, sent.hostname, 1, 0.0)

    @property
    def name(self) -> str:
        """Return the stream's name."""
        return self._name

    @property
    def stream(self) -> LslStream:
        """Return the stream as discovery lists it, so a session can read it without a
        discovery first."""
        return self._stream

    @property
    def has_consumers(self) -> bool:
        """Return whether a reader is connected; False once closed."""
        return self._outlet is not None and bool(self._outlet.has_consumers)

    @property
    def closed(self) -> bool:
        """Return whether ``close`` was called."""
        return self._outlet is None

    def send(self, value: int) -> float:
        """Push ``value`` (1–255) now; return its LSL time stamp in s (``local_clock()``)."""
        if self._outlet is None:
            raise RuntimeError(f"The trigger stream {self._name} is closed; open it again")
        if not 1 <= value <= 255:
            raise ValueError(f"A trigger value is 1–255; got {value}")
        stamp = local_clock()
        self._outlet.push_sample(np.array([value], dtype=np.int32), timestamp=stamp)
        return stamp

    def close(self) -> None:
        """Close the outlet; calling it again does nothing."""
        outlet, self._outlet = self._outlet, None
        if outlet is not None:
            outlet._del()  # mne-lsl has no public close; dropping the last reference does the same
