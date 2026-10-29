"""Active outlines use one horizontal coordinate system, including after a theme change."""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QTabWidget, QWidget
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.main import apply_theme
from fnirs_analyses.app.theme import TOKENS, mix
from fnirs_analyses.app.widgets.outlined import PushButton, TabBar, ToolButton

pytestmark = pytest.mark.qt


@pytest.mark.parametrize("kind", ("tab", "tool", "push"))
def test_outline_uses_one_gradient_after_a_theme_change(
    qtbot: QtBot, themed: QApplication, kind: str
) -> None:
    if kind == "tab":
        host = QTabWidget()
        host.setTabBar(TabBar())
        host.addTab(QWidget(), "Signals")
        host.resize(300, 100)
        target = host.tabBar()
    else:
        target = ToolButton() if kind == "tool" else PushButton()
        target.setProperty("emphasis" if kind == "tool" else "primary", True)
        target.setFixedSize(160, 36)
        host = target
    qtbot.addWidget(host)
    target.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    host.show()
    themed.processEvents()
    target.clearFocus()
    tokens = replace(TOKENS, outline_gradient=((0.0, "#ff0000"), (1.0, "#00ff00")))
    try:
        apply_theme(themed, tokens)
        themed.processEvents()
        rect = (
            target.tabRect(0).adjusted(
                3, TOKENS.tab_vertical_margin, -3, -TOKENS.tab_vertical_margin
            )
            if kind == "tab"
            else QRect(target.rect())
        )
        radius = TOKENS.tab_radius if kind == "tab" else TOKENS.control_radius
        image = target.grab().toImage()
        ratio = image.devicePixelRatio()
        for x in (rect.x() + radius + 3, rect.center().x(), rect.right() - radius - 3):
            fraction = (x + 0.5 - rect.x()) / rect.width()
            expected = QColor(mix("#ff0000", "#00ff00", fraction))
            actual = image.pixelColor(round(x * ratio), round(rect.y() * ratio))
            assert max(abs(a - b) for a, b in zip(actual.getRgb()[:3], expected.getRgb()[:3])) < 8
    finally:
        apply_theme(themed)
