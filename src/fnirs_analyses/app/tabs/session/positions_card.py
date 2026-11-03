"""The Session Positions card: the source's positions on the montage map with each channel's
distance, where they come from, From file… to set them from an ``optodes.tsv`` and Edit on map…
to correct their distances."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.positions import PositionsView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.montage_map import MontageMap
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton

NOTE = (
    "Positions belong to the subject: saving replaces its optodes.tsv for all of its runs, and "
    "the session recomputes Hb at once, also during a capture."
)


class PositionsCard(Card):
    """Render a ``PositionsView``; ``from_file`` asks for a file to set the positions from,
    ``edit`` for the editor."""

    from_file = Signal()
    edit = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Positions", parent=parent)
        self.body.setSpacing(8)
        self._view: PositionsView | None = None
        self.origin = label(px=TOKENS.small_px, wrap=True)
        self.missing = label(px=TOKENS.small_px, wrap=True)
        self.missing.setStyleSheet(f"color: {TOKENS.warning};")
        self.map = MontageMap()
        self.from_file_button = QPushButton("From file…")
        self.from_file_button.clicked.connect(self.from_file)
        self.edit_button = QPushButton("Edit on map…")
        self.edit_button.clicked.connect(self.edit)
        self.edit_note = label(tone="muted", px=TOKENS.small_px)
        actions = QHBoxLayout()
        actions.addWidget(label(NOTE, tone="muted", px=TOKENS.small_px, wrap=True), 1)
        actions.addWidget(self.edit_note)
        actions.addWidget(self.from_file_button)
        actions.addWidget(self.edit_button)
        self.body.addWidget(self.origin)
        self.body.addWidget(self.missing)
        self.body.addWidget(self.map)
        self.body.addLayout(actions)

    @property
    def view(self) -> PositionsView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: PositionsView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.origin.setText(view.origin)
        self.missing.setText(view.missing)
        self.missing.setVisible(bool(view.missing))
        self.map.update_view(view.map)
        self.edit_button.setEnabled(view.can_edit)
        self.edit_note.setText(view.edit_note)
        self.edit_note.setVisible(bool(view.edit_note))
