"""Playing a run: show each step at its onset and send its trigger, then write the log; and the
countdown before it.

A precise timer calls ``tick``. Each step due by then is shown (``show`` sets and paints the
text) and its value pushed on the outlet, at onsets counted from the start, so a late tick never
delays the steps after it. The log is written when the run starts and again when it ends.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from fnirs_analyses.app.views.experiment import cue_text, progress_text
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.stimulus import due_steps, onsets
from fnirs_analyses.session.stimulus import LogState, RunLog, SentTrigger, TriggerOutlet, write_log


class Countdown(QObject):
    """Counts whole seconds down before a run: ``show`` gets the seconds left each time they
    change, and ``done`` is emitted when none are left. Nothing is sent or written."""

    done = Signal()

    def __init__(
        self,
        show: Callable[[int], None],
        *,
        clock: Callable[[], float] = time.monotonic,
        tick_ms: int = 2,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._show = show
        self._clock = clock
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(tick_ms)
        self._timer.timeout.connect(self.tick)
        self._end: float | None = None
        self._left = 0

    @property
    def running(self) -> bool:
        """Return whether a countdown is on."""
        return self._end is not None

    def start(self, seconds: int) -> None:
        """Count ``seconds`` (1 or more) down from now."""
        self._end, self._left = self._clock() + seconds, 0
        self._timer.start()
        self.tick()

    def cancel(self) -> None:
        """Stop counting without emitting ``done``; nothing when idle."""
        self._timer.stop()
        self._end = None

    def tick(self) -> None:
        """Show the seconds left when they changed; emit ``done`` when none are left."""
        if self._end is None:
            return
        left = math.ceil(self._end - self._clock())
        if left <= 0:
            self.cancel()
            self.done.emit()
        elif left != self._left:
            self._left = left
            self._show(left)


class Player(QObject):
    """Plays one run at a time; ``ended`` carries the final log and its path.

    - ``show``: shows a step's text now, before its trigger goes out.
    - ``progress``: receives the operator's line, once a second.
    - ``report``: shows an error (a log that can't be written, a failed send).
    """

    ended = Signal(object, object)

    def __init__(
        self,
        show: Callable[[str], None],
        progress: Callable[[str], None],
        report: Callable[[str], None],
        *,
        clock: Callable[[], float] = time.monotonic,
        tick_ms: int = 2,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._show = show
        self._progress = progress
        self._report = report
        self._clock = clock
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(tick_ms)
        self._timer.timeout.connect(self.tick)
        self._outlet: TriggerOutlet | None = None
        self._log: RunLog | None = None
        self._path = Path()
        self._markers = MarkerMap()
        self._start = 0.0
        self._onsets: tuple[float, ...] = ()
        self._sent: list[SentTrigger] = []
        self._second = -1

    @property
    def running(self) -> bool:
        """Return whether a run is playing."""
        return self._log is not None

    def play(self, outlet: TriggerOutlet, log: RunLog, path: Path, markers: MarkerMap) -> bool:
        """Write ``log`` to ``path`` and play its steps on ``outlet``, naming cues by ``markers``;
        return False (and report why) when the log can't be written."""
        if self._log is not None or not log.steps:
            return False
        try:
            write_log(path, log)
        except OSError as error:
            self._report(f"Could not write the run's log {path.name}: {error}")
            return False
        self._outlet, self._log, self._path, self._markers = outlet, log, path, markers
        self._onsets = onsets(log.steps)
        self._sent, self._second = [], -1
        self._start = self._clock()
        self._timer.start()
        self.tick()
        return True

    def tick(self) -> None:
        """Show and send every step due by now; end the run after its last step."""
        if self._log is None or self._outlet is None:
            return
        steps = self._log.steps
        elapsed = self._clock() - self._start
        for index in due_steps(self._onsets, len(self._sent), elapsed):
            self._show(cue_text(steps[index], self._markers))
            try:
                stamp = self._outlet.send(steps[index].value)
            except (RuntimeError, ValueError) as error:
                self._report(f"The trigger stream failed, so the run stopped: {error}")
                self.stop(LogState.ABORTED)
                return
            self._sent.append(SentTrigger(self._clock() - self._start, stamp))
        if elapsed >= self._onsets[-1] + steps[-1].seconds:
            self.stop(LogState.COMPLETED)
        elif int(elapsed) != self._second:
            self._second = int(elapsed)
            last = steps[len(self._sent) - 1].value if self._sent else None
            self._progress(progress_text(len(self._sent) - 1, steps, elapsed, last, self._markers))

    def stop(self, state: LogState) -> None:
        """End the run with ``state``, write its log and emit ``ended``; nothing when idle."""
        if self._log is None:
            return
        self._timer.stop()
        log = replace(self._log, state=state, sent=tuple(self._sent))
        self._log = self._outlet = None
        try:
            write_log(self._path, log)
        except OSError as error:
            self._report(f"Could not write the run's log {self._path.name}: {error}")
        self.ended.emit(log, self._path)
