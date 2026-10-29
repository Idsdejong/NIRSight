"""Qt brushes for the immutable gradients in app.theme; shared by painted widgets."""

from __future__ import annotations

from PySide6.QtGui import QBrush, QColor, QGradient, QLinearGradient

from fnirs_analyses.app.theme import GradientStops


def gradient_brush(stops: GradientStops) -> QBrush:
    """Return a horizontal gradient scaled to the bounds of each painted shape."""
    gradient = QLinearGradient(0, 0, 1, 0)
    gradient.setCoordinateMode(QGradient.CoordinateMode.ObjectBoundingMode)
    for position, color in stops:
        gradient.setColorAt(position, QColor(color))
    return QBrush(gradient)
