"""Tests for app/widgets/seek_bar.py: a drag previews then chooses, Esc cancels, the arrow keys
step, and it paints in every state."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.widgets.seek_bar import HANDLE_PX, SeekBar

pytestmark = pytest.mark.qt

WIDTH_PX = 412  # a 400 px track between the handle insets


@pytest.fixture
def bar(qtbot: QtBot, themed: QApplication) -> SeekBar:
    bar = SeekBar()
    qtbot.addWidget(bar)
    bar.resize(WIDTH_PX, 20)
    bar.show()
    return bar


def at(fraction: float) -> QPoint:
    return QPoint(round(HANDLE_PX / 2 + 400 * fraction), 10)


def test_a_drag_previews_then_chooses(qtbot: QtBot, bar: SeekBar) -> None:
    previews: list[float | None] = []
    chosen: list[float] = []
    bar.previewed.connect(previews.append)
    bar.chosen.connect(chosen.append)

    qtbot.mousePress(bar, Qt.MouseButton.LeftButton, pos=at(0.25))
    qtbot.mouseMove(bar, at(0.5))
    assert bar.dragging
    qtbot.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=at(0.75))

    assert previews == [0.25, 0.5, None]
    assert chosen == [0.75]
    assert not bar.dragging


def test_a_click_chooses_where_it_lands(qtbot: QtBot, bar: SeekBar) -> None:
    with qtbot.waitSignal(bar.chosen) as blocker:
        qtbot.mouseClick(bar, Qt.MouseButton.LeftButton, pos=at(0.1))

    assert blocker.args == [pytest.approx(0.1)]


def test_escape_cancels_a_drag(qtbot: QtBot, bar: SeekBar) -> None:
    previews: list[float | None] = []
    chosen: list[float] = []
    bar.previewed.connect(previews.append)
    bar.chosen.connect(chosen.append)
    qtbot.mousePress(bar, Qt.MouseButton.LeftButton, pos=at(0.25))

    qtbot.keyClick(bar, Qt.Key.Key_Escape)
    qtbot.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=at(0.75))

    assert previews == [0.25, None]
    assert chosen == []


def test_the_arrow_keys_step(qtbot: QtBot, bar: SeekBar) -> None:
    steps: list[int] = []
    bar.stepped.connect(steps.append)

    qtbot.keyClick(bar, Qt.Key.Key_Right)
    qtbot.keyClick(bar, Qt.Key.Key_Left)

    assert steps == [1, -1]


def test_the_position_and_seek_target_paint(qtbot: QtBot, bar: SeekBar) -> None:
    bar.set_position(1.5, 0.8)

    assert (bar.fraction, bar.seek_to) == (1.0, 0.8)
    assert not bar.grab().isNull()
    qtbot.mousePress(bar, Qt.MouseButton.LeftButton, pos=at(0.3))
    assert not bar.grab().isNull()
