"""The main window and the app: header, tabs and message bar, fed by a snapshot timer.

The window owns the session runner. Every ``interval_ms`` it shows the runner's newest snapshot in
the header, the message bar and the visible tab only, and skips ticks that bring nothing new.
Opening a source builds a new runner with the current settings and bundle, and stops the old one;
if the source can't be read the old session keeps running and the message bar says why. Closing
asks first when a tab has unsaved changes (a protocol being edited). A seek
forward goes to the running session; a seek back starts a new session that replays the file up to
the position, so nothing after it is known.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QColor, QCursor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.header import APP_TITLE, Header
from fnirs_analyses.app.saved_presets import SavedPresets
from fnirs_analyses.app.selection import SharedPairs
from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs.base import AppFolders, Tab, TabContext
from fnirs_analyses.app.theme import TOKENS, Tokens, stylesheet
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.header import header_view
from fnirs_analyses.app.views.messages import MessageView, message_view
from fnirs_analyses.app.widgets.labels import font
from fnirs_analyses.app.widgets.message_bar import MessageBar
from fnirs_analyses.app.widgets.outlined import TabBar
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.session.commands import Command, Seek
from fnirs_analyses.session.factory import FileSpec, LslSpec, SourceSpec, open_session
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.settings import DEFAULT_SETTINGS
from fnirs_analyses.session.snapshot import Snapshot

INITIAL_TAB = "Classify"
WINDOW_SIZE = (1440, 960)


def confirm_close(parent: QWidget, text: str) -> bool:
    """Return whether the user closes the window anyway after ``text`` (what would be lost)."""
    box = QMessageBox(QMessageBox.Icon.Warning, APP_TITLE, text, parent=parent)
    close = box.addButton("Close without saving", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    return box.clickedButton() is close


class MainWindow(QMainWindow):
    """Header, tabs (each a sidebar and a scrolling main column) and message bar.

    A ``interval_ms`` timer shows the newest snapshot in the header, the message bar and the
    visible tab only. Starts ``runner`` and stops it on close. ``opener`` builds a runner for
    ``open_source``; tests pass a fake.
    """

    def __init__(
        self,
        runner: SessionRunner,
        source: SourceSpec,
        folders: AppFolders,
        *,
        opener: Callable[..., SessionRunner] = open_session,
        interval_ms: int = 100,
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
        self._header = Header(
            self._submit, restart=lambda: self.open_source(None), seek=self.seek, freeze=self.freeze
        )
        self._tabs = QTabWidget()
        self._tabs.setTabBar(TabBar())
        self._pairs = SharedPairs(self)
        self._presets = SavedPresets(folders.presets, self)
        self._presets.changed.connect(self._presets_changed)
        self._tabs.tabBar().setDrawBase(False)
        context = TabContext(
            self._submit,
            self.open_source,
            lambda: self._source,
            folders,
            pairs=self._pairs,
            presets=self._presets,
            show_tab=self.show_tab,
        )
        for name, factory in TABS.items():
            self._tabs.addTab(factory(context), name)
        if INITIAL_TAB in TABS:
            self._tabs.setCurrentIndex(list(TABS).index(INITIAL_TAB))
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
        self._runner.start()
        self._timer.start(interval_ms)

    @property
    def runner(self) -> SessionRunner:
        """Return the current session's runner."""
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
    def presets(self) -> SavedPresets:
        """Return the saved presets the header and the Pipeline tab share."""
        return self._presets

    @property
    def message_bar(self) -> MessageBar:
        """Return the message bar."""
        return self._message_bar

    def open_source(self, source: SourceSpec | None) -> None:
        """Start a new session on ``source`` (None: the current source again from the start, at
        the current speed) with the current settings and bundle; the old session stops."""
        latest = self._runner.latest
        settings = DEFAULT_SETTINGS if latest is None else latest.settings
        bundle = None if latest is None or latest.model is None else latest.model.path
        if source is None:
            progress = None if latest is None else latest.stream.progress
            source = (
                self._source
                if progress is None
                else replace(self._source, speed=progress.speed, start_seconds=0.0, paused=False)
            )
            if isinstance(source, LslSpec) and latest is not None:
                recording = latest.recording
                source = replace(
                    source,
                    record_to=(
                        recording.root
                        if recording is not None and recording.error is None
                        else None
                    ),
                )
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            runner = self._opener(source, settings, bundle=bundle)
        except (OSError, ValueError) as error:
            number = 0 if latest is None or not latest.messages else latest.messages[-1].number
            text = f"Could not open {source.label}: {error}"
            self._app_message = MessageView(number, Status.BAD, text, "", (text,))
            self._message_bar.update_view(self._app_message)
            return
        finally:
            QApplication.restoreOverrideCursor()
        old, self._runner, self._source = self._runner, runner, source
        self._app_message = None
        self._seen = None
        self._frozen = None
        old.stop()
        runner.start()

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
        latest = self._runner.latest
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
        tabs = [self._tabs.widget(index) for index in range(self._tabs.count())]
        lost = " ".join(text for tab in tabs if (text := tab.unsaved_changes()))
        if lost and not confirm_close(self, lost):
            event.ignore()
            return
        self._timer.stop()
        self._runner.stop()
        super().closeEvent(event)

    def _submit(self, command: Command) -> None:
        self._runner.submit(command)

    def _tick(self) -> None:
        runner = self._runner
        seen = (id(runner), runner.sequence, runner.error)
        if seen == self._seen:
            return
        snapshot = runner.latest
        if snapshot is None:
            return
        self._seen = seen
        self._pairs.follow(pairs(snapshot.source.channels))
        frozen_at = None if self._frozen is None else (self._frozen.stream.newest_time or 0.0)
        self._header.update_view(
            header_view(snapshot, runner.error, frozen_at, self._presets.presets)
        )
        self._message_bar.update_view(self._message(snapshot))
        self._current_tab().update_snapshot(self._tab_snapshot(snapshot))
        self._shown += 1

    def _presets_changed(self) -> None:
        """Show the saved presets in the header, even while no new snapshot comes."""
        self._seen = None
        self._tick()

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
        snapshot = self._runner.latest
        if snapshot is not None:
            self._pairs.follow(pairs(snapshot.source.channels))
            self._current_tab().update_snapshot(self._tab_snapshot(snapshot))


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


def run_app(runner: SessionRunner, source: SourceSpec, folders: AppFolders) -> int:
    """Show the main window on ``runner`` (not started) and run the event loop; return its exit
    code."""
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow(runner, source, folders)
    window.resize(*WINDOW_SIZE)
    window.show()
    return app.exec()
