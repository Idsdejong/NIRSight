"""The progress fill fades across the filled portion and remains clipped to its track."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.progress import ThinProgress

pytestmark = pytest.mark.qt


def test_gradient_fill_and_empty_track(qtbot: QtBot, themed: QApplication) -> None:
    bar = ThinProgress()
    qtbot.addWidget(bar)
    bar.resize(200, 6)
    bar.set_fraction(0.5)
    image = bar.grab().toImage()
    ratio = image.devicePixelRatio()

    def at(x: int) -> QColor:
        return image.pixelColor(round(x * ratio), round(3 * ratio))

    assert at(10).lightness() < at(90).lightness()
    assert at(150).name() == TOKENS.border
    bar.set_fraction(0)
    empty = bar.grab().toImage().pixelColor(round(90 * ratio), round(3 * ratio))
    assert empty.name() == TOKENS.border
