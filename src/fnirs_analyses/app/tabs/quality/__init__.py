"""Quality tab: fixed flags, current coupling and selection shared with Signals."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.quality.sidebar import QualitySidebar
from fnirs_analyses.app.views.pairs import toggle
from fnirs_analyses.app.views.quality import QualityView, quality_view
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.table import Table
from fnirs_analyses.app.widgets.tile import Tile
from fnirs_analyses.session.snapshot import Snapshot


class QualityTab(Tab):
    """Render quality and toggle a pair on click or Enter without leaving the tab."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._pairs = context.pairs
        self._snapshot: Snapshot | None = None
        self._view: QualityView | None = None
        self.sidebar = QualitySidebar(context)
        column = page_layout(self, self.sidebar)
        row, self._context = title_row("Signal quality")
        self._context.setWordWrap(True)
        row.setStretch(1, 1)
        row.setStretch(2, 0)
        column.addLayout(row)
        counts = QHBoxLayout()
        self.tiles = [Tile() for _ in range(3)]
        for tile in self.tiles:
            tile.hide()
            counts.addWidget(tile)
        column.addLayout(counts)
        self.channels = Card("Channels")
        self._note = label(tone="muted", wrap=True)
        self.channels.body.addWidget(self._note)
        self.table = Table(selectable=True)
        self.channels.body.addWidget(self.table)
        column.addWidget(self.channels)
        column.addStretch(1)
        self.table.row_activated.connect(self._activate)
        self._pairs.changed.connect(self._selection_changed)

    @property
    def view(self) -> QualityView | None:
        """Return the view shown."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Hold and render the latest visible snapshot."""
        self._snapshot = snapshot
        self._render()

    def _render(self) -> None:
        if self._snapshot is None:
            return
        view = quality_view(self._snapshot, self._pairs.selection)
        if view == self._view:
            return
        self._view = view
        self.sidebar.update_view(view.sidebar)
        self._context.setText(view.context)
        for index, tile in enumerate(self.tiles):
            tile.setVisible(view.counts is not None)
            if view.counts is not None:
                tile.update_view(view.counts[index])
        self._note.setText(view.note)
        self.table.update_view(view.table)

    def _activate(self, row: int) -> None:
        if self._view is not None and 0 <= row < len(self._view.row_pairs):
            self._pairs.set(toggle(self._pairs.selection, self._view.row_pairs[row]))

    def _selection_changed(self) -> None:
        if self.isVisible():
            self._render()
