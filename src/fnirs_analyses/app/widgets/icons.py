"""Line icons drawn with QPainterPath on a 24-unit grid, as in the design: check, warning, cross,
pause, play, restart (a circular arrow), remove (a plain ×), a chevron and the app mark.

To add one: a member of ``Icon`` and its path in ``_path``.
"""

from __future__ import annotations

from enum import StrEnum

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QWidget

GRID = 24.0


class Icon(StrEnum):
    """The icons the app draws."""

    CHECK = "check"
    WARNING = "warning"
    CROSS = "cross"
    PAUSE = "pause"
    PLAY = "play"
    RESTART = "restart"
    REMOVE = "remove"
    CHEVRON = "chevron"
    MARK = "mark"


_STROKE = {Icon.MARK: 1.8}  # in grid units; the others use 2.2


def _polyline(path: QPainterPath, points: list[tuple[float, float]]) -> None:
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)


def _path(icon: Icon) -> QPainterPath:
    path = QPainterPath()
    match icon:
        case Icon.CHECK:
            path.addEllipse(QPointF(12, 12), 9, 9)
            _polyline(path, [(8, 12), (11, 15), (16, 9)])
        case Icon.WARNING:
            _polyline(path, [(12, 3), (2, 21), (22, 21), (12, 3)])
            _polyline(path, [(12, 10), (12, 15)])
            _polyline(path, [(12, 18), (12.01, 18)])
        case Icon.CROSS:
            path.addEllipse(QPointF(12, 12), 9, 9)
            _polyline(path, [(9, 9), (15, 15)])
            _polyline(path, [(15, 9), (9, 15)])
        case Icon.PAUSE:
            _polyline(path, [(8, 5), (8, 19)])
            _polyline(path, [(16, 5), (16, 19)])
        case Icon.PLAY:
            _polyline(path, [(8, 5), (19, 12), (8, 19), (8, 5)])
        case Icon.RESTART:
            # counter-clockwise from 9 o'clock, round to the upper left, into the arrowhead
            path.moveTo(3, 12)
            path.arcTo(QRectF(3, 3, 18, 18), 180, 315)
            path.lineTo(3, 8)
            _polyline(path, [(3, 3), (3, 8), (8, 8)])
        case Icon.REMOVE:
            _polyline(path, [(7, 7), (17, 17)])
            _polyline(path, [(17, 7), (7, 17)])
        case Icon.CHEVRON:
            _polyline(path, [(6, 9), (12, 15), (18, 9)])
        case Icon.MARK:
            _polyline(path, [(2, 12), (5, 12), (7, 7), (10, 17), (13, 3), (16, 15), (18, 12)])
            path.lineTo(22, 12)
    return path


def paint_icon(painter: QPainter, icon: Icon, color: str, rect: QRectF) -> None:
    """Draw ``icon`` in ``color``, centred in ``rect`` and scaled to fit it."""
    side = min(rect.width(), rect.height())
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    painter.scale(side / GRID, side / GRID)
    pen = QPen(QColor(color), _STROKE.get(icon, 2.2))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(_path(icon))
    painter.restore()


def icon_image(icon: Icon, color: str, size_px: int, device_pixel_ratio: float = 2.0) -> QIcon:
    """Return ``icon`` as a QIcon of ``size_px``, for buttons."""
    pixmap = QPixmap(
        QSize(round(size_px * device_pixel_ratio), round(size_px * device_pixel_ratio))
    )
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_icon(painter, icon, color, QRectF(0, 0, size_px, size_px))
    painter.end()
    return QIcon(pixmap)


class IconWidget(QWidget):
    """A fixed-size widget showing one icon, or nothing."""

    def __init__(self, size_px: int = 14, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size_px, size_px)
        self._icon: Icon | None = None
        self._color = ""

    @property
    def icon(self) -> Icon | None:
        """Return the icon shown, or None."""
        return self._icon

    def set_icon(self, icon: Icon | None, color: str = "") -> None:
        """Show ``icon`` in ``color``; None shows nothing."""
        if (icon, color) == (self._icon, self._color):
            return
        self._icon, self._color = icon, color
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._icon is None:
            return
        painter = QPainter(self)
        paint_icon(painter, self._icon, self._color, QRectF(self.rect()))
        painter.end()
