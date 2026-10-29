"""Filterable checkable pair list with filtered All/None actions and stable swatches."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pairs import matching
from fnirs_analyses.app.views.signals.sidebar import PairRow
from fnirs_analyses.app.widgets.brushes import gradient_brush
from fnirs_analyses.app.widgets.labels import font
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton


def _swatch(color: str | None) -> QIcon:
    pixmap = QPixmap(14, 14)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color or TOKENS.text_muted), 1))
    painter.setBrush(QColor(color) if color else Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(1, 1, 11, 11, 2, 2)
    painter.end()
    return QIcon(pixmap)


class PairList(QWidget):
    """Render pair rows and emit requested checks or bulk changes for the visible filter."""

    toggled = Signal(str, bool)
    bulk = Signal(tuple, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter, e.g. S2_")
        layout.addWidget(self.filter)
        row = QHBoxLayout()
        self.all = QPushButton("All")
        self.none = QPushButton("None")
        for button in (self.all, self.none):
            button.setProperty("compact", True)
            row.addWidget(button)
        layout.addLayout(row)
        self.list = QListWidget()
        self.list.setFont(font(mono=True))
        self.list.setMinimumHeight(160)
        self.list.setUniformItemSizes(True)
        layout.addWidget(self.list, 1)
        self._rows: tuple[PairRow, ...] = ()
        self.filter.textChanged.connect(self._filter)
        self.list.itemChanged.connect(self._checked)
        self.all.clicked.connect(lambda: self.bulk.emit(self._filtered(), True))
        self.none.clicked.connect(lambda: self.bulk.emit(self._filtered(), False))

    def update_view(self, rows: Sequence[PairRow]) -> None:
        """Render rows without emitting user checks or resetting the filter and scroll."""
        rows = tuple(rows)
        if rows == self._rows:
            return
        with QSignalBlocker(self.list):
            if tuple(row.pair for row in rows) != tuple(row.pair for row in self._rows):
                self.list.clear()
                for row in rows:
                    item = QListWidgetItem(row.pair, self.list)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setSizeHint(QSize(0, TOKENS.compact_height))
            for index, row in enumerate(rows):
                item = self.list.item(index)
                item.setCheckState(
                    Qt.CheckState.Checked if row.selected else Qt.CheckState.Unchecked
                )
                item.setIcon(_swatch(row.color))
                item.setBackground(
                    gradient_brush(TOKENS.pair_gradient) if row.selected else QBrush()
                )
        self._rows = rows
        self._filter()

    def _filtered(self) -> tuple[str, ...]:
        return matching(tuple(row.pair for row in self._rows), self.filter.text())

    def _filter(self) -> None:
        visible = set(self._filtered())
        for index, row in enumerate(self._rows):
            self.list.item(index).setHidden(row.pair not in visible)

    def _checked(self, item: QListWidgetItem) -> None:
        self.toggled.emit(item.text(), item.checkState() == Qt.CheckState.Checked)
