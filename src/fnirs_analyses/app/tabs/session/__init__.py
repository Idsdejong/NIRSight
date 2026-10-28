"""The Session tab: a sidebar with the source and what it provides, then the protocol, montage,
baseline and recording cards and Restart (ui.md "Session").

The protocol and the baseline rule apply to the running session at once (``SetProtocol``,
``SetBaselineRule``). Open… and Restart start a new session through ``TabContext.open_source``;
the window carries the protocol, baseline rule, view preset and bundle over.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.protocol_files import ProtocolFile, find_protocols, read_protocol
from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.session.cards import BaselineCard, MontageCard, RecordingCard
from fnirs_analyses.app.tabs.session.protocol_card import ProtocolCard
from fnirs_analyses.app.tabs.session.sidebar import SourceSidebar
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import CONTEXT, TITLE, ChoiceKind, SessionView, session_view
from fnirs_analyses.app.widgets.labels import SEMIBOLD, font, label
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.session.commands import SetProtocol
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.snapshot import Snapshot

CARDS_BREAKPOINT_PX = 920  # the protocol card and the other cards side by side from this width
RECORDING_FILTER = "Recordings (*.nirs *.snirf)"
PROTOCOL_FILTER = "Protocols (*.json)"


def choose_recording(parent: QWidget, start: Path) -> str:
    """Return the recording the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Open recording", str(start), RECORDING_FILTER)[0]


def choose_protocol_file(parent: QWidget, start: Path) -> str:
    """Return the protocol file the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Protocol file", str(start), PROTOCOL_FILTER)[0]


class SessionTab(Tab):
    """The Session tab, rendering a ``SessionView``.

    The protocol files are listed when the tab is built and whenever one is chosen; a chosen file
    is read again, and if it can't be used the card says why and the session keeps its protocol.
    """

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._context = context
        self._protocols = find_protocols(context.folders.protocols)
        self._protocol_error: str | None = None
        self._snapshot: Snapshot | None = None
        self._view: SessionView | None = None
        self.sidebar = SourceSidebar()
        column = page_layout(self, self.sidebar)
        row, _ = title_row(TITLE, CONTEXT)
        column.addLayout(row)
        self.protocol = ProtocolCard()
        self.montage = MontageCard()
        self.baseline = BaselineCard(context.submit)
        self.recording = RecordingCard()
        self.cards = ResponsiveRow(CARDS_BREAKPOINT_PX, TOKENS.card_gap)
        self.cards.add(self.protocol, 4)
        self.cards.add(self._settings_column(), 3)
        column.addWidget(self.cards)
        column.addStretch(1)
        self.sidebar.open_button.clicked.connect(self._open)
        self.restart_button.clicked.connect(lambda: context.open_source(None))
        self.protocol.chosen.connect(self._choose_protocol)

    @property
    def view(self) -> SessionView | None:
        """Return the view shown."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Show ``snapshot``."""
        self._snapshot = snapshot
        self._show()

    def update_view(self, view: SessionView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.sidebar.update_view(view.source)
        self.protocol.update_view(view.protocol)
        self.montage.update_view(view.montage)
        self.baseline.update_view(view.baseline)
        self.recording.update_view(view.recording)
        self._restart_note.setText(view.restart_note)

    def _settings_column(self) -> QWidget:
        """Return the column of the montage, baseline and recording cards, and Restart."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.card_gap)
        for card in (self.montage, self.baseline, self.recording):
            layout.addWidget(card)
        restart = QHBoxLayout()
        restart.setSpacing(10)
        self.restart_button = QPushButton("Restart session")
        self.restart_button.setProperty("primary", True)
        self.restart_button.setFont(font(weight=SEMIBOLD))
        self._restart_note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        restart.addWidget(self.restart_button)
        restart.addWidget(self._restart_note, 1)
        layout.addLayout(restart)
        layout.addStretch(1)
        return widget

    def _show(self) -> None:
        if self._snapshot is None:
            return
        source = self._context.source()
        self.update_view(
            session_view(self._snapshot, source, self._protocols, self._protocol_error)
        )

    # actions

    def _open(self) -> None:
        path = choose_recording(self, self._context.folders.data)
        if not path:
            return
        progress = None if self._snapshot is None else self._snapshot.stream.progress
        speed = self._context.source().speed if progress is None else progress.speed
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            self._context.open_source(FileSpec(path, speed))
        finally:
            QApplication.restoreOverrideCursor()

    def _choose_protocol(self, index: int) -> None:
        choice = self._view.protocol.choices[index]
        match choice.kind:
            case ChoiceKind.NONE:
                self._use(None)
            case ChoiceKind.FILE:
                self._use_file(Path(choice.path))
            case ChoiceKind.OTHER:
                path = choose_protocol_file(self, self._context.folders.protocols)
                if path:
                    self._use_file(Path(path))
                else:
                    self.protocol.reset_selection()
            case ChoiceKind.IN_USE:
                pass

    def _use_file(self, path: Path) -> None:
        file = read_protocol(path)
        self._protocols = _with_file(self._protocols, file)
        if file.protocol is None:
            self._protocol_error = file.error
            self._show()
            self.protocol.reset_selection()
            return
        self._use(file.protocol)

    def _use(self, protocol: Protocol | None) -> None:
        self._protocol_error = None
        self._context.submit(SetProtocol(protocol))


def _with_file(files: tuple[ProtocolFile, ...], file: ProtocolFile) -> tuple[ProtocolFile, ...]:
    """Return ``files`` with ``file`` in place of the one with its path, or added and sorted."""
    others = tuple(other for other in files if other.path != file.path)
    return tuple(sorted((*others, file), key=lambda each: each.path.name))
