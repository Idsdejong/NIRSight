"""Session-owned recorder slot: catches recording errors without stopping acquisition."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

import numpy as np

from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.recorder import Recorder, RecordingStatus
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.snapshot import Level
from fnirs_analyses.sources.base import SourceInfo


class RecordingSlot:
    """Write the raw history and markers so far on start, then only new rows and late markers."""

    def __init__(self, post: Callable[[Level, str], None]) -> None:
        self._post = post
        self._recorder: Recorder | None = None
        self._status: RecordingStatus | None = None
        self._markers: Counter[Marker] = Counter()

    @property
    def active(self) -> bool:
        """Return whether recording is running."""
        return self._recorder is not None

    def start(self, root: str, info: SourceInfo, intake: Intake, montage: Montage | None) -> None:
        """Create a recording and write the whole session so far."""
        if self.active:
            self._post(Level.WARNING, "Already recording")
            return
        try:
            self._recorder = Recorder(root, info, montage=montage)
        except (OSError, ValueError) as error:
            self._status = RecordingStatus(root, None, 0.0, 0, 0, str(error))
            self._post(Level.ERROR, f"Recording stopped: {error}")
            return
        self._markers = Counter()
        self._post(Level.INFO, f"Recording started: {self._recorder.folder}")
        self.update(intake, montage)

    def update(self, intake: Intake, montage: Montage | None) -> None:
        """Append rows not yet written. A Counter keeps duplicate and late markers exact."""
        recorder = self._recorder
        if recorder is None:
            return
        try:
            recorder.set_montage(montage)
            raw = intake.raw
            recorder.append(raw.times[recorder.samples :], raw.values[recorder.samples :])
            current = Counter(intake.markers.markers)
            new = list((current - self._markers).elements())
            recorder.add_markers(
                np.asarray([m.time for m in new], dtype=np.float64),
                np.asarray([m.value for m in new], dtype=np.str_),
            )
            self._markers = current
            self._status = recorder.status()
        except (OSError, ValueError) as error:
            self._status = recorder.status(str(error))
            self._close()
            self._post(Level.ERROR, f"Recording stopped: {error}")

    def stop(self) -> None:
        """Stop an active recording; warn if there is none."""
        if not self.active:
            self._post(Level.WARNING, "No recording to stop")
            return
        self._post(Level.INFO, "Recording stopped")
        self._close()
        if self._status is None or self._status.error is None:
            self._status = None

    def status(self) -> RecordingStatus | None:
        """Return active progress or the last recording error."""
        return self._status

    def close(self) -> None:
        """Finish without a warning when the session closes."""
        self._close()

    def _close(self) -> None:
        recorder, self._recorder = self._recorder, None
        if recorder is not None:
            try:
                recorder.close()
            except (OSError, ValueError) as error:
                self._status = recorder.status(str(error))
                self._post(Level.ERROR, f"Recording stopped: {error}")
