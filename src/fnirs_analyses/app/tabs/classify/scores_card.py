"""The Scores card: three tiles, the per-second confusion table and the completed blocks, or one
line saying why scoring is off."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.scores import ScoresView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import MEDIUM, label
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.app.widgets.table import Table
from fnirs_analyses.app.widgets.tile import Tile

TILE_ROW_BREAKPOINT_PX = 640
TABLE_ROW_BREAKPOINT_PX = 800
N_TILES = 3


class ScoresCard(Card):
    """The Scores card, rendering a ``ScoresView``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Scores so far", parent=parent)
        self.body.setSpacing(14)
        self._off = label(tone="muted", wrap=True)
        self.body.addWidget(self._off)
        self._tile_row = ResponsiveRow(TILE_ROW_BREAKPOINT_PX, 12)
        self._tiles = [Tile() for _ in range(N_TILES)]
        for tile in self._tiles:
            self._tile_row.add(tile)
        self.body.addWidget(self._tile_row)
        self._table_row = ResponsiveRow(TABLE_ROW_BREAKPOINT_PX, 20)
        confusion, self._confusion_note, self._confusion = _section("Per second")
        blocks, self._blocks_note, self._blocks = _section("Completed blocks")
        self._table_row.add(confusion, 1)
        self._table_row.add(blocks, 2)
        self.body.addWidget(self._table_row)
        self._view: ScoresView | None = None

    @property
    def tiles(self) -> list[Tile]:
        """Return the tiles, for tests."""
        return self._tiles

    def update_view(self, view: ScoresView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.set_context(view.up_to)
        self._off.setText(view.off or "")
        self._off.setVisible(view.off is not None)
        self._tile_row.setVisible(bool(view.tiles))
        for tile, tile_view in zip(self._tiles, view.tiles, strict=False):
            tile.update_view(tile_view)
        tables = view.confusion is not None and view.blocks is not None
        self._table_row.setVisible(tables)
        if tables:
            self._confusion.update_view(view.confusion)
            self._blocks.update_view(view.blocks)
            self._confusion_note.setText(view.confusion_note)
            self._blocks_note.setText(view.blocks_note)


def _section(title: str) -> tuple[QWidget, QWidget, Table]:
    """Return a table section (a title, a muted note at the right, the table), its note label and
    its table."""
    section = QWidget()
    layout = QVBoxLayout(section)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    header = QHBoxLayout()
    header.addWidget(label(title, weight=MEDIUM))
    header.addStretch(1)
    note = label(tone="muted", px=TOKENS.small_px)
    header.addWidget(note)
    layout.addLayout(header)
    table = Table()
    layout.addWidget(table)
    layout.addStretch(1)
    return section, note, table
