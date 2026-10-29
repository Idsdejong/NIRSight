"""Selectable tables activate on click and keyboard, and render two-line/status cells."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.views.common import Align, Status, TableCell, TableRow, TableView, TileView
from fnirs_analyses.app.widgets import table as table_module
from fnirs_analyses.app.widgets.labels import font
from fnirs_analyses.app.widgets.table import CellDelegate, Table, ViewTableModel
from fnirs_analyses.app.widgets.tile import Tile

pytestmark = pytest.mark.qt


class RecordingPainter(QPainter):
    """Record the strings sent to Qt while still exercising the delegate's paint path."""

    def __init__(self, pixmap: QPixmap) -> None:
        super().__init__(pixmap)
        self.texts: list[str] = []

    def drawText(self, rect: QRect, flags: int, text: str) -> None:
        self.texts.append(text)
        super().drawText(rect, flags, text)


@pytest.mark.parametrize("value", ("0.69", "0.80", "0.99", "43.9", "100.0", "-0.14"))
def test_right_aligned_values_use_available_cell_width(
    themed: QApplication,
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    def fractional_font(*args: object, **kwargs: object) -> QFont:
        result = font(*args, **kwargs)
        # A fractional glyph advance reproduces the rounding found with other fonts/DPI settings.
        result.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.1)
        return result

    monkeypatch.setattr(table_module, "font", fractional_font)
    model = ViewTableModel()
    model.set_view(
        TableView((TableCell("SCI"),), (TableRow((TableCell(value, Align.RIGHT, mono=True),)),))
    )
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 240, 32)
    pixmap = QPixmap(option.rect.size())
    painter = RecordingPainter(pixmap)
    try:
        CellDelegate().paint(painter, option, model.index(0, 0))
    finally:
        painter.end()
    assert painter.texts == [value]


def test_selectable_table_and_status_tile(qtbot: QtBot, themed: QApplication) -> None:
    table = Table(selectable=True)
    qtbot.addWidget(table)
    table.update_view(
        TableView(
            (TableCell("SCI\nbaseline"),), (TableRow((TableCell("check", status=Status.WARNING),)),)
        )
    )
    table.show()
    index = table.table.model().index(0, 0)
    with qtbot.waitSignal(table.row_activated) as clicked:
        qtbot.mouseClick(
            table.table.viewport(),
            Qt.MouseButton.LeftButton,
            pos=table.table.visualRect(index).center(),
        )
    assert clicked.args == [0]
    for key in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
        with qtbot.waitSignal(table.row_activated) as activated:
            qtbot.keyClick(table.table, key)
        assert activated.args == [0]
    assert not table.grab().isNull()
    tile = Tile()
    qtbot.addWidget(tile)
    tile.update_view(TileView("1", "check", "", "", Status.WARNING))
    assert not tile.status.isHidden() and not tile.grab().isNull()
