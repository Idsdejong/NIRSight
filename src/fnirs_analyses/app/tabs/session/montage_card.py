"""Session montage combo, match count and file errors."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.montage import MontageView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.status import StatusIcon


class MontageCard(Card):
    """Render montage choices; the tab reads files and sends SetMontage."""

    chosen = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Montage", parent=parent)
        self._view: MontageView | None = None
        self._text = label(wrap=True)
        self.combo = ComboBox()
        self.combo.activated.connect(self.chosen)
        row = QHBoxLayout()
        self._icon = StatusIcon(14)
        self._match = label(px=TOKENS.small_px)
        row.addWidget(self._icon)
        row.addWidget(self._match, 1)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self._error = label(wrap=True)
        self.body.addWidget(self._text)
        self.body.addWidget(self.combo)
        self.body.addLayout(row)
        self.body.addWidget(self._note)
        self.body.addWidget(self._error)

    def update_view(self, view: MontageView) -> None:
        """Show positions from the source or a selectable file montage."""
        self._view = view
        self._text.setText(view.text)
        self.combo.setVisible(not view.from_source)
        with QSignalBlocker(self.combo):
            labels = [c.label for c in view.choices]
            if labels != [self.combo.itemText(k) for k in range(self.combo.count())]:
                self.combo.clear()
                self.combo.addItems(labels)
            self.combo.setCurrentIndex(view.selected)
        self._match.setText(view.match)
        self._icon.set_status(view.status)
        self._icon.setVisible(view.status is not None)
        self._note.setText(view.note)
        self._error.setText(view.error or "")
        self._error.setVisible(view.error is not None)
