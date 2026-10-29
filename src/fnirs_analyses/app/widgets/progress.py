"""Thin progress bar: a 6 px rounded track with a fill, painted."""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.brushes import gradient_brush

HEIGHT_PX = 6


class ThinProgress(QWidget):
    """A progress bar showing a fraction from 0 to 1."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(HEIGHT_PX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(40)
        self._fraction = 0.0

    @property
    def fraction(self) -> float:
        """Return the fraction shown."""
        return self._fraction

    def set_fraction(self, fraction: float) -> None:
        """Show ``fraction``, clipped to 0–1."""
        fraction = min(max(fraction, 0.0), 1.0)
        if fraction != self._fraction:
            self._fraction = fraction
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QPainterPath()
        radius = HEIGHT_PX / 2
        track.addRoundedRect(QRectF(self.rect()), radius, radius)
        painter.fillPath(track, QColor(TOKENS.border))
        painter.setClipPath(track)
        width = self.width() * self._fraction
        painter.fillRect(QRectF(0, 0, width, HEIGHT_PX), gradient_brush(TOKENS.progress_gradient))
        painter.end()
