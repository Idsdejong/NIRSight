"""Tests for app/tabs/pipeline: choosing presets, editing a copy of a built-in in the stage cards,
adding, moving and removing stages, saving, renaming, deleting and applying; presets are saved in
a temporary presets folder."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.saved_presets import SavedPresets
from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.app.tabs.pipeline import PipelineTab
from fnirs_analyses.app.tabs.pipeline import editing as editing_module
from fnirs_analyses.app.views.pipeline.sidebar import built_in_key, file_key
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import (
    REFERENCE,
    TS_INSPIRED,
    Preset,
    load_preset,
    save_preset,
)
from fnirs_analyses.session.commands import Command, SetViewPreset
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt


@pytest.fixture(scope="module")
def snapshot() -> Snapshot:
    recording: Recording = helpers.classify_recording(np.random.default_rng(0))
    return helpers.session_at(recording, 50.0, SessionSettings(None, FirstSeconds(20.0)))


@pytest.fixture
def presets(folders: AppFolders) -> SavedPresets:
    folders.presets.mkdir()
    save_preset(Preset("Mine", TS_INSPIRED.stages), folders.presets / "mine.json")
    return SavedPresets(folders.presets)


@pytest.fixture
def sent() -> list[Command]:
    return []


@pytest.fixture
def tab(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    presets: SavedPresets,
    sent: list[Command],
    snapshot: Snapshot,
) -> PipelineTab:
    context = TabContext(
        sent.append, lambda source: None, lambda: FileSpec("run.nirs"), folders, presets=presets
    )
    tab = PipelineTab(context)
    qtbot.addWidget(tab)
    tab.resize(1300, 900)
    tab.update_snapshot(snapshot)
    return tab


def answer(monkeypatch: pytest.MonkeyPatch, yes: bool) -> list[str]:
    """Answer every confirmation with ``yes``; return the texts asked."""
    asked: list[str] = []

    def confirm(parent: object, title: str, text: str, action: str) -> bool:
        asked.append(text)
        return yes

    monkeypatch.setattr(editing_module, "confirm", confirm)
    return asked


def click_entry(tab: PipelineTab, key: str) -> None:
    next(button for button in tab.sidebar.buttons() if button.entry.key == key).click()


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
        "Mine",
    ]
    assert [button.isChecked() for button in tab.sidebar.buttons()] == [True, False, False]
    assert not tab.actions.apply_button.isEnabled()
    assert len(tab.response.plot.curves) == 2


def test_editing_a_built_in_makes_a_copy_and_apply_sends_it(
    tab: PipelineTab, sent: list[Command]
) -> None:
    click_entry(tab, built_in_key("TS-inspired"))
    type_into(tab, 2, "high_pass_hz", "0.05")

    draft = tab.editing.draft
    assert (draft.preset.name, draft.preset.copied_from) == ("TS-inspired copy", "TS-inspired")
    assert draft.preset.stages[2].params.high_pass_hz == 0.05
    assert tab.sidebar.buttons()[-1].entry.detail.endswith("not saved")
    assert tab.unsaved_changes() == "Preset TS-inspired copy has unsaved changes."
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
    ]

    actions[3].trigger()

    assert tab.cards[-1].title == "Linear detrend" and tab.cards[-1].view.status == "unverified"
    assert "4. Linear detrend" in tab.response.view.notes[0]


def test_save_as_writes_a_file_the_list_shows(
    tab: PipelineTab, folders: AppFolders, monkeypatch: pytest.MonkeyPatch
) -> None:
    suggested: list[Path] = []

    def choose(parent: object, start: Path) -> str:
        suggested.append(start)
        return str(start)

    monkeypatch.setattr(editing_module, "choose_preset_save", choose)
    tab.actions.save_as_button.click()

    path = folders.presets / "reference_copy.json"
    assert suggested == [path]
    assert load_preset(path).name == "Reference copy"
    assert tab.editing.draft.path == str(path) and not tab.editing.draft.unsaved
    assert [button.entry.name for button in tab.sidebar.buttons()][-1] == "Reference copy"


def test_save_rename_revert_and_delete_a_file(
    tab: PipelineTab, folders: AppFolders, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = folders.presets / "mine.json"
    click_entry(tab, file_key(path))
    type_into(tab, 2, "low_pass_hz", "0.3")
    tab.actions.revert_button.click()
    assert tab.editing.draft.preset.stages[2].params.low_pass_hz == 0.4

    monkeypatch.setattr(editing_module, "ask_name", lambda parent, current: "TS-inspired")
    tab.sidebar.rename_button.click()
    assert (
        tab.actions.error.view[0].value == "A preset called TS-inspired exists; choose another name"
    )

    monkeypatch.setattr(editing_module, "ask_name", lambda parent, current: "Renamed")
    tab.sidebar.rename_button.click()
    tab.actions.save_button.click()
    assert load_preset(path).name == "Renamed"

    asked = answer(monkeypatch, True)
    tab.sidebar.delete_button.click()
    assert asked == [f"Delete {path}? The preset stays open here, not saved."]
    assert not path.exists() and tab.editing.draft.path == ""


def test_unsaved_changes_ask_before_another_preset(
    tab: PipelineTab, monkeypatch: pytest.MonkeyPatch
) -> None:
    type_into(tab, 2, "order", "3")
    asked = answer(monkeypatch, False)

    click_entry(tab, built_in_key("TS-inspired"))

    assert asked == ["Discard the unsaved changes to preset Reference copy?"]
    assert tab.editing.draft.preset.name == "Reference copy"
    assert [button.isChecked() for button in tab.sidebar.buttons()][:2] == [False, False]


def test_use_as_view_preset_sends_a_saved_preset(
    tab: PipelineTab, folders: AppFolders, sent: list[Command]
) -> None:
    click_entry(tab, file_key(folders.presets / "mine.json"))
    assert tab.sidebar.use_button.isEnabled()

    tab.sidebar.use_button.click()

    assert sent == [SetViewPreset(load_preset(folders.presets / "mine.json"))]


def test_new_starts_with_the_conversions(tab: PipelineTab) -> None:
    tab.sidebar.new_button.click()

    assert tab.editing.draft.preset.name == "New preset"
    assert [card.title for card in tab.cards] == ["Optical density", "Beer–Lambert"]
    assert tab.editing.draft.preset != REFERENCE
