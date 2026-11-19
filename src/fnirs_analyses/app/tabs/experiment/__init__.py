"""Experiment tab: a setup screen, and a cue screen that sends a trigger on every change.

The run design comes from the dataset's ``stimulus.json`` (``designs.DatasetDesigns``), the cue
words from its marker map. Start shows the cue screen, in this tab or full screen on a chosen
monitor, counts down the seconds set beside it (``run.Countdown``: nothing is sent, Esc or Stop
cancels), then draws the run and plays it (``run.Player``); the log is written when the run
starts and when it completes or is aborted (Esc, Stop, or the app quitting).

The trigger stream is the app's (``TabContext.triggers``): this tab opens it, under the name in
``stimulus.json``, once the chosen dataset has run designs, and the app closes it when it quits.
Start stays off while a capture runs that doesn't read it. The tab works without a session: the
window sends no snapshot before one exists.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QShowEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QStackedWidget, QVBoxLayout

from fnirs_analyses.app.tabs.base import Tab, TabContext
from fnirs_analyses.app.tabs.experiment.designs import DatasetDesigns
from fnirs_analyses.app.tabs.experiment.pages import OperatorPage, SetupPage
from fnirs_analyses.app.tabs.experiment.run import Countdown, Player
from fnirs_analyses.app.tabs.experiment.screen import CuePanel
from fnirs_analyses.app.tabs.experiment.sidebar import ExperimentSidebar
from fnirs_analyses.app.views.experiment import (
    OutletState,
    SetupInputs,
    SetupView,
    countdown_progress_text,
    countdown_text,
    last_run_text,
    setup_view,
)
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.stimulus import balanced_seed
from fnirs_analyses.session.dataset import dataset_of, list_datasets
from fnirs_analyses.session.factory import FileSpec, LslSpec
from fnirs_analyses.session.snapshot import Snapshot
from fnirs_analyses.session.stimulus import LogState, RunLog, TriggerOutlet, log_path

STATUS_MS = 500  # how often the outlet's reader state is shown again
THIS_TAB = "This tab"
SETUP, CUES, OPERATOR = range(3)


@dataclass(frozen=True, slots=True)
class _Ended:
    """The last run: its log, the log's file, the capture it ran in and the session's marker
    count at its Start (None without a session)."""

    log: RunLog
    path: Path
    capture: str | None
    markers_at_start: int | None


class ExperimentTab(Tab):
    """Set up a run, then show its cues and send its triggers."""

    freezes = False

    def __init__(
        self,
        context: TabContext,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        tick_ms: int = 2,
    ) -> None:
        super().__init__()
        self._context = context
        self._now = now
        self._snapshot: Snapshot | None = None
        self._designs = DatasetDesigns()
        self._followed: Path | None = None
        self._markers = MarkerMap()
        self._view: SetupView | None = None
        self._window: CuePanel | None = None
        self._markers_at_start: int | None = None
        self._ended: _Ended | None = None

        self.sidebar = ExperimentSidebar()
        self.setup = SetupPage(self.sidebar)
        self.cues = CuePanel()
        self.operator = OperatorPage()
        self.stack = QStackedWidget()
        for page in (self.setup, self.cues, self.operator):
            self.stack.addWidget(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.player = Player(
            self._show,
            self.operator.progress.setText,
            context.report,
            clock=clock,
            tick_ms=tick_ms,
            parent=self,
        )
        self.countdown = Countdown(self._count, clock=clock, tick_ms=tick_ms, parent=self)
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.start()
        self._connect()
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shut_down)
        self._list_datasets()
        self._list_screens()
        self._render()

    @property
    def view(self) -> SetupView | None:
        """Return the setup view shown."""
        return self._view

    @property
    def outlet(self) -> TriggerOutlet | None:
        """Return the open trigger outlet, or None."""
        return self._context.triggers.outlet

    @property
    def running(self) -> bool:
        """Return whether a run is counting down or playing."""
        return self.countdown.running or self.player.running

    @property
    def last_run(self) -> str:
        """Return the line about the last run (``""`` before one)."""
        return self.setup.last.text()

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Hold the snapshot for the recording's state; follow the open source's dataset."""
        self._snapshot = snapshot
        if not self.running:
            self._follow_source()
            self._render()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self.running:
            self._list_datasets()
            self._list_screens()
            self._follow_source()
            self._render()

    def start(self) -> None:
        """Show the cue screen, count down the seconds set beside Start, then play the run."""
        view = self._view
        if view is None or not view.start_enabled or self.outlet is None or self.running:
            return
        self._ended = None
        self._status_timer.stop()
        self._show_cues()
        seconds = self.setup.countdown_seconds.value()
        if seconds > 0:
            self.countdown.start(seconds)
        else:
            self._play()

    def _play(self) -> None:
        """Draw the run shown, write its log and play it; back to the setup when it can't."""
        self._render()  # the setup again, as it is now, after a countdown
        view, outlet, dataset = self._view, self.outlet, self._designs.dataset
        design = None if view is None else self._designs.config.design(view.design or "")
        if (
            view is None
            or outlet is None
            or design is None
            or dataset is None
            or not view.start_enabled
        ):
            if view is not None:
                self._context.report(f"The run didn't start: {view.start_note}")
            self._back_to_setup()
            return
        capture, started, sidebar = self._capture(), self._now(), self.sidebar
        log = RunLog(
            design,
            sidebar.seed.value(),
            sidebar.run.value(),
            sidebar.runs.value(),
            outlet.name,
            started,
            None if capture is None else Path(capture).name,
            LogState.RUNNING,
            view.steps,
        )
        self._markers_at_start = None if self._snapshot is None else len(self._snapshot.markers)
        if not self.player.play(outlet, log, log_path(dataset, capture, started), self._markers):
            self._back_to_setup()

    def tick(self) -> None:
        """Count down, or show and send every step due by now (their timers call it too)."""
        self.countdown.tick()
        self.player.tick()

    def abort(self) -> None:
        """Cancel the countdown, or end the run now with a log that says aborted."""
        if self.countdown.running:
            self.countdown.cancel()
            self._back_to_setup()
        self.player.stop(LogState.ABORTED)

    def shut_down(self) -> None:
        """Abort a run and close the trigger stream (the app quits)."""
        self.abort()
        self._status_timer.stop()
        self._context.triggers.close()

    def _ask_abort(self) -> None:
        if self.countdown.running:
            self.abort()  # nothing was sent, so there is nothing to confirm
            return
        if not self.player.running:
            return
        answer = QMessageBox.question(
            self._window or self,
            "Stop the run",
            "Stop the run now? Its log will say it was aborted.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.abort()

    def _run_ended(self, log: RunLog, path: Path) -> None:
        self._ended = _Ended(log, path, self._capture(), self._markers_at_start)
        self._back_to_setup()

    def _back_to_setup(self) -> None:
        self._close_cues()
        self._status_timer.start()
        self._render()

    def _count(self, seconds_left: int) -> None:
        self._show(countdown_text(seconds_left))
        self.operator.progress.setText(countdown_progress_text(seconds_left))

    def _show_cues(self) -> None:
        screens = QGuiApplication.screens()
        choice = self.sidebar.screen.currentIndex()
        if 0 < choice <= len(screens):
            self._window = CuePanel()
            self._window.abort_requested.connect(self._ask_abort)
            self._window.show_on(screens[choice - 1])
            self.operator.progress.setText("")
            self.stack.setCurrentIndex(OPERATOR)
        else:
            self.stack.setCurrentIndex(CUES)
            self.cues.setFocus()

    def _close_cues(self) -> None:
        if self._window is not None:
            self._window.close()
            self._window.deleteLater()
            self._window = None
        self.stack.setCurrentIndex(SETUP)

    def _show(self, text: str) -> None:
        self.cues.show_text(text)
        if self._window is not None:
            self._window.show_text(text)

    def _connect(self) -> None:
        sidebar = self.sidebar
        sidebar.dataset.currentTextChanged.connect(self._choose_dataset)
        sidebar.design.currentTextChanged.connect(lambda _: self._render())
        sidebar.reload.clicked.connect(self._reload)
        for spin in (sidebar.seed, sidebar.run, sidebar.runs):
            spin.valueChanged.connect(lambda _: self._render())
        sidebar.balanced.clicked.connect(self._next_balanced_seed)
        sidebar.test.clicked.connect(self._send_test)
        self.setup.start_button.clicked.connect(self.start)
        self.operator.stop_button.clicked.connect(self._ask_abort)
        self.cues.abort_requested.connect(self._ask_abort)
        self.player.ended.connect(self._run_ended)
        self.countdown.done.connect(self._play)
        self._status_timer.timeout.connect(self._refresh)

    def _list_datasets(self) -> None:
        names = [path.name for path in list_datasets(self._context.folders.bids)]
        chosen = self._designs.name
        self.sidebar.set_datasets(names, chosen if chosen in names else None)

    def _list_screens(self) -> None:
        names = [THIS_TAB] + [
            f"Monitor {index + 1}: {screen.name()} · "
            f"{screen.geometry().width()}×{screen.geometry().height()}"
            for index, screen in enumerate(QGuiApplication.screens())
        ]
        self.sidebar.set_screens(names, max(self.sidebar.screen.currentIndex(), 0))

    def _source_dataset(self) -> Path | None:
        match self._context.source():
            case FileSpec(path=path):
                return dataset_of(path)
            case LslSpec(recording=recording):
                return dataset_of(recording)
        return None

    def _follow_source(self) -> None:
        dataset = self._source_dataset()
        if dataset is not None and dataset != self._followed:
            self._followed = dataset
            self._designs.choose(dataset)
            self._list_datasets()
            self._reloaded()

    def _choose_dataset(self, name: str) -> None:
        self._designs.choose(self._context.folders.bids / name if name else None)
        self._reloaded()

    def _reload(self) -> None:
        self._designs.reload()
        self._reloaded()

    def _reloaded(self) -> None:
        """Open the dataset's trigger stream once it has run designs; another open stream (of a
        dataset without designs) stays open, since a capture may read it."""
        config = self._designs.config
        if config.designs and not self._designs.error and not self.running:
            self._context.triggers.open(config.trigger_stream)
        self._render()

    def _next_balanced_seed(self) -> None:
        view = self._view
        design = None if view is None else self._designs.config.design(view.design or "")
        if design is None:
            return
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            seed = balanced_seed(design, self.sidebar.runs.value(), self.sidebar.seed.value() + 1)
        finally:
            QApplication.restoreOverrideCursor()
        if seed is None:
            self._context.report("No balanced seed in the next 10 000; try fewer runs")
        else:
            self.sidebar.seed.setValue(seed)

    def _send_test(self) -> None:
        outlet = self.outlet
        if outlet is not None and self._capture() is None:
            outlet.send(self.sidebar.test_value.value())

    def _refresh(self) -> None:
        if self.isVisible() and not self.running:
            self._render()

    def _capture(self) -> str | None:
        snapshot = self._snapshot
        if not isinstance(self._context.source(), LslSpec) or snapshot is None:
            return None
        return None if snapshot.capture is None else snapshot.capture.path

    def _markers_shown(self) -> MarkerMap:
        snapshot, dataset = self._snapshot, self._designs.dataset
        if snapshot is not None and dataset is not None and self._source_dataset() == dataset:
            return snapshot.settings.markers
        return self._designs.markers

    def _received(self) -> int | None:
        """Return how many markers the session got since the last run's Start, while it is
        still the same capture; None otherwise."""
        ended, snapshot = self._ended, self._snapshot
        if ended is None or ended.markers_at_start is None or snapshot is None:
            return None
        if ended.capture is None or ended.capture != self._capture():
            return None
        return len(snapshot.markers) - ended.markers_at_start

    def _render(self) -> None:
        sidebar, triggers = self.sidebar, self._context.triggers
        outlet = triggers.outlet
        self._markers = self._markers_shown()
        capture = self._capture()
        view = setup_view(
            SetupInputs(
                dataset=self._designs.name,
                config=self._designs.config,
                design=sidebar.design.currentText() or None,
                seed=sidebar.seed.value(),
                run=sidebar.run.value(),
                runs_in_session=sidebar.runs.value(),
                markers=self._markers,
                outlet=OutletState(
                    self._designs.config.trigger_stream if outlet is None else outlet.name,
                    outlet is not None,
                    outlet is not None and outlet.has_consumers,
                    triggers.error,
                ),
                capture=None if capture is None else Path(capture).name,
                session_markers=None
                if self._snapshot is None
                else self._snapshot.source.marker_source,
                config_error=self._designs.error,
            )
        )
        ended = self._ended
        self.setup.last.setText(
            "" if ended is None else last_run_text(ended.log, ended.path.name, self._received())
        )
        if view != self._view:
            self._view = view
            self.setup.update_view(view)
