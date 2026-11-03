"""Signals controls update panels and share selection; hover reaches every panel."""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.tabs.signals import SignalsTab
from fnirs_analyses.app.views.pairs import select
from fnirs_analyses.app.views.signals.choice import SignalKind
from fnirs_analyses.session.snapshot import RunState
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.app.tabs.test_tabs import context

pytestmark = pytest.mark.qt


def test_controls_shared_selection_and_hover(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
) -> None:
    snapshot = helpers.session_at(helpers.as_recording(helpers.synthetic_recording(n_pairs=8)), 100)
    shared = context(folders)
    shared.pairs.follow(tuple(f"S{i}_D{i}" for i in range(1, 9)))
    tab = SignalsTab(shared)
    qtbot.addWidget(tab)
    tab.resize(1440, 900)
    tab.show()
    tab.update_snapshot(snapshot)
    assert len(tab.plots.panels) == 2
    tab.sidebar.kinds[SignalKind.OD].click()
    assert tab.plots.view.title == "Optical density"
    tab.sidebar.kinds[SignalKind.HB].click()
    tab.sidebar.measures["hbr"].click()
    assert len(tab.plots.panels) == 1
    tab.sidebar.measures["hbr"].click()
    tab.plots.window.button(0).click()
    assert tab.plots.panels[0].view.x_range == (90, 100)
    tab.sidebar.pairs.list.item(6).setCheckState(Qt.CheckState.Checked)
    assert "S7_D7" in shared.pairs.selection.pairs
    shared.pairs.set(select(shared.pairs.selection, ("S8_D8",)))
    assert len(tab.plots.panels[0].view.curves) == 8
    tab.plots.panels[0].hovered.emit(95.0)
    assert tab.plots.hover_box.isVisible()
    assert all(panel.crosshair.isVisible() for panel in tab.plots.panels)
    tab.plots.panels[0].hovered.emit(None)
    assert not tab.plots.hover_box.isVisible()
    missing = replace(
        snapshot,
        taps={k: v for k, v in snapshot.taps.items() if k in ("raw", "od")},
        unavailable_taps={"hb": "No positions", "filtered": "No positions"},
    )
    tab.update_snapshot(missing)
    assert not tab.sidebar.kinds[SignalKind.HB].isEnabled()
    assert tab.markers.view is not None and tab.stream.definitions.view


def test_stationary_cursor_follows_moving_data(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    shared = context(folders)
    shared.pairs.follow(("S1_D1",))
    tab = SignalsTab(shared)
    qtbot.addWidget(tab)
    tab.resize(1440, 900)
    tab.show()
    tab.update_snapshot(helpers.session_at(recording, 100))
    qtbot.wait(20)
    panel = tab.plots.panels[0]
    point = panel.graph.getViewBox().mapViewToScene(QPointF(80, 0))
    pixel = panel.graph.mapFromScene(point)
    previous_cursor = QCursor.pos()
    try:
        QCursor.setPos(panel.graph.viewport().mapToGlobal(pixel))
        qtbot.mouseMove(panel.graph.viewport(), pixel)
        qtbot.waitUntil(lambda: tab.plots.hover_box.isVisible())
        old_x = tab.plots.hover_box._view.x
        tab.update_snapshot(helpers.session_at(recording, 110))
        assert tab.plots.hover_box._view.x == pytest.approx(old_x + 10, abs=0.25)
        assert all(panel.crosshair.isVisible() for panel in tab.plots.panels)
    finally:
        QCursor.setPos(previous_cursor)


def test_window_glides_while_running_and_settles_on_the_newest_sample(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    shared = context(folders)
    shared.pairs.follow(("S1_D1",))
    tab = SignalsTab(shared)
    qtbot.addWidget(tab)
    tab.show()
    running = helpers.session_at(recording, 100)
    assert running.stream.state is RunState.RUNNING
    tab.update_snapshot(running)
    assert tab.plots._frames.isActive()
    finished = replace(running, stream=replace(running.stream, state=RunState.FINISHED))
    tab.update_snapshot(finished)
    assert not tab.plots._frames.isActive()
    newest = finished.stream.newest_time
    assert tab.plots.panels[0].graph.viewRange()[0][1] == pytest.approx(newest)
    tab.hide()
    tab.update_snapshot(running)
    assert not tab.plots._frames.isActive()
