"""The main window and the app: header, tabs and message bar, fed by a snapshot timer.

The window owns the session runner, if any: it starts with none (on the Session tab) until a
source is opened. Every ``interval_ms`` it shows the runner's newest snapshot in
the header, the message bar and the visible tab only, and skips ticks that bring nothing new.
Opening a source builds a new runner and stops the old one; if the source can't be read the old
session keeps running and the message bar says why. A seek forward goes to the running session; a
seek back starts a new session that replays the file up to the position, so nothing after it is
known.

The window also keeps the dataset's ``nirsight.json``: a recording of the same dataset opens with
the current settings and model, one of another dataset with that dataset's. The config is saved
when the settings (a new object after a command) or the model change, and once more before
switching datasets or closing.

A stream is captured into its dataset while it runs. Stop closes it, finalizes the capture into
its recording (with ``trial_type`` from the marker map) and opens that recording; Discard closes
it and deletes the capture. Opening another source or closing the window while capturing counts
as Stop. A failed finalization leaves the capture in ``sourcedata/nirsight/`` and says so.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QColor, QCursor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.hand import Hand
from fnirs_analyses.app.header import APP_TITLE, Header
from fnirs_analyses.app.selection import SharedPairs
from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs.base import AppFolders, Tab, TabContext
from fnirs_analyses.app.theme import TOKENS, Tokens, stylesheet
from fnirs_analyses.app.triggers import Triggers
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.header import header_view
from fnirs_analyses.app.views.messages import MessageView, message_view
from fnirs_analyses.app.widgets.labels import font
from fnirs_analyses.app.widgets.message_bar import MessageBar
from fnirs_analyses.app.widgets.outlined import TabBar
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.session.commands import Command, Seek
from fnirs_analyses.session.dataset import (
    DatasetConfig,
    discard_capture,
    finish_capture,
    load_config,
    model_path,
    save_config,
)
from fnirs_analyses.session.factory import (
    FileSpec,
    LslSpec,
    SourceSpec,
    open_session,
    source_dataset,
)
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import ModelState, Snapshot

INITIAL_TAB = "Classify"
BLANK_TAB = "Session"  # the first tab when the window starts with no session
WINDOW_SIZE = (1440, 960)
logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """Header, tabs (each a sidebar and a scrolling main column) and message bar.

    A ``interval_ms`` timer shows the newest snapshot in the header, the message bar and the
    visible tab only. Starts ``runner`` and stops it on close; with no runner (and no source) it
    starts blank, on the Session tab. ``opener`` builds a runner for ``open_source``; tests pass a
    fake. Every new snapshot also goes to ``hand``, the robotic hand, whatever tab is visible.
    """

    def __init__(
        self,
        runner: SessionRunner | None,
        source: SourceSpec | None,
        folders: AppFolders,
        *,
        opener: Callable[..., SessionRunner] = open_session,
        interval_ms: int = 100,
        triggers: Triggers | None = None,
        hand: Hand | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self._runner = runner
        self._source = source
        self._opener = opener
        self._shown = 0
        self._seen: tuple[int, int, str | None] | None = None
        self._app_message: MessageView | None = None
        self._frozen: Snapshot | None = None
        self._dataset = source_dataset(source)
        self._task = None if self._dataset is None else load_config(self._dataset).task
        self._saved: tuple[SessionSettings, str | None] | None = None
        self._capture = source if isinstance(source, LslSpec) else None
        self._header = Header(
            self._submit,
            restart=lambda: self.open_source(None),
            seek=self.seek,
            freeze=self.freeze,
            stop=self.stop_capture,
            discard=self.discard_capture,
        )
        self._tabs = QTabWidget()
        self._tabs.setTabBar(TabBar())
        self._pairs = SharedPairs(self)
        self._tabs.tabBar().setDrawBase(False)
        self._triggers = triggers or Triggers()
        self._hand = hand or Hand()
        context = TabContext(
            self._submit,
            self.open_source,
            lambda: self._source,
            folders,
            pairs=self._pairs,
            show_tab=self.show_tab,
            report=lambda text: self._show_error(text, self._latest()),
            triggers=self._triggers,
        )
        for name, factory in TABS.items():
            self._tabs.addTab(factory(context), name)
        app = QApplication.instance()
        if app is not None:  # after the tabs, so a run is aborted before its stream closes
            app.aboutToQuit.connect(self._triggers.close)
            app.aboutToQuit.connect(self._hand.close)
        initial = INITIAL_TAB if runner is not None else BLANK_TAB
        if initial in TABS:
            self._tabs.setCurrentIndex(list(TABS).index(initial))
        self._tabs.currentChanged.connect(self._show_current_tab)
        self._message_bar = MessageBar()
        central = QWidget()
        central.setObjectName("page")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header)
        layout.addWidget(self._tabs, 1)
        layout.addWidget(self._message_bar)
        self.setCentralWidget(central)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        if self._runner is not None:
            self._runner.start()
        self._timer.start(interval_ms)

    @property
    def runner(self) -> SessionRunner | None:
        """Return the current session's runner, or None before a source is opened."""
        return self._runner

    @property
    def shown(self) -> int:
        """Return how many snapshots the window has shown."""
        return self._shown

    @property
    def header(self) -> Header:
        """Return the header."""
        return self._header

    @property
    def tabs(self) -> QTabWidget:
        """Return the tab widget."""
        return self._tabs

    @property
    def message_bar(self) -> MessageBar:
        """Return the message bar."""
        return self._message_bar

    @property
    def dataset(self) -> Path | None:
        """Return the dataset of the current recording or capture, or None."""
        return self._dataset

    @property
    def capturing(self) -> LslSpec | None:
        """Return the stream whose capture Stop or Discard can still end, or None."""
        return self._capture

    def open_source(self, source: SourceSpec | None) -> None:
        """Start a new session on ``source`` (None: the current source again from the start, at
        the current speed); the old session stops. Within a dataset the settings and model carry
        over; a recording of another dataset opens with that dataset's. Without a snapshot to
        carry over (none yet, or the session failed before its first), a dataset's source opens
        with the dataset's saved settings, never the defaults: the first save would write those
        over them. A capture running until then is finalized (Stop). With no session yet, None
        does nothing."""
        if source is None and self._source is None:
            return
        latest = self._latest()
        settings = DEFAULT_SETTINGS if latest is None else latest.settings
        model = None if latest is None or latest.model is None else latest.model.path
        dataset, task = self._dataset, self._task
        target = self._dataset if source is None else source_dataset(source)
        loaded = target is not None and (latest is None or target != self._dataset)
        if loaded:
            dataset = target
            try:
                config = load_config(dataset)
            except (OSError, ValueError) as error:
                label = (self._source if source is None else source).label
                self._show_error(f"Could not open {label}: {error}", latest)
                return
            if latest is not None:
                self._save_config(latest, force=True)
            settings, task = config.settings, config.task
            model = config.model_file(dataset)
        if source is None:
            progress = None if latest is None else latest.stream.progress
            source = (
                self._source
                if progress is None
                else replace(self._source, speed=progress.speed, start_seconds=0.0, paused=False)
            )
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            runner = self._opener(source, settings, model=model)
        except (OSError, ValueError) as error:
            self._show_error(f"Could not open {source.label}: {error}", latest)
            return
        finally:
            QApplication.restoreOverrideCursor()
        old, self._runner, self._source = self._runner, runner, source
        captured, self._capture = self._capture, source if isinstance(source, LslSpec) else None
        if loaded:
            self._dataset, self._task, self._saved = dataset, task, None
        self._app_message = None
        self._seen = None
        self._frozen = None
        if old is not None:
            old.stop()
        if captured is not None:
            self._finish(captured, latest)
        runner.start()

    def stop_capture(self) -> None:
        """Close the stream, finalize its capture into the recording and open that, at its end."""
        spec, self._capture = self._capture, None
        if spec is None:
            return
        latest = self._runner.latest
        self._runner.stop()
        recording = self._finish(spec, latest)
        if recording is not None:
            end = 0.0 if latest is None or latest.capture is None else latest.capture.seconds
            self.open_source(FileSpec(str(recording), start_seconds=end))
        self._seen = None
        self._tick()

    def discard_capture(self) -> None:
        """Close the stream and delete its capture, so the run stays free."""
        spec, self._capture = self._capture, None
        if spec is None:
            return
        latest = self._runner.latest
        self._runner.stop()
        name = Path(spec.recording).name
        try:
            discard_capture(spec.recording)
        except OSError as error:
            self._show_error(f"Could not delete the capture of {name}: {error}", latest)
        else:
            self._show_message(f"Capture of {name} discarded", Status.GOOD, latest)
        self._seen = None
        self._tick()

    def freeze(self, on: bool) -> None:
        """Keep the current live snapshot for analysis tabs while acquisition continues."""
        if not isinstance(self._source, LslSpec):
            return
        self._frozen = self._runner.latest if on else None
        self._seen = None
        self._tick()

    def show_tab(self, name: str) -> None:
        """Select the tab named ``name``."""
        for index in range(self._tabs.count()):
            if self._tabs.tabText(index) == name:
                self._tabs.setCurrentIndex(index)
                return

    def seek(self, position_seconds: float) -> None:
        """Move the replay to ``position_seconds``.

        Forward: ``Seek``, so the session processes every sample up to it fast. Back (or when the
        session thread died): a new session replays the file up to it at the current speed and
        pause state, so nothing after it is known. Only a file replay seeks.
        """
        latest = self._latest()
        progress = None if latest is None else latest.stream.progress
        match self._source:
            case FileSpec() if progress is not None:
                if self._runner.running and position_seconds > progress.position_seconds:
                    self._submit(Seek(position_seconds))
                    return
                self.open_source(
                    replace(
                        self._source,
                        speed=progress.speed,
                        start_seconds=position_seconds,
                        paused=progress.paused,
                    )
                )
            case _:
                return

    def closeEvent(self, event: QCloseEvent) -> None:
        self._timer.stop()
        if self._runner is None:
            super().closeEvent(event)
            return
        latest = self._runner.latest
        if latest is not None:
            self._save_config(latest, force=True)
        self._runner.stop()
        if self._capture is not None:
            self._finish(self._capture, latest)
            self._capture = None
        super().closeEvent(event)

    def _submit(self, command: Command) -> None:
        if self._runner is not None:
            self._runner.submit(command)

    def _latest(self) -> Snapshot | None:
        return None if self._runner is None else self._runner.latest

    def _tick(self) -> None:
        runner = self._runner
        if runner is None:
            self._hand.follow(None)
            return
        seen = (id(runner), runner.sequence, runner.error)
        if seen == self._seen:
            return
        snapshot = runner.latest
        if snapshot is None:
            return
        self._seen = seen
        self._follow_hand(snapshot)
        self._pairs.follow(pairs(snapshot.source.channels))
        frozen_at = None if self._frozen is None else (self._frozen.stream.newest_time or 0.0)
        dataset = None if self._dataset is None else self._dataset.name
        self._header.update_view(
            header_view(
                snapshot, runner.error, frozen_at, dataset, capturing=self._capture is not None
            )
        )
        self._save_config(snapshot)
        self._message_bar.update_view(self._message(snapshot))
        self._current_tab().update_snapshot(self._tab_snapshot(snapshot))
        self._shown += 1

    def _follow_hand(self, snapshot: Snapshot) -> None:
        """Order the hand from ``snapshot``; say so when it connects or is lost."""
        self._hand.follow(snapshot)
        news = self._hand.news()
        if news is not None:
            text, good = news
            self._show_message(text, Status.GOOD if good else Status.BAD, snapshot)

    def _save_config(self, snapshot: Snapshot, *, force: bool = False) -> None:
        """Write the dataset's config when the settings or the model changed since the last save
        (or always, with ``force``). The first snapshot of a session is what was loaded."""
        if self._dataset is None or self._task is None:
            return
        model = _model_name(snapshot, self._dataset)
        saved = self._saved
        self._saved = (snapshot.settings, model)
        if not force and (saved is None or (saved[0] is snapshot.settings and saved[1] == model)):
            return
        try:
            save_config(self._dataset, DatasetConfig(self._task, snapshot.settings, model))
        except OSError as error:
            self._show_error(f"Could not save {self._dataset.name}'s settings: {error}", snapshot)

    def _finish(self, spec: LslSpec, latest: Snapshot | None) -> Path | None:
        """Finalize the capture of the closed stream ``spec``; return the recording, or None
        (and say why) when that fails."""
        markers = None if latest is None else latest.settings.markers
        try:
            return finish_capture(spec.recording, age=spec.age, markers=markers)
        except (OSError, ValueError) as error:
            logger.exception("Finalizing the capture of %s", spec.recording)
            self._show_error(
                f"Could not finalize {Path(spec.recording).name}: {error}; the capture stays in "
                "sourcedata/nirsight",
                latest,
            )
            return None

    def _show_error(self, text: str, latest: Snapshot | None) -> None:
        self._show_message(text, Status.BAD, latest)

    def _show_message(self, text: str, status: Status, latest: Snapshot | None) -> None:
        number = 0 if latest is None or not latest.messages else latest.messages[-1].number
        self._app_message = MessageView(number, status, text, "", (text,))
        self._message_bar.update_view(self._app_message)

    def _message(self, snapshot: Snapshot) -> MessageView | None:
        """Return the newest session message, or the app's own until a newer one comes."""
        message = message_view(snapshot)
        app = self._app_message
        if app is not None and (message is None or message.number <= app.number):
            return app
        self._app_message = None
        return message

    def _current_tab(self) -> Tab:
        return self._tabs.currentWidget()

    def _tab_snapshot(self, latest: Snapshot) -> Snapshot:
        return self._frozen if self._frozen is not None and self._current_tab().freezes else latest

    def _show_current_tab(self) -> None:
        snapshot = self._latest()
        if snapshot is not None:
            self._pairs.follow(pairs(snapshot.source.channels))
            self._current_tab().update_snapshot(self._tab_snapshot(snapshot))


def _model_name(snapshot: Snapshot, dataset: Path) -> str | None:
    """Return the name of the dataset model in use, or None (none, stopped, or from elsewhere)."""
    model = snapshot.model
    if model is None or model.state is ModelState.STOPPED:
        return None
    path = Path(model.path)
    return path.stem if path.absolute() == model_path(dataset, path.stem).absolute() else None


def apply_theme(app: QApplication, tokens: Tokens = TOKENS) -> None:
    """Give ``app`` Fusion, the dark palette, the theme's body font and its stylesheet."""
    app.setStyle("Fusion")
    app.setProperty("fnirsThemeTokens", tokens)
    palette = app.style().standardPalette()
    roles = {
        QPalette.ColorRole.Window: tokens.bg_page,
        QPalette.ColorRole.WindowText: tokens.text,
        QPalette.ColorRole.Base: tokens.bg_card,
        QPalette.ColorRole.AlternateBase: tokens.bg_input,
        QPalette.ColorRole.Text: tokens.text,
        QPalette.ColorRole.Button: tokens.bg_input,
        QPalette.ColorRole.ButtonText: tokens.text,
        QPalette.ColorRole.BrightText: tokens.text,
        QPalette.ColorRole.ToolTipBase: tokens.bg_popup,
        QPalette.ColorRole.ToolTipText: tokens.text,
        QPalette.ColorRole.Highlight: tokens.bg_selected,
        QPalette.ColorRole.HighlightedText: tokens.text,
        QPalette.ColorRole.PlaceholderText: tokens.text_muted,
        QPalette.ColorRole.Link: tokens.focus,
        QPalette.ColorRole.LinkVisited: tokens.text_secondary,
        QPalette.ColorRole.Accent: tokens.focus,
        QPalette.ColorRole.Light: tokens.border,
        QPalette.ColorRole.Mid: tokens.divider,
        QPalette.ColorRole.Dark: tokens.bg_page,
        QPalette.ColorRole.Shadow: tokens.bg_page,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(tokens.text_muted))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, QColor(tokens.bg_input)
    )
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Accent, QColor(tokens.border))
    app.setPalette(palette)
    app.setFont(font(tokens.body_px))
    app.setStyleSheet(stylesheet(tokens))


def run_app(folders: AppFolders) -> int:
    """Show the main window with no session and run the event loop; return its exit code."""
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow(None, None, folders)
    window.resize(*WINDOW_SIZE)
    window.show()
    return app.exec()
