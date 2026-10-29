"""The quality sidebar: baseline provenance and read-only threshold fields."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLineEdit,
)

from fnirs_analyses.app.tabs.base import TabContext, sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.quality.sidebar import QualitySidebarView
from fnirs_analyses.app.widgets.labels import label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton


class QualitySidebar(QFrame):
    """Show threshold values and a direct link to Session's baseline controls."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        column = sidebar_layout(self)
        column.addWidget(section_label("Flags from"))
        self._from = label(wrap=True)
        column.addWidget(self._from)
        self.change = QPushButton("Change in Session")
        self.change.setProperty("link", True)
        self.change.clicked.connect(lambda: context.show_tab("Session"))
        column.addWidget(self.change)
        self._flags_note = label(tone="muted", wrap=True, px=TOKENS.small_px)
        column.addWidget(self._flags_note)
        column.addWidget(section_label("Thresholds"))
        self._thresholds = QGridLayout()
        self.fields: list[QLineEdit] = []
        self._terms = []
        for row in range(4):
            term = label(tone="secondary", px=TOKENS.small_px)
            field = QLineEdit()
            field.setReadOnly(True)
            field.setFixedWidth(70)
            self._thresholds.addWidget(term, row, 0)
            self._thresholds.addWidget(field, row, 1)
            self._terms.append(term)
            self.fields.append(field)
        column.addLayout(self._thresholds)
        self._sci_note = label(tone="muted", wrap=True, px=TOKENS.small_px)
        self._exclusion_note = label(tone="muted", wrap=True, px=TOKENS.small_px)
        column.addWidget(self._sci_note)
        column.addWidget(self._exclusion_note)
        column.addStretch(1)
        self._view: QualitySidebarView | None = None

    def update_view(self, view: QualitySidebarView) -> None:
        """Show flag provenance, frozen thresholds and explanatory notes."""
        if view == self._view:
            return
        self._view = view
        self._from.setText(view.flags_from)
        self._flags_note.setText(view.flags_note)
        self._sci_note.setText(view.sci_note)
        self._exclusion_note.setText(view.exclusion_note)
        for term, field, definition in zip(self._terms, self.fields, view.thresholds, strict=True):
            term.setText(definition.term)
            field.setText(definition.text)
