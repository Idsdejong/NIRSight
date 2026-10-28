"""The Checks card: status lines and a muted note."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.checks import ChecksView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.status import StatusList


class ChecksCard(Card):
    """The Checks card, rendering a ``ChecksView``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Checks", parent=parent)
        self._lines = StatusList()
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._lines)
        self.body.addWidget(self._note)
        self.body.addStretch(1)
        self._view: ChecksView | None = None

    @property
    def lines(self) -> StatusList:
        """Return the status lines, for tests."""
        return self._lines

    def update_view(self, view: ChecksView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._lines.update_view(view.lines)
        self._note.setText(view.note)
