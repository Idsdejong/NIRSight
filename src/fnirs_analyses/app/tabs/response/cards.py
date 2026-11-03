"""The Response cards: the map of the statistic, the Channels table with the ROI toggles and the
statistic per measure, and the event averages (one panel per condition, two per row when there
is room)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import LegendItem, TableView
from fnirs_analyses.app.views.montage import MapView
from fnirs_analyses.app.views.response.averages import AveragesView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.legend import Legend
from fnirs_analyses.app.widgets.montage_map import MontageMap
from fnirs_analyses.app.widgets.plot import Plot
from fnirs_analyses.app.widgets.table import Table

TWO_COLUMNS_PX = 760  # the panels sit two per row from this card width
TABLE_ROWS = 10  # the Channels table scrolls beyond this many rows, next to the map


class MapCard(Card):
    """The montage map of the statistic, its colour scale and what it shows; a click on a
    channel emits its pair."""

    channel_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Map", parent=parent)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)
        self.map = MontageMap()
        self.body.addWidget(self.map)
        legend_row = QHBoxLayout()
        self.legend = Legend()
        legend_row.addWidget(self.legend)
        legend_row.addStretch(1)
        self.body.addLayout(legend_row)
        self.map.channel_clicked.connect(self.channel_clicked.emit)

    def update_view(self, view: MapView, legend: tuple[LegendItem, ...], note: str) -> None:
        """Show the map, its legend and its note."""
        self._note.setText(note)
        self.map.update_view(view)
        self.legend.update_view(legend)
        self.legend.setVisible(view.layout is not None)


class AveragesCard(Card):
    """The event averages: a legend, a grid of panels and a muted line on excluded trials."""

    def __init__(self) -> None:
        super().__init__("Event averages")
        legend_row = QHBoxLayout()
        self.legend = Legend()
        legend_row.addWidget(self.legend)
        legend_row.addStretch(1)
        self.body.addLayout(legend_row)
        self._grid = QGridLayout()
        self._grid.setSpacing(TOKENS.card_gap // 2)
        self.body.addLayout(self._grid)
        self._x_label = label(tone="muted", px=TOKENS.small_px)
        self._x_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.addWidget(self._x_label)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)
        self.panels: list[Plot] = []
        self._columns = 1
        self._view: AveragesView | None = None

    @property
    def view(self) -> AveragesView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: AveragesView) -> None:
        """Show ``view``, reusing the panels while their number stays."""
        if view is self._view:
            return
        self._view = view
        self.legend.update_view(view.legend)
        self._x_label.setText(view.x_label)
        self._x_label.setVisible(bool(view.panels))
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))
        if len(self.panels) != len(view.panels):
            for panel in self.panels:
                self._grid.removeWidget(panel)
                panel.hide()
                panel.deleteLater()
            self.panels = []
            for _ in view.panels:
                panel = Plot()
                panel.setObjectName("")  # inside this card, not a card of its own
                panel.setFixedHeight(TOKENS.plot_height)
                self.panels.append(panel)
            self._place()
        for panel, part in zip(self.panels, view.panels, strict=True):
            panel.update_view(part)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        columns = 2 if event.size().width() >= TWO_COLUMNS_PX else 1
        if columns != self._columns:
            self._columns = columns
            self._place()

    def _place(self) -> None:
        for panel in self.panels:
            self._grid.removeWidget(panel)
        for index, panel in enumerate(self.panels):
            self._grid.addWidget(panel, index // self._columns, index % self._columns)
            panel.show()


class ChannelsCard(Card):
    """The Channels table; a click or Enter on a row emits its index."""

    row_activated = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Channels", parent=parent)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)
        self.table = Table(selectable=True, max_rows=TABLE_ROWS)
        self.body.addWidget(self.table)
        self.table.row_activated.connect(self.row_activated.emit)

    def update_view(self, table: TableView, note: str) -> None:
        """Show the table and its note."""
        self._note.setText(note)
        self.table.update_view(table)
