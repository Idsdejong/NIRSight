"""The Response tab: panels per condition, ROI toggles through the shared selection, the sidebar's
choices and the link to Session."""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.analysis.response.settings import ContrastPage, ResponseSettings
from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.tabs.response import ResponseTab
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.core.epochs import Spread
from fnirs_analyses.session.commands import SetResponse
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.app.tabs.test_tabs import context

pytestmark = pytest.mark.qt


def test_panels_roi_toggles_and_choices(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    shared = context(folders)
    shared.pairs.set(select(PairSelection(), ("S1_D1",)))
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(
        recording, 200, SessionSettings(markers=helpers.SYNTHETIC_MARKERS)
    )
    tab = ResponseTab(shared)
    qtbot.addWidget(tab)
    tab.resize(1200, 900)
    tab.show()
    tab.update_snapshot(snapshot)

    assert len(tab.averages.panels) == 1
    assert tab.averages.panels[0].view.title.startswith("3 · task · 3 trials")
    assert tab.empty.isHidden()
    table = tab.channels.table.table
    index = table.model().index(1, 0)
    qtbot.mouseClick(
        table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualRect(index).center()
    )
    assert shared.pairs.selection.pairs == ("S1_D1", "S2_D2")
    assert "ROI 2 pairs" in tab.view.context
    tab.sidebar.spread.button(2).click()
    assert tab.view.averages.legend[0].text == "HbO mean"
    tab.sidebar.hbt.click()
    assert tab.view.averages.legend[2].text == "HbT mean"
    assert tab.sidebar._choice.spread is Spread.NONE


def test_an_empty_state_links_to_session(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    calls = []
    shared = replace(context(folders), show_tab=calls.append)
    recording = replace(helpers.as_recording(helpers.synthetic_recording()), montage=None)
    tab = ResponseTab(shared)
    qtbot.addWidget(tab)
    tab.show()
    tab.update_snapshot(helpers.session_at(recording, 60))

    assert tab.empty.text().startswith("Needs optode positions for Hb")
    assert tab.averages.isHidden()
    tab.action.click()
    assert calls == ["Session"]


def test_the_window_stays_valid_when_pre_passes_full(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    tab = ResponseTab(context(folders))
    qtbot.addWidget(tab)
    tab.sidebar.pre.setValue(40.0)
    tab.sidebar.pre.editingFinished.emit()

    window = tab.sidebar._choice.window
    assert (window.pre_seconds, window.full_seconds) == (40.0, 41.0)


def test_a_click_on_the_map_toggles_the_pair_and_the_sidebar_recolours(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    shared = context(folders)
    shared.pairs.set(select(PairSelection(), ("S1_D1",)))
    recording = helpers.as_recording(helpers.synthetic_recording())
    settings = SessionSettings(
        markers=helpers.SYNTHETIC_MARKERS, response=ResponseSettings(serial_correlation=False)
    )
    tab = ResponseTab(shared)
    qtbot.addWidget(tab)
    tab.resize(1200, 900)
    tab.show()
    tab.update_snapshot(helpers.session_at(recording, 200, settings))
    widget = tab.map.map
    segment = widget.view.layout.segments[2]
    a, b = widget.widget_point(segment.source), widget.widget_point(segment.detector)
    middle = QPoint(round((a.x() + b.x()) / 2), round((a.y() + b.y()) / 2))

    qtbot.mouseClick(widget, Qt.MouseButton.LeftButton, pos=middle)

    assert shared.pairs.selection.pairs == ("S1_D1", "S3_D3")
    assert widget.view.marks[2].outlined
    tab.sidebar.statistic.activated.emit(2)  # Ch.-Corr.
    assert tab.view.map_note == "Ch.-Corr."
    assert not tab.sidebar.correction.isEnabled()
    tab.sidebar.statistic.activated.emit(1)  # t-Test
    tab.sidebar.correction.activated.emit(3)  # FDR
    assert tab.sidebar.alpha_label.text() == "q" and not tab.sidebar.minimum.isEnabled()
    assert "FDR q 0.05" in tab.view.map_legend[2].text
    tab.sidebar.maximum.setValue(1.0)
    tab.sidebar.maximum.editingFinished.emit()
    assert tab.sidebar._choice.threshold() == (0.5, 1.0)


def test_weights_pages_and_glm_settings_are_sent_and_shown_until_carried_out(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    sent = []
    shared = replace(context(folders), submit=sent.append)
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(
        recording, 200, SessionSettings(markers=helpers.SYNTHETIC_MARKERS)
    )
    tab = ResponseTab(shared)
    qtbot.addWidget(tab)
    tab.show()
    tab.update_snapshot(snapshot)
    conditions = tab.sidebar.conditions

    assert conditions.weights["3"].text() == "+"
    conditions.weights["3"].click()
    assert sent[-1] == SetResponse(replace(ResponseSettings(), pages=(ContrastPage((("3", -1),)),)))
    assert conditions.weights["3"].text() == "−"  # shown before the session carries it out
    conditions.add.click()
    assert len(sent[-1].settings.pages) == 2 and conditions.page.text() == "Page 2 of 2"
    assert conditions.conjunction.isEnabled()
    conditions.previous.click()
    assert conditions.weights["3"].text() == "−"
    tab.sidebar.glm.serial.click()
    assert sent[-1].settings.serial_correlation is False
    assert len(sent[-1].settings.pages) == 2

    conditions.shown["3"].click()
    assert tab.view.averages.panels == ()
    assert tab.view.averages.note.startswith("No condition shown")
    conditions.shown["2"].click()  # rest, as a control
    assert tab.view.averages.panels[0].title.startswith("2 · rest")


def test_a_snapshot_with_other_settings_ends_the_pending_ones(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    shared = replace(context(folders), submit=lambda command: None)
    recording = helpers.as_recording(helpers.synthetic_recording())
    settings = SessionSettings(markers=helpers.SYNTHETIC_MARKERS)
    tab = ResponseTab(shared)
    qtbot.addWidget(tab)
    tab.update_snapshot(helpers.session_at(recording, 200, settings))
    tab.sidebar.conditions.weights["3"].click()
    assert tab.settings.pages

    carried = replace(settings, response=ResponseSettings(linear=False))
    tab.update_snapshot(helpers.session_at(recording, 200, carried))

    assert tab.settings == ResponseSettings(linear=False)
    assert not tab.sidebar.glm.linear.isChecked()
