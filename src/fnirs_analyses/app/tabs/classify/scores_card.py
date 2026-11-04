"""The Scores card: three tiles, the per-second confusion table, the completed blocks and the
accuracy since onset, or one line saying why scoring is off; then the Behaviour section, with or
without scores."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.scores import BehaviourView, ScoresView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import MEDIUM, label
from fnirs_analyses.app.widgets.plot import Plot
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
        self._tile_row, self._tiles = _tile_row()
        self.body.addWidget(self._tile_row)
        self._table_row = ResponsiveRow(TABLE_ROW_BREAKPOINT_PX, 20)
        confusion, self._confusion_note, self._confusion = _section("Per second")
        blocks, self._blocks_note, self._blocks = _section("Completed blocks")
        self._table_row.add(confusion, 1)
        self._table_row.add(blocks, 2)
        self.body.addWidget(self._table_row)
        self._trials_section, self._trials_note, self._trials = _plot_section("Since onset")
        self.body.addWidget(self._trials_section)
        self._behaviour = BehaviourSection()
        self.body.addWidget(self._behaviour)
        self._view: ScoresView | None = None

    @property
    def tiles(self) -> list[Tile]:
        """Return the tiles, for tests."""
        return self._tiles

    @property
    def behaviour(self) -> BehaviourSection:
        """Return the Behaviour section, for tests."""
        return self._behaviour

    @property
    def trials(self) -> Plot:
        """Return the plot of the accuracy since onset, for tests."""
        return self._trials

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
        self._trials_section.setVisible(view.trials is not None)
        if view.trials is not None:
            self._trials.update_view(view.trials)
            self._trials_note.setText(view.trials_note)
        self._behaviour.setVisible(view.behaviour is not None)
        if view.behaviour is not None:
            self._behaviour.update_view(view.behaviour)


class BehaviourSection(QWidget):
    """The Behaviour section: a title with a muted note, three tiles and the per-class table."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        header, self._note = _header("Behaviour")
        layout.addLayout(header)
        tile_row, self._tiles = _tile_row()
        layout.addWidget(tile_row)
        self._table = Table()
        layout.addWidget(self._table)
        self._view: BehaviourView | None = None

    @property
    def tiles(self) -> list[Tile]:
        """Return the tiles, for tests."""
        return self._tiles

    @property
    def table(self) -> Table:
        """Return the per-class table, for tests."""
        return self._table

    def update_view(self, view: BehaviourView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._note.setText(view.note)
        for tile, tile_view in zip(self._tiles, view.tiles, strict=False):
            tile.update_view(tile_view)
        self._table.update_view(view.per_class)


def _tile_row() -> tuple[ResponsiveRow, list[Tile]]:
    row = ResponsiveRow(TILE_ROW_BREAKPOINT_PX, 12)
    tiles = [Tile() for _ in range(N_TILES)]
    for tile in tiles:
        row.add(tile)
    return row, tiles


def _header(title: str) -> tuple[QHBoxLayout, QLabel]:
    """Return a section header (a title, a muted note at the right) and its note label."""
    header = QHBoxLayout()
    header.addWidget(label(title, weight=MEDIUM))
    header.addStretch(1)
    note = label(tone="muted", px=TOKENS.small_px)
    header.addWidget(note)
    return header, note


def _plot_section(title: str) -> tuple[QWidget, QLabel, Plot]:
    """Return a plot section (a header, the plot), its note label and its plot."""
    section = QWidget()
    layout = QVBoxLayout(section)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    header, note = _header(title)
    layout.addLayout(header)
    plot = Plot()
    plot.setObjectName("")  # inside this card, not a card of its own
    layout.addWidget(plot)
    return section, note, plot


def _section(title: str) -> tuple[QWidget, QLabel, Table]:
    """Return a table section (a header, the table), its note label and its table."""
    section = QWidget()
    layout = QVBoxLayout(section)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    header, note = _header(title)
    layout.addLayout(header)
    table = Table()
    layout.addWidget(table)
    layout.addStretch(1)
    return section, note, table
