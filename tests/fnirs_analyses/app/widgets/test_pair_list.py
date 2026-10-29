"""Pair checks and bulk actions operate on the filtered rows."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.views.signals.sidebar import PairRow
from fnirs_analyses.app.widgets.pair_list import PairList

pytestmark = pytest.mark.qt


def test_check_filter_all_and_none(qtbot: QtBot, themed: QApplication) -> None:
    widget = PairList()
    qtbot.addWidget(widget)
    widget.update_view((PairRow("S1_D1", None, False), PairRow("S2_D2", None, False)))
    with qtbot.waitSignal(widget.toggled) as check:
        widget.list.item(0).setCheckState(Qt.CheckState.Checked)
    assert check.args == ["S1_D1", True]
    widget.filter.setText("s2_")
    assert widget.list.item(0).isHidden() and not widget.list.item(1).isHidden()
    for button, checked in ((widget.all, True), (widget.none, False)):
        with qtbot.waitSignal(widget.bulk) as bulk:
            button.click()
        assert bulk.args == [("S2_D2",), checked]
