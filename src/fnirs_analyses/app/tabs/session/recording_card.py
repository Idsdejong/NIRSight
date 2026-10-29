"""The recording checkbox, folder picker and live recording status."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLineEdit,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.recording import RecordingView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.status import StatusIcon


class RecordingCard(Card):
    """Render recording preferences and progress; actions are handled by SessionTab."""

    toggled = Signal(bool)
    choose = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Recording", parent=parent)
        self.checkbox = QCheckBox("Record this session")
        self.checkbox.clicked.connect(self.toggled)
        self.folder = QLineEdit()
        self.folder.setReadOnly(True)
        self.folder.setFont(font(TOKENS.small_px, mono=True))
        self.choose_button = QPushButton("Choose…")
        self.choose_button.clicked.connect(self.choose)
        self._folder_row = QWidget()
        row = QHBoxLayout(self._folder_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.folder, 1)
        row.addWidget(self.choose_button)
        self._icon = StatusIcon(14)
        self._text = label(wrap=True)
        state = QHBoxLayout()
        state.addWidget(self._icon)
        state.addWidget(self._text, 1)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self.checkbox)
        self.body.addWidget(self._folder_row)
        self.body.addLayout(state)
        self.body.addWidget(self._note)

    def update_view(self, view: RecordingView) -> None:
        """Show live recording or the file replay explanation."""
        self.checkbox.setVisible(view.offered)
        self._folder_row.setVisible(view.offered)
        with QSignalBlocker(self.checkbox):
            self.checkbox.setChecked(view.checked)
        self.folder.setText(view.folder)
        self.folder.setToolTip(view.folder)
        self.choose_button.setEnabled(view.can_choose)
        self._text.setText(view.text)
        self._icon.set_status(view.status)
        self._icon.setVisible(view.status is not None)
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))
