"""Session-owned recorder slot: catches recording errors without stopping acquisition."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence

import numpy as np

from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.recorder import Recorder, RecordingStatus
from fnirs_analyses.session.model_slot import ModelSlot
from fnirs_analyses.session.snapshot import Level, Message, Snapshot


class RecordingSlot:
    """Write full history on start, then only new rows, late markers and predictions."""

    def __init__(
        self,
        post: Callable[[Level, str], None],
        *,
        messages: Callable[[], tuple[Message, ...]] = lambda: (),
    ) -> None:
        self._post = post
        self._messages = messages
        self._recorder: Recorder | None = None
        self._status: RecordingStatus | None = None
        self._triggers: Counter[Trigger] = Counter()
        self._counts: dict[ModelSlot, int] = {}

    @property
    def active(self) -> bool:
        """Return whether recording is running."""
        return self._recorder is not None

    def start(
        self, root: str, snapshot: Snapshot, origin: float | None, models: Sequence[ModelSlot]
    ) -> None:
        """Create a recording and write the whole session so far."""
        if self.active:
            self._post(Level.WARNING, "Already recording")
            return
        try:
            self._recorder = Recorder(root, snapshot.source)
        except (OSError, ValueError) as error:
            self._status = RecordingStatus(root, None, 0.0, 0, 0, str(error))
            self._post(Level.ERROR, f"Recording stopped: {error}")
            return
        self._triggers = Counter()
        self._counts = {}
        self._post(Level.INFO, f"Recording started: {self._recorder.folder}")
        self.update(snapshot, origin, models, historical=True)

    def update(
        self,
        snapshot: Snapshot,
        origin: float | None,
        models: Sequence[ModelSlot],
        *,
        historical: bool = False,
    ) -> None:
        """Append rows not yet written. A Counter keeps duplicate and late triggers exact."""
        recorder = self._recorder
        if recorder is None:
            return
        try:
            settings = snapshot.settings
            montage = snapshot.source.montage or settings.montage
            recorder.sidecars(
                origin=origin,
                rule=settings.baseline_rule,
                thresholds=settings.thresholds.to_dict(),
                protocol=settings.protocol,
                preset=settings.view_preset,
                montage=montage,
                participant_age_years=settings.participant_age_years,
                processing_sample_rate_hz=settings.processing_sample_rate_hz,
            )
            raw = snapshot.taps["raw"]
            recorder.append(raw.times[recorder.samples :], raw.values[recorder.samples :])
            current = Counter(snapshot.triggers)
            new = list((current - self._triggers).elements())
            recorder.add_triggers(
                np.asarray([t.time for t in new]),
                np.asarray([t.value for t in new], dtype=np.int64),
            )
            self._triggers = current
            recorder.messages(snapshot.messages)
            for model in models:
                log = model.predictions
                first = self._counts.get(model, 0)
                predictions = Predictions(
                    log.ends[first:],
                    log.probabilities[first:],
                    log.issued_times[first:],
                    log.lag_seconds[first:],
                )
                recorder.predictions(
                    id(model),
                    model.bundle.info,
                    predictions,
                    None if historical else snapshot.baseline.window,
                )
                self._counts[model] = len(log)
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
        try:
            self._recorder.messages(self._messages())
        except (OSError, ValueError) as error:
            self._status = self._recorder.status(str(error))
            self._post(Level.ERROR, f"Recording stopped: {error}")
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
