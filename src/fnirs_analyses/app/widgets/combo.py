"""Combo box: a QComboBox that paints its own chevron, since the stylesheet replaces Fusion's."""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QComboBox, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.icons import Icon, paint_icon
from fnirs_analyses.app.widgets.labels import font

CHEVRON_PX = 14
CHEVRON_MARGIN_PX = 8


class ComboBox(QComboBox):
    """A combo box in the theme's font, with a muted chevron at the right."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFont(font())

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        x = self.width() - CHEVRON_MARGIN_PX - CHEVRON_PX
        y = (self.height() - CHEVRON_PX) / 2
        paint_icon(painter, Icon.CHEVRON, TOKENS.text_muted, QRectF(x, y, CHEVRON_PX, CHEVRON_PX))
        painter.end()
