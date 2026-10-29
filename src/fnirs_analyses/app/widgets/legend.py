"""Shared legend: swatches, series bars and gradients."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import LegendItem
from fnirs_analyses.app.widgets.labels import label

SWATCH_PX = 12
GRADIENT_WIDTH_PX = 28
GRADIENT_HEIGHT_PX = 8


class LegendSwatch(QWidget):
    """A legend mark: a square swatch, a thin bar, or a wider bar through a gradient."""

    def __init__(self, item: LegendItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._item = item
        width = GRADIENT_WIDTH_PX if item.kind == "gradient" else SWATCH_PX
        self.setFixedSize(width, SWATCH_PX)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        colors = self._item.colors
        if self._item.kind == "gradient":
            top = (SWATCH_PX - GRADIENT_HEIGHT_PX) / 2
            gradient = QLinearGradient(0, 0, GRADIENT_WIDTH_PX, 0)
            for index, color in enumerate(colors):
                gradient.setColorAt(index / max(len(colors) - 1, 1), QColor(color))
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(0, top, GRADIENT_WIDTH_PX, GRADIENT_HEIGHT_PX), 2, 2)
        elif self._item.kind == "bar":
            painter.setBrush(QColor(colors[0]))
            painter.drawRoundedRect(QRectF(0, 4, SWATCH_PX, 4), 1, 1)
        else:
            painter.setBrush(QColor(colors[0]))
            painter.drawRoundedRect(QRectF(0, 0, SWATCH_PX, SWATCH_PX), 2, 2)
        painter.end()


class Legend(QWidget):
    """A row of legend entries: a mark and its text."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(16)
        self._items: tuple[LegendItem, ...] | None = None

    def update_view(self, items: tuple[LegendItem, ...]) -> None:
        """Show ``items``."""
        if items == self._items:
            return
        self._items = items
        while self._layout.count():
            widget = self._layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        for item in items:
            entry = QWidget()
            row = QHBoxLayout(entry)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            row.addWidget(LegendSwatch(item))
            row.addWidget(label(item.text, tone="secondary", px=TOKENS.small_px))
            self._layout.addWidget(entry)
