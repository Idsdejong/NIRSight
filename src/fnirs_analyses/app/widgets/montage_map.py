"""Montage map: paints a ``MapView``, channels as thick source–detector segments in their color
over the optodes; a click on a channel emits its pair, hovering shows its text."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.montage import MapSegment, MapView, Point
from fnirs_analyses.app.widgets.labels import font

MAP_HEIGHT_PX = 300
MARGIN_PX = 18
CHANNEL_PX = 7.0
OUTLINE_PX = 3.0  # on each side of an outlined channel
OPTODE_PX = 20.0
LABEL_PX = 10
OPTODE_TEXT_PX = 9
HIT_PX = 8.0  # how near a click must be to a channel

Transform = Callable[[Point], tuple[float, float]]


class MontageMap(QWidget):
    """The map; ``channel_clicked(pair)`` on a click near a channel."""

    channel_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(MAP_HEIGHT_PX)
        self.setMinimumWidth(200)
        self.setMouseTracking(True)
        self._view: MapView | None = None
        self._hovered = ""

    @property
    def view(self) -> MapView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: MapView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.update()

    def pair_at(self, x: float, y: float) -> str:
        """Return the pair of the channel nearest to the widget point, ``""`` when none is near."""
        if self._view is None or self._view.layout is None:
            return ""
        to_widget = self._transform()
        best, nearest = "", HIT_PX
        for segment in self._view.layout.segments:
            distance = _distance((x, y), to_widget(segment.source), to_widget(segment.detector))
            if distance <= nearest:
                best, nearest = segment.pair, distance
        return best

    def widget_point(self, point: Point) -> QPointF:
        """Return where a map point is drawn, for tests."""
        x, y = self._transform()(point)
        return QPointF(x, y)

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._view is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        layout = self._view.layout
        if layout is None or not layout.segments:
            painter.setPen(QColor(TOKENS.text_muted))
            painter.setFont(font(TOKENS.small_px))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._view.empty)
            painter.end()
            return
        to_widget = self._transform()
        marks = {mark.pair: mark for mark in self._view.marks}
        segments = [(segment, marks.get(segment.pair)) for segment in layout.segments]
        for segment, mark in segments:  # outlines under every channel
            if mark is not None and (mark.outlined or mark.highlighted):
                color = TOKENS.text if mark.outlined else TOKENS.focus
                self._line(painter, to_widget, segment, color, CHANNEL_PX + 2 * OUTLINE_PX)
        for segment, mark in segments:
            color = TOKENS.map_neutral if mark is None else mark.color
            self._line(painter, to_widget, segment, color, CHANNEL_PX)
        self._optodes(painter, to_widget)
        painter.setFont(font(LABEL_PX, mono=True))
        for segment, mark in segments:
            if mark is not None and mark.label:
                self._label(painter, to_widget, segment.source, segment.detector, mark.label)
        painter.end()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pair = self.pair_at(event.position().x(), event.position().y())
        self.setCursor(Qt.CursorShape.PointingHandCursor if pair else Qt.CursorShape.ArrowCursor)
        if pair != self._hovered:
            self._hovered = pair
            text = next((m.tooltip for m in self._view.marks if m.pair == pair), "") if pair else ""
            if text:
                QToolTip.showText(event.globalPosition().toPoint(), text, self)
            else:
                QToolTip.hideText()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pair = self.pair_at(event.position().x(), event.position().y())
            if pair:
                self.channel_clicked.emit(pair)
                return
        super().mousePressEvent(event)

    def _transform(self) -> Transform:
        """Return a function from map mm (y up) to widget px, fitting the layout with its
        aspect ratio kept and centred."""
        assert self._view is not None and self._view.layout is not None
        left, bottom, right, top = self._view.layout.bounds
        width = max(right - left, 1.0)
        height = max(top - bottom, 1.0)
        room = OPTODE_PX / 2 + MARGIN_PX
        scale = min((self.width() - 2 * room) / width, (self.height() - 2 * room) / height)
        scale = max(scale, 0.1)
        x0 = (self.width() - width * scale) / 2 - left * scale
        y0 = (self.height() + height * scale) / 2 + bottom * scale

        def to_widget(point: Point) -> tuple[float, float]:
            return x0 + point[0] * scale, y0 - point[1] * scale

        return to_widget

    def _line(
        self,
        painter: QPainter,
        to_widget: Transform,
        segment: MapSegment,
        color: str,
        width: float,
    ) -> None:
        pen = QPen(QColor(color), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QPointF(*to_widget(segment.source)), QPointF(*to_widget(segment.detector)))

    def _optodes(self, painter: QPainter, to_widget: Transform) -> None:
        painter.setFont(font(OPTODE_TEXT_PX, mono=True))
        radius = OPTODE_PX / 2
        for optode in self._view.layout.optodes:
            x, y = to_widget(optode.point)
            box = QRectF(x - radius, y - radius, OPTODE_PX, OPTODE_PX)
            if optode.is_source:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(TOKENS.text_secondary))
                text = TOKENS.bg_card
            else:
                painter.setPen(QPen(QColor(TOKENS.text_secondary), 1.5))
                painter.setBrush(QColor(TOKENS.bg_card))
                text = TOKENS.text
            painter.drawEllipse(box)
            painter.setPen(QColor(text))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, optode.name)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _label(
        self, painter: QPainter, to_widget: Transform, a: Point, b: Point, text: str
    ) -> None:
        (xa, ya), (xb, yb) = to_widget(a), to_widget(b)
        metrics = painter.fontMetrics()
        width = metrics.horizontalAdvance(text) + 6
        height = metrics.height() + 2
        box = QRectF((xa + xb - width) / 2, (ya + yb - height) / 2, width, height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TOKENS.bg_card))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(QColor(TOKENS.text))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.setBrush(Qt.BrushStyle.NoBrush)


def _distance(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """Return the distance from ``point`` to the segment ``a``–``b``."""
    (px, py), (ax, ay), (bx, by) = point, a, b
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else min(max(((px - ax) * dx + (py - ay) * dy) / length, 0.0), 1.0)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
