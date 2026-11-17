"""Tests for app/tabs/pipeline: starting from a built-in, editing in the stage cards, adding,
moving and removing stages, reverting and applying."""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.app.tabs.pipeline import PipelineTab
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED
from fnirs_analyses.session.commands import Command, SetViewPreset
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt


@pytest.fixture(scope="module")
def snapshot() -> Snapshot:
    recording: Recording = helpers.classify_recording(np.random.default_rng(0))
    return helpers.session_at(recording, 50.0, SessionSettings(baseline_rule=FirstSeconds(20.0)))


@pytest.fixture
def sent() -> list[Command]:
    return []


@pytest.fixture
def tab(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    sent: list[Command],
    snapshot: Snapshot,
) -> PipelineTab:
    context = TabContext(sent.append, lambda source: None, lambda: FileSpec("run.nirs"), folders)
    tab = PipelineTab(context)
    qtbot.addWidget(tab)
    tab.resize(1300, 900)
    tab.update_snapshot(snapshot)
    return tab


def click_entry(tab: PipelineTab, name: str) -> None:
    next(button for button in tab.sidebar.buttons() if button.entry.name == name).click()


def type_into(tab: PipelineTab, card: int, name: str, text: str) -> None:
    field = tab.cards[card].field(name)
    assert isinstance(field, QLineEdit)
    field.setText(text)
    field.editingFinished.emit()


def test_the_tab_starts_with_the_view_preset(tab: PipelineTab) -> None:
    assert not tab.grab().isNull()
    assert tab.view.title == "Reference"
    assert [card.title for card in tab.cards] == ["Optical density", "Beer–Lambert", "Butterworth"]
    assert [button.entry.name for button in tab.sidebar.buttons()] == [
        "Reference",
        "TS-inspired",
        "Sweep preset",
    ]
    assert [button.isChecked() for button in tab.sidebar.buttons()] == [True, False, False]
    assert not tab.actions.apply_button.isEnabled()
    assert len(tab.frequency_response.plot.curves) == 2


def test_starting_from_a_built_in_and_editing_it_then_apply_sends_it(
    tab: PipelineTab, sent: list[Command]
) -> None:
    click_entry(tab, "TS-inspired")
    assert tab.editing.draft.preset == TS_INSPIRED
    assert tab.actions.apply_button.isEnabled()
    type_into(tab, 2, "high_pass_hz", "0.05")

    draft = tab.editing.draft
    assert draft.preset.name == "TS-inspired (edited)"
    assert draft.preset.stages[2].params.high_pass_hz == 0.05
    assert [button.isChecked() for button in tab.sidebar.buttons()] == [False, False, False]
    tab.actions.apply_button.click()
    assert sent == [SetViewPreset(draft.preset)]


def test_a_value_typed_wrong_is_marked_and_not_used(tab: PipelineTab) -> None:
    type_into(tab, 2, "order", "two")

    field = tab.cards[2].field("order")
    assert field.property("invalid") and field.toolTip() == "Use a whole number, e.g. 2"
    assert field.text() == "two"
    assert tab.editing.draft.preset.stages[2].params.order == 2
    assert tab.actions.state.view[0].label == "1 field not used"


def test_cards_turn_off_change_method_move_and_go(tab: PipelineTab) -> None:
    tab.cards[2].enabled_box.click()
    assert tab.editing.draft.preset.stages[2].enabled is False

    tab.cards[2].method_combo.activated.emit(2)
    assert tab.editing.draft.preset.stages[2].method == "dspfilters"
    assert isinstance(tab.cards[2].field("low_pass"), QCheckBox)

    tab.cards[2].field("low_pass").click()
    assert tab.editing.draft.preset.stages[2].params.low_pass is True

    tab.cards[2].up_button.click()
    assert [card.title for card in tab.cards] == ["Optical density", "Butterworth", "Beer–Lambert"]
    assert not tab.cards[0].up_button.isEnabled() and not tab.cards[0].remove_button.isVisible()

    tab.cards[1].remove_button.click()
    assert [card.title for card in tab.cards] == ["Optical density", "Beer–Lambert"]


def test_add_stage_appends_the_chosen_kind(tab: PipelineTab) -> None:
    actions = tab.add_button.menu().actions()
    assert [action.text() for action in actions] == [
        "Butterworth",
        "Moving average",
        "Exponential moving average",
        "Linear detrend",
        "Common average",
        "CBSI",
    ]

    actions[3].trigger()

    assert tab.cards[-1].title == "Linear detrend" and tab.cards[-1].view.status == "unverified"
    assert "4. Linear detrend" in tab.frequency_response.view.notes[0]


def test_revert_goes_back_to_the_view_preset(tab: PipelineTab) -> None:
    assert not tab.actions.revert_button.isEnabled()
    type_into(tab, 2, "order", "3")
    assert tab.actions.revert_button.isEnabled()

    tab.actions.revert_button.click()

    assert tab.editing.draft.preset == REFERENCE
    assert [button.isChecked() for button in tab.sidebar.buttons()] == [True, False, False]
    assert not tab.actions.revert_button.isEnabled()
