"""Responsive row: widgets side by side when there is room, stacked below a width."""

from __future__ import annotations

from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QWidget


class ResponsiveRow(QWidget):
    """Lays out its widgets left to right from ``breakpoint_px`` wide, top to bottom below it."""

    def __init__(self, breakpoint_px: int, spacing: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._breakpoint_px = breakpoint_px
        self._layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(spacing)

    @property
    def stacked(self) -> bool:
        """Return whether the widgets are stacked."""
        return self._layout.direction() == QBoxLayout.Direction.TopToBottom

    def add(self, widget: QWidget, stretch: int = 1) -> None:
        """Add ``widget`` with ``stretch`` (used side by side)."""
        self._layout.addWidget(widget, stretch)

    def resizeEvent(self, event: QResizeEvent) -> None:
        wide = event.size().width() >= self._breakpoint_px
        direction = QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom
        if self._layout.direction() != direction:
            self._layout.setDirection(direction)
        super().resizeEvent(event)
