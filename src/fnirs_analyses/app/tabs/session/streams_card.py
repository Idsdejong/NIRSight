"""Network stream discovery, the new recording a stream is captured into, and Connect."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.session.target_fields import TargetFields
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.streams import CAPTURE_NOTE, StreamsView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.table import Table
from fnirs_analyses.session.dataset import SubjectFacts


class StreamsCard(Card):
    """Render discovered streams and the new recording's fields; selecting a stream changes app
    choices only. Connect is enabled once streams are chosen and the recording can be made."""

    discover = Signal()
    chosen = Signal(int)
    connect_requested = Signal()

    def __init__(
        self, facts: Callable[[Path, str], SubjectFacts], parent: QWidget | None = None
    ) -> None:
        super().__init__("Streams", parent=parent)
        self._view: StreamsView | None = None
        self._context_label = label(tone="muted", wrap=True)
        self.discover_button = QPushButton("Discover")
        self.discover_button.clicked.connect(self.discover)
        row = QHBoxLayout()
        row.addWidget(self._context_label, 1)
        row.addWidget(self.discover_button)
        self.table = Table(selectable=True)
        self.table.row_activated.connect(self.chosen)
        self.fields = TargetFields(facts)
        self.fields.changed.connect(self._enable)
        self.connect_button = QPushButton("Connect")
        self.connect_button.clicked.connect(self.connect_requested)
        actions = QHBoxLayout()
        actions.addWidget(label(CAPTURE_NOTE, tone="muted", px=TOKENS.small_px, wrap=True), 1)
        actions.addWidget(self.connect_button)
        self.body.addLayout(row)
        self.body.addWidget(self.table)
        self.body.addWidget(self.fields)
        self.body.addLayout(actions)

    def update_view(self, view: StreamsView) -> None:
        """Show results and whether Connect can start."""
        self._view = view
        self._context_label.setText(view.context)
        self.discover_button.setEnabled(not view.discovering)
        self.table.update_view(view.table)
        self._enable()

    def _enable(self) -> None:
        enabled = self._view is not None and self._view.enabled and self.fields.view.ready
        self.connect_button.setEnabled(enabled)
