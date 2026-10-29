"""Seek bar: the replay position as a thin track that can be dragged to move in time.

At rest it looks like ``ThinProgress``. On hover the track grows and a handle shows the position.
A drag previews the position under the mouse (``previewed``) and seeks on release (``chosen``),
so one drag starts one seek; Esc cancels it. With focus, ←/→ emit ``stepped`` (−1/+1). While a
seek catches up, a tick marks its target.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.brushes import gradient_brush

HEIGHT_PX = 20
TRACK_PX = 6
HOVER_TRACK_PX = 8
HANDLE_PX = 12
MARKER_PX = 12  # the seek target's tick, 2 px wide


class SeekBar(QWidget):
    """A position bar from 0 to 1 that can be dragged, clicked or stepped with the arrow keys.

    Signals: ``previewed(float | None)`` while dragging (None when the drag ends or is cancelled),
    ``chosen(float)`` on release, ``stepped(int)`` for ←/→.
    """

    previewed = Signal(object)
    chosen = Signal(float)
    stepped = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(HEIGHT_PX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(40)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fraction = 0.0
        self._seek_to: float | None = None
        self._drag: float | None = None
        self._hovered = False

    @property
    def fraction(self) -> float:
        """Return the position shown."""
        return self._fraction

    @property
    def seek_to(self) -> float | None:
        """Return the seek target shown, or None."""
        return self._seek_to

    @property
    def dragging(self) -> bool:
        """Return whether a drag is under way."""
        return self._drag is not None

    def set_position(self, fraction: float, seek_to: float | None = None) -> None:
        """Show ``fraction`` (clipped to 0–1) and a running seek's target fraction, if any."""
        fraction = min(max(fraction, 0.0), 1.0)
        if (fraction, seek_to) != (self._fraction, self._seek_to):
            self._fraction, self._seek_to = fraction, seek_to
            self.update()

    # events

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self._move_drag(event.position().x())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag is not None:
            self._move_drag(event.position().x())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._drag is None:
            super().mouseReleaseEvent(event)
            return
        fraction = self._at(event.position().x())
        self._end_drag()
        self.chosen.emit(fraction)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        match event.key():
            case Qt.Key.Key_Escape if self._drag is not None:
                self._end_drag()
            case Qt.Key.Key_Left:
                self.stepped.emit(-1)
            case Qt.Key.Key_Right:
                self.stepped.emit(1)
            case _:
                super().keyPressEvent(event)

    def enterEvent(self, event: QEnterEvent) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, event: object) -> None:
        self._hovered = False
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = self._hovered or self._drag is not None
        track_px = HOVER_TRACK_PX if active and self.isEnabled() else TRACK_PX
        middle = self.height() / 2
        inset = HANDLE_PX / 2  # room for the handle at either end
        width = max(self.width() - 2 * inset, 1.0)
        track = QPainterPath()
        track.addRoundedRect(
            QRectF(inset, middle - track_px / 2, width, track_px), track_px / 2, track_px / 2
        )
        painter.fillPath(track, QColor(TOKENS.border))
        painter.save()
        painter.setClipPath(track)
        fill = QRectF(inset, middle - track_px / 2, width * self._fraction, track_px)
        painter.fillRect(fill, gradient_brush(TOKENS.progress_gradient))
        painter.restore()
        if self._seek_to is not None:
            x = inset + width * self._seek_to
            marker = QRectF(x - 1, middle - MARKER_PX / 2, 2, MARKER_PX)
            painter.fillRect(marker, QColor(TOKENS.text_muted))
        if self._drag is not None:
            self._paint_handle(painter, inset + width * self._drag, middle)
        elif active and self.isEnabled():
            self._paint_handle(painter, inset + width * self._fraction, middle)
        painter.end()

    # helpers

    def _at(self, x: float) -> float:
        """Return the fraction of the track at ``x``."""
        inset = HANDLE_PX / 2
        width = max(self.width() - 2 * inset, 1.0)
        return min(max((x - inset) / width, 0.0), 1.0)

    def _move_drag(self, x: float) -> None:
        self._drag = self._at(x)
        self.update()
        self.previewed.emit(self._drag)

    def _end_drag(self) -> None:
        self._drag = None
        self.update()
        self.previewed.emit(None)

    def _paint_handle(self, painter: QPainter, x: float, middle: float) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TOKENS.text))
        painter.drawEllipse(QPointF(x, middle), HANDLE_PX / 2, HANDLE_PX / 2)
