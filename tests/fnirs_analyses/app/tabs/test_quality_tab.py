"""Quality row activation toggles shared pairs and keeps the current tab."""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.tabs.quality import QualityTab
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.app.tabs.test_tabs import context

pytestmark = pytest.mark.qt


def test_activation_keyboard_link_and_states(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
) -> None:
    calls = []
    shared = replace(context(folders), show_tab=calls.append)
    snapshot = helpers.session_at(helpers.as_recording(helpers.synthetic_recording()), 60)
    tab = QualityTab(shared)
    qtbot.addWidget(tab)
    tab.show()
    tab.update_snapshot(snapshot)
    pair = tab.view.row_pairs[0]
    table = tab.table.table
    index = table.model().index(0, 0)
    qtbot.mouseClick(
        table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualRect(index).center()
    )
    assert pair in shared.pairs.selection.pairs
    assert tab.table.view.rows[0].cells[0].swatch
    qtbot.keyClick(table, Qt.Key.Key_Return)
    assert pair not in shared.pairs.selection.pairs
    tab.sidebar.change.click()
    assert calls == ["Session"]
    for quality in (
        replace(snapshot.quality, baseline=None),
        replace(snapshot.quality, baseline=None, now=None, unavailable="No quality"),
    ):
        tab.update_snapshot(replace(snapshot, quality=quality))
        assert all(tile.isHidden() for tile in tab.tiles)
