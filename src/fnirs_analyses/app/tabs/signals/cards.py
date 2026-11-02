"""The Signals tab's marker history and stream diagnostics cards."""

from __future__ import annotations

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.signals.markers import MarkersView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.definitions import Definitions
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.table import Table


class MarkersCard(Card):
    """Render the latest marker values and their names."""

    def __init__(self) -> None:
        super().__init__("Markers")
        self._context_text = label(tone="muted", wrap=True)
        self.table = Table()
        self._empty = label(tone="muted")
        self.body.addWidget(self._context_text)
        self.body.addWidget(self.table)
        self.body.addWidget(self._empty)
        self.view: MarkersView | None = None

    def update_view(self, view: MarkersView) -> None:
        """Show marker provenance and the table or empty state."""
        if view == self.view:
            return
        self.view = view
        self._context_text.setText(view.context)
        self._empty.setText(view.empty)
        self._empty.setVisible(bool(view.empty))
        self.table.setVisible(view.table is not None)
        if view.table is not None:
            self.table.update_view(view.table)


class StreamCard(Card):
    """Render one definition per stream diagnostic."""

    def __init__(self) -> None:
        super().__init__("Stream")
        self.definitions = Definitions()
        self.body.addWidget(self.definitions)

    def update_view(self, view: tuple[Definition, ...]) -> None:
        """Show formatted stream diagnostics."""
        self.definitions.update_view(view)
