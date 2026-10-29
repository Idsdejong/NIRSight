"""Native Qt controls with a single gradient path around their active outline.

Qt's stylesheet border renderer maps a gradient separately to edges and corners. Paint only
the decorative outline here, in widget coordinates, leaving labels, input and states to Qt.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QApplication, QPushButton, QTabBar, QToolButton, QWidget

from fnirs_analyses.app.theme import TOKENS, Tokens


def _tokens() -> Tokens:
    app = QApplication.instance()
    return (app.property("fnirsThemeTokens") if app is not None else None) or TOKENS


def _paint_outline(widget: QWidget, rect: QRectF, radius: float) -> None:
    tokens = _tokens()
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    inset = rect.adjusted(0.5, 0.5, -0.5, -0.5)
    path.addRoundedRect(inset, max(radius - 0.5, 0), max(radius - 0.5, 0))
    gradient = QLinearGradient(rect.left(), 0, rect.right(), 0)
    for position, color in tokens.outline_gradient:
        gradient.setColorAt(position, QColor(color))
    painter.setPen(QPen(gradient, 1.0))
    painter.drawPath(path)
    painter.end()


class PushButton(QPushButton):
    """A native push button; primary actions receive one continuous outline."""

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint the native control, then the enabled, unfocused primary outline."""
        super().paintEvent(event)
        if self.isEnabled() and not self.hasFocus() and self.property("primary"):
            _paint_outline(self, QRectF(self.rect()), _tokens().control_radius)


class ToolButton(QToolButton):
    """A native tool button with an outlined checked or emphasized state."""

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint the native control and its enabled, unfocused active outline."""
        super().paintEvent(event)
        active = self.isChecked() or self.property("emphasis")
        if self.isEnabled() and not self.hasFocus() and active:
            _paint_outline(self, QRectF(self.rect()), _tokens().control_radius)


class TabBar(QTabBar):
    """A native tab bar with a continuous outline on the selected pill."""

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint all native tabs, then outline the enabled, unfocused selected tab."""
        super().paintEvent(event)
        index = self.currentIndex()
        if not self.isEnabled() or self.hasFocus() or index < 0 or not self.isTabEnabled(index):
            return
        tokens = _tokens()
        horizontal, vertical = tokens.tab_gap // 2, tokens.tab_vertical_margin
        rect = QRectF(self.tabRect(index)).adjusted(horizontal, vertical, -horizontal, -vertical)
        _paint_outline(self, rect, tokens.tab_radius)
