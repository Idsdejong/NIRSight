"""Network stream discovery and deliberate connection controls."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QWidget,
)

from fnirs_analyses.app.views.session.streams import StreamsView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.table import Table


class StreamsCard(Card):
    """Render discovered streams; selecting one changes app choices only."""

    discover = Signal()
    chosen = Signal(int)
    connect_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Streams", parent=parent)
        self._context_label = label(tone="muted", wrap=True)
        self.discover_button = QPushButton("Discover")
        self.discover_button.clicked.connect(self.discover)
        row = QHBoxLayout()
        row.addWidget(self._context_label, 1)
        row.addWidget(self.discover_button)
        self.table = Table(selectable=True)
        self.table.row_activated.connect(self.chosen)
        self.connect_button = QPushButton("Connect")
        self.connect_button.clicked.connect(self.connect_requested)
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.connect_button)
        self.body.addLayout(row)
        self.body.addWidget(self.table)
        self.body.addLayout(actions)

    def update_view(self, view: StreamsView) -> None:
        """Show results and the current Connect or Reconnect action."""
        self._context_label.setText(view.context)
        self.discover_button.setEnabled(not view.discovering)
        self.table.update_view(view.table)
        self.connect_button.setText(view.button)
        self.connect_button.setEnabled(view.enabled)
