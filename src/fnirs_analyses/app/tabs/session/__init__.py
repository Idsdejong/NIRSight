"""The Session tab: a sidebar with the source and what it provides, then the protocol, montage,
baseline and recording cards (ui.md "Session").

The protocol and the baseline rule apply to the running session at once (``SetProtocol``,
``SetBaselineRule``); the protocol card's actions are carried out by ``ProtocolEditing``. Open…
starts a new session through ``TabContext.open_source``; the window carries the protocol, baseline
rule, view preset and bundle over. Restart is in the transport row.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.session.cards import BaselineCard, MontageCard, RecordingCard
from fnirs_analyses.app.tabs.session.protocol_card import ProtocolCard
from fnirs_analyses.app.tabs.session.protocol_editing import ProtocolEditing
from fnirs_analyses.app.tabs.session.sidebar import SourceSidebar
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import CONTEXT, TITLE, SessionView, session_view
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.snapshot import Snapshot

CARDS_BREAKPOINT_PX = 920  # the protocol card and the other cards side by side from this width
RECORDING_FILTER = "Recordings (*.nirs *.snirf)"


def choose_recording(parent: QWidget, start: Path) -> str:
    """Return the recording the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Open recording", str(start), RECORDING_FILTER)[0]


class SessionTab(Tab):
    """The Session tab, rendering a ``SessionView``.

    The protocol files are listed when the tab is built and whenever one is chosen or saved; a
    chosen file is read again, and if it can't be used the card says why and the session keeps its
    protocol.
    """

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._context = context
        self._editing = ProtocolEditing(context.submit, context.folders.protocols, self)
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
        self._connect_protocol()

    @property
    def view(self) -> SessionView | None:
        """Return the view shown."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Show ``snapshot``."""
        self._snapshot = snapshot
        self._editing.follow(snapshot.settings.protocol)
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

    def unsaved_changes(self) -> str:
        """Return which protocol has unsaved changes, or ``""``."""
        draft = self._editing.draft
        if draft is None or not self._editing.unsaved:
            return ""
        return f"Protocol {draft.name.strip() or 'unnamed'} has unsaved changes."

    def _settings_column(self) -> QWidget:
        """Return the column of the montage, baseline and recording cards."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.card_gap)
        for card in (self.montage, self.baseline, self.recording):
            layout.addWidget(card)
        layout.addStretch(1)
        return widget

    def _connect_protocol(self) -> None:
        card, editing = self.protocol, self._editing
        card.chosen.connect(self._choose_protocol)
        card.edited.connect(lambda edit: self._act(editing.edit, edit))
        card.new.connect(lambda: self._act(editing.new, self._trigger_values()))
        card.save.connect(lambda: self._act(editing.save))
        card.save_as.connect(lambda: self._act(editing.save_as))
        card.delete.connect(lambda: self._act(editing.delete))
        card.revert.connect(lambda: self._act(editing.revert))

    def _show(self) -> None:
        if self._snapshot is None:
            return
        editing = self._editing
        self.update_view(
            session_view(
                self._snapshot,
                self._context.source(),
                editing.files,
                editing.draft,
                editing.error,
            )
        )

    # actions

    def _open(self) -> None:
        path = choose_recording(self, self._context.folders.data)
        if not path:
            return
        progress = None if self._snapshot is None else self._snapshot.stream.progress
        speed = self._context.source().speed if progress is None else progress.speed
        self._context.open_source(FileSpec(path, speed))

    def _choose_protocol(self, index: int) -> None:
        if self._view is None:
            return
        changed = self._editing.choose(self._view.protocol.choices[index])
        self._show()
        if not changed:
            self.protocol.reset_selection()

    def _act(self, action: Callable[..., None], *args: object) -> None:
        action(*args)
        self._show()

    def _trigger_values(self) -> list[int]:
        triggers = () if self._snapshot is None else self._snapshot.triggers
        return [trigger.value for trigger in triggers]
