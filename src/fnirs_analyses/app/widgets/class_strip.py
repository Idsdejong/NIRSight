"""Class strip: paints a ``StripView`` from its pure geometry, and its legend."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.strip import (
    LegendItem,
    Rect,
    StripView,
    TextRole,
    strip_geometry,
    strip_height,
)
from fnirs_analyses.app.widgets.labels import font, label

STRIP_TEXT_PX = 11
NOW_LINE_PX = 1.5
SWATCH_PX = 12
GRADIENT_WIDTH_PX = 28
GRADIENT_HEIGHT_PX = 8

_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
_TEXT = {
    TextRole.LABEL: (TOKENS.text_muted, _RIGHT),
    TextRole.TICK: (TOKENS.text_secondary, _LEFT),
    TextRole.NOTE: (TOKENS.text_muted, _LEFT),
    TextRole.AXIS: (TOKENS.text_muted, Qt.AlignmentFlag.AlignCenter),
    TextRole.NOW: (TOKENS.text, _RIGHT),
}


def _qrect(rect: Rect) -> QRectF:
    return QRectF(rect.x, rect.y, rect.width, rect.height)


class ClassStrip(QWidget):
    """The strip itself: tracks, cells, trigger ticks, axis and the "now" line."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(240)
        self._font = font(STRIP_TEXT_PX)
        self._view: StripView | None = None

    @property
    def view(self) -> StripView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: StripView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.setFixedHeight(round(strip_height(view)))
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._view is None:
            return
        metrics = QFontMetricsF(self._font)
        geometry = strip_geometry(self._view, self.width(), metrics.horizontalAdvance)
        painter = QPainter(self)
        for track in geometry.tracks:
            painter.fillRect(_qrect(track), QColor(TOKENS.bg_track))
        for rect, color in geometry.cells:
            painter.fillRect(_qrect(rect), QColor(color))
        painter.setPen(QPen(QColor(TOKENS.tick), 1))
        for line in geometry.tick_lines:
            painter.drawLine(_qrect(line).topLeft(), _qrect(line).bottomLeft())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = _qrect(geometry.now_line)
        painter.setPen(QPen(QColor(TOKENS.text), NOW_LINE_PX))
        painter.drawLine(now.topLeft(), now.bottomLeft())
        painter.setFont(self._font)
        for box in geometry.texts:
            color, alignment = _TEXT[box.role]
            painter.setPen(QColor(color))
            painter.drawText(_qrect(box.rect), alignment, box.text)
        painter.end()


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
