"""The protocol card: the protocol file combo, why the chosen file can't be used, the protocol's
table, the unlabelled values and a note. Read-only until protocol editing is built."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import ProtocolView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.status import StatusList
from fnirs_analyses.app.widgets.table import Table


class ProtocolCard(Card):
    """The protocol card, rendering a ``ProtocolView``; ``chosen`` carries the index of the
    choice the user picked."""

    chosen = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            "Protocol",
            "Names, roles and groups for trigger values · dataset-specific",
            parent=parent,
        )
        field = QVBoxLayout()
        field.setSpacing(4)
        field.addWidget(label("Protocol file", tone="secondary", px=TOKENS.small_px))
        self._combo = ComboBox()
        self._combo.activated.connect(self.chosen.emit)
        field.addWidget(self._combo)
        self.body.addLayout(field)
        self._error = StatusList()
        self.body.addWidget(self._error)
        self._table = Table()
        self.body.addWidget(self._table)
        self._unlabelled = label(tone="secondary", px=TOKENS.small_px)
        self.body.addWidget(self._unlabelled)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)
        self.body.addStretch(1)
        self._view: ProtocolView | None = None

    @property
    def combo(self) -> ComboBox:
        """Return the protocol combo, for tests."""
        return self._combo

    @property
    def table(self) -> Table:
        """Return the protocol table, for tests."""
        return self._table

    @property
    def error(self) -> StatusList:
        """Return the error line, for tests."""
        return self._error

    def update_view(self, view: ProtocolView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        refill = self._view is None or view.choices != self._view.choices
        self._view = view
        with QSignalBlocker(self._combo):
            if refill:
                self._combo.clear()
                self._combo.addItems([choice.label for choice in view.choices])
            self._combo.setCurrentIndex(view.selected)
        self._error.setVisible(view.error is not None)
        if view.error is not None:
            self._error.update_view((view.error,))
        self._table.setVisible(view.table is not None)
        if view.table is not None:
            self._table.update_view(view.table)
        self._unlabelled.setText(view.unlabelled)
        self._unlabelled.setVisible(bool(view.unlabelled))
        self._note.setText(view.note)

    def reset_selection(self) -> None:
        """Select the session's protocol again, after a choice that changed nothing."""
        if self._view is not None:
            with QSignalBlocker(self._combo):
                self._combo.setCurrentIndex(self._view.selected)
