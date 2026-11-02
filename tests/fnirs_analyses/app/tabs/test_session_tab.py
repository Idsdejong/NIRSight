"""Tests for app/tabs/session: the protocol combo, the protocol editor and its actions, and the
baseline controls send their commands; a file that can't be used changes nothing; protocol files
are saved and deleted in a temporary protocols folder; Open… opens a source."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs import session as session_module
from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.tabs.session import protocol_editing as editing_module
from fnirs_analyses.app.views.session.draft import Column
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry, load_protocol, save_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import (
    Command,
    SetBaselineRule,
    SetParticipantAge,
    SetProcessingSampleRate,
    SetProtocol,
)
from fnirs_analyses.session.factory import FileSpec, SourceSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from fnirs_analyses.sources.file import Progress
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
SOURCE = FileSpec("run.nirs", 2.0)


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(0))


@pytest.fixture(scope="module")
def first_20(recording: Recording) -> Snapshot:
    return helpers.session_at(recording, 50.0, SessionSettings(PROTOCOL, FirstSeconds(20.0)))


@pytest.fixture(scope="module")
def by_protocol(recording: Recording) -> Snapshot:
    return helpers.session_at(recording, 50.0, SessionSettings(PROTOCOL, ProtocolBaseline()))


@pytest.fixture
def protocols(folders: AppFolders) -> Path:
    """The protocols folder: a.json holds the synthetic protocol, broken.json can't be read."""
    folders.protocols.mkdir()
    save_protocol(PROTOCOL, folders.protocols / "a.json")
    (folders.protocols / "broken.json").write_text("{", encoding="utf-8")
    return folders.protocols


class Calls:
    """What the tab sent: commands and opened sources."""

    def __init__(self) -> None:
        self.commands: list[Command] = []
        self.opened: list[SourceSpec | None] = []


@pytest.fixture
def calls() -> Calls:
    return Calls()


@pytest.fixture
def tab(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    protocols: Path,
    calls: Calls,
    first_20: Snapshot,
) -> SessionTab:
    context = TabContext(calls.commands.append, calls.opened.append, lambda: SOURCE, folders)
    tab = SessionTab(context)
    qtbot.addWidget(tab)
    tab.resize(1200, 900)
    tab.update_snapshot(first_20)
    return tab


def choose(tab: SessionTab, label: str) -> None:
    """Pick the protocol choice whose label starts with ``label``, as the user would."""
    labels = [choice.label for choice in tab.view.protocol.choices]
    index = next(index for index, text in enumerate(labels) if text.startswith(label))
    tab.protocol.combo.setCurrentIndex(index)
    tab.protocol.combo.activated.emit(index)


def type_into(tab: SessionTab, row: int, column: Column, text: str) -> None:
    """Type ``text`` into a cell of the editor and finish editing, as the user would."""
    field = tab.protocol.editor.cell(row, column)
    field.setText(text)
    field.editingFinished.emit()


def answer(monkeypatch: pytest.MonkeyPatch, yes: bool) -> list[str]:
    """Answer every confirmation with ``yes``; return the texts asked."""
    asked: list[str] = []

    def confirm(parent: object, title: str, text: str, action: str) -> bool:
        asked.append(text)
        return yes

    monkeypatch.setattr(editing_module, "confirm", confirm)
    return asked


# protocol


def test_the_tab_renders_the_session(tab: SessionTab, protocols: Path) -> None:
    assert not tab.grab().isNull()
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json"
    assert tab.sidebar.path == "run.nirs"
    assert tab.protocol.editor.row_count == 3
    assert tab.protocol.name_field.text() == "synthetic"
    assert tab.protocol.editor.cell(1, Column.NAME).text() == PROTOCOL.entries[1].name


def test_choosing_a_protocol_file_submits_it(tab: SessionTab, calls: Calls) -> None:
    choose(tab, "synthetic")  # the session's protocol already: nothing to send
    choose(tab, "None")
    choose(tab, "synthetic")

    assert calls.commands == [SetProtocol(None), SetProtocol(PROTOCOL)]


def test_choosing_none_submits_no_protocol(tab: SessionTab, calls: Calls) -> None:
    choose(tab, "None")

    assert calls.commands == [SetProtocol(None)]


def test_a_broken_file_shows_why_and_changes_nothing(tab: SessionTab, calls: Calls) -> None:
    choose(tab, "protocols/broken.json")

    assert calls.commands == []
    assert tab.protocol.error.view[0].label == "Not used"
    assert "broken.json" in tab.protocol.error.view[0].value
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json"


def test_a_good_choice_clears_the_error(tab: SessionTab, calls: Calls, first_20: Snapshot) -> None:
    choose(tab, "protocols/broken.json")
    choose(tab, "None")

    tab.update_snapshot(first_20)

    assert calls.commands == [SetProtocol(None)]
    assert tab.view.protocol.error is None


def test_another_file_is_read_and_listed(
    tab: SessionTab,
    calls: Calls,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    first_20: Snapshot,
) -> None:
    other = tmp_path / "elsewhere" / "other.json"
    other.parent.mkdir()
    renamed = dataclasses.replace(PROTOCOL, name="other")
    save_protocol(renamed, other)
    monkeypatch.setattr(editing_module, "choose_protocol_file", lambda parent, start: str(other))

    choose(tab, "Other file…")
    tab.update_snapshot(first_20)

    assert calls.commands == [SetProtocol(renamed)]
    assert "other · elsewhere/other.json" in [choice.label for choice in tab.view.protocol.choices]


def test_a_cancelled_other_file_changes_nothing(
    tab: SessionTab, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(editing_module, "choose_protocol_file", lambda parent, start: "")

    choose(tab, "Other file…")

    assert calls.commands == []
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json"


# editing


def test_a_finished_edit_applies_at_once(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 1, Column.NAME, "pause")

    renamed = calls.commands[-1].protocol
    assert renamed.entries[1].name == "pause"
    assert renamed.entries[0] == PROTOCOL.entries[0]
    assert tab.view.protocol.state.label == "Unsaved changes"
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json · edited"
    assert tab.unsaved_changes() == "Protocol synthetic has unsaved changes."


def test_an_edit_that_changes_nothing_sends_nothing(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 1, Column.NAME, PROTOCOL.entries[1].name)

    assert calls.commands == []


def test_an_invalid_cell_is_marked_and_not_applied(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 0, Column.VALUE, "one")

    field = tab.protocol.editor.cell(0, Column.VALUE)
    assert calls.commands == []
    assert field.property("invalid")
    assert field.toolTip() == "Use a whole number"
    assert tab.view.protocol.state.value.startswith("1 problem · the session keeps")

    type_into(tab, 0, Column.VALUE, "1")

    assert not field.property("invalid")
    assert calls.commands == []  # back to the protocol the session has


def test_a_role_choice_applies(tab: SessionTab, calls: Calls) -> None:
    combo = tab.protocol.editor.cell(2, Column.ROLE)

    combo.setCurrentIndex(combo.findText("ignore"))
    combo.activated.emit(combo.currentIndex())

    assert calls.commands[-1].protocol.entries[2].role is Role.IGNORE


def test_rows_can_be_added_and_removed(tab: SessionTab, calls: Calls) -> None:
    tab.protocol.add_button.click()

    assert tab.protocol.editor.row_count == 4
    assert calls.commands[-1].protocol.entries[-1] == TriggerEntry(4, "trigger 4", Role.IGNORE)

    tab.protocol.editor.remove_button(0).click()

    assert tab.protocol.editor.row_count == 3
    assert [entry.value for entry in calls.commands[-1].protocol.entries] == [2, 3, 4]


def test_unlabelled_values_can_be_added(tab: SessionTab, calls: Calls, first_20: Snapshot) -> None:
    type_into(tab, 2, Column.VALUE, "7")  # leaves the triggers with value 3 unlabelled
    button = tab.protocol.add_unlabelled_button
    assert button.isVisibleTo(tab)
    assert button.text() == "Add unlabelled values 3"

    button.click()

    assert [entry.value for entry in calls.commands[-1].protocol.entries] == [1, 2, 7, 3]
    assert not button.isVisibleTo(tab)


def test_new_is_prefilled_from_the_triggers(tab: SessionTab, calls: Calls) -> None:
    tab.protocol.new_button.click()

    new = calls.commands[-1].protocol
    assert new.name == "New protocol"
    assert [(entry.value, entry.name) for entry in new.entries] == [
        (1, "trigger 1"),
        (2, "trigger 2"),
        (3, "trigger 3"),
    ]
    assert tab.protocol.combo.currentText() == "New protocol · not saved"
    assert not tab.protocol.save_button.isEnabled()
    assert tab.protocol.save_as_button.isEnabled()


def test_save_writes_the_file(tab: SessionTab, calls: Calls, protocols: Path) -> None:
    type_into(tab, 1, Column.NAME, "pause")

    tab.protocol.save_button.click()

    assert load_protocol(protocols / "a.json") == calls.commands[-1].protocol
    assert tab.view.protocol.state is None
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json"
    assert tab.unsaved_changes() == ""


def test_save_as_writes_a_new_file_and_lists_it(
    tab: SessionTab, calls: Calls, protocols: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suggested: list[Path] = []

    def choose(parent: object, start: Path) -> str:
        suggested.append(start)
        return str(protocols / "mine.json")

    monkeypatch.setattr(editing_module, "choose_protocol_save", choose)
    tab.protocol.new_button.click()

    tab.protocol.save_as_button.click()

    assert suggested == [protocols / "new_protocol.json"]
    assert load_protocol(protocols / "mine.json") == calls.commands[-1].protocol
    assert tab.protocol.combo.currentText() == "New protocol · protocols/mine.json"
    assert tab.protocol.delete_button.isEnabled()


def test_a_failed_save_says_why(
    tab: SessionTab, protocols: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        editing_module, "choose_protocol_save", lambda parent, start: str(protocols)
    )

    tab.protocol.save_as_button.click()

    assert tab.protocol.error.view[0].label == "Not saved"


def test_delete_removes_the_file_and_the_session_keeps_the_protocol(
    tab: SessionTab, calls: Calls, protocols: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = answer(monkeypatch, yes=True)

    tab.protocol.delete_button.click()

    assert len(asked) == 1
    assert not (protocols / "a.json").exists()
    assert calls.commands == []
    assert tab.protocol.combo.currentText() == "synthetic · not saved"
    assert tab.unsaved_changes() == "Protocol synthetic has unsaved changes."


def test_a_cancelled_delete_keeps_the_file(
    tab: SessionTab, protocols: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer(monkeypatch, yes=False)

    tab.protocol.delete_button.click()

    assert (protocols / "a.json").exists()


def test_revert_goes_back_to_the_saved_protocol(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 1, Column.NAME, "pause")

    tab.protocol.revert_button.click()

    assert calls.commands[-1] == SetProtocol(PROTOCOL)
    assert tab.protocol.editor.cell(1, Column.NAME).text() == PROTOCOL.entries[1].name
    assert tab.view.protocol.state is None


def test_choosing_another_protocol_asks_before_dropping_changes(
    tab: SessionTab, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    type_into(tab, 1, Column.NAME, "pause")
    asked = answer(monkeypatch, yes=False)

    choose(tab, "None")

    assert asked == ["Discard the unsaved changes to protocol synthetic?"]
    assert calls.commands[-1].protocol.entries[1].name == "pause"
    assert tab.protocol.editor.cell(1, Column.NAME).text() == "pause"
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json · edited"

    answer(monkeypatch, yes=True)
    choose(tab, "None")

    assert calls.commands[-1] == SetProtocol(None)
    assert tab.view.protocol.editor is None


def test_the_draft_follows_the_session_until_it_is_edited(
    tab: SessionTab, recording: Recording
) -> None:
    other = Protocol("other", (TriggerEntry(1, "start", Role.BASELINE),))

    tab.update_snapshot(helpers.session_at(recording, 50.0, SessionSettings(other)))

    assert tab.protocol.name_field.text() == "other"
    assert tab.protocol.combo.currentText() == "other · not saved"


# baseline


def test_the_protocol_radio_submits_the_protocol_rule(tab: SessionTab, calls: Calls) -> None:
    tab.baseline.protocol_button.click()

    assert calls.commands == [SetBaselineRule(ProtocolBaseline())]


def test_the_first_radio_submits_first_n_seconds(
    tab: SessionTab, calls: Calls, by_protocol: Snapshot
) -> None:
    tab.update_snapshot(by_protocol)

    tab.baseline.first_button.click()

    assert calls.commands == [SetBaselineRule(FirstSeconds(20.0))]


def test_editing_n_submits_it_while_first_n_seconds_is_chosen(
    tab: SessionTab, calls: Calls, by_protocol: Snapshot
) -> None:
    field = tab.baseline.seconds_field

    field.setValue(30.0)
    field.editingFinished.emit()
    tab.update_snapshot(by_protocol)
    field.setValue(40.0)
    field.editingFinished.emit()

    assert calls.commands == [SetBaselineRule(FirstSeconds(30.0))]


# Method settings


def test_the_age_and_rate_are_sent_when_editing_ends(tab: SessionTab, calls: Calls) -> None:
    card = tab.method_settings

    card.age_field.setValue(30)
    card.age_field.editingFinished.emit()
    card.rate_field.setValue(10.172772)
    card.rate_field.editingFinished.emit()

    assert calls.commands == [SetParticipantAge(30), SetProcessingSampleRate(10.172772)]
    assert card.age_note == (
        "Age not set: Beer–Lambert's TS implementation is unavailable until it is."
    )


def test_the_lowest_value_unsets_a_setting(
    tab: SessionTab, calls: Calls, recording: Recording
) -> None:
    settings = SessionSettings(PROTOCOL, FirstSeconds(20.0), participant_age_years=30)
    tab.update_snapshot(helpers.session_at(recording, 50.0, settings))

    tab.method_settings.age_field.setValue(tab.method_settings.age_field.minimum())
    tab.method_settings.age_field.editingFinished.emit()

    assert calls.commands == [SetParticipantAge(None)]
    assert tab.method_settings.age_field.text() == "not set"


def test_the_reset_button_sets_ts_rate_back_to_the_sources(
    tab: SessionTab, calls: Calls, recording: Recording
) -> None:
    card = tab.method_settings
    assert not card.reset_rate_button.isEnabled()
    settings = SessionSettings(PROTOCOL, FirstSeconds(20.0), processing_sample_rate_hz=10.172772)
    tab.update_snapshot(helpers.session_at(recording, 50.0, settings))

    card.reset_rate_button.click()

    assert calls.commands == [SetProcessingSampleRate(None)]
    assert card.rate_field.text() == "source's 4 Hz"


# sources


def test_open_starts_a_session_on_the_chosen_file(
    tab: SessionTab, calls: Calls, monkeypatch: pytest.MonkeyPatch, first_20: Snapshot
) -> None:
    monkeypatch.setattr(session_module, "choose_recording", lambda parent, start: "next.nirs")

    tab.sidebar.open_button.click()
    progress = Progress(10.0, 100.0, 10.0, paused=False)
    stream = dataclasses.replace(first_20.stream, progress=progress)
    tab.update_snapshot(dataclasses.replace(first_20, stream=stream))
    tab.sidebar.open_button.click()

    assert calls.opened == [FileSpec("next.nirs", 2.0), FileSpec("next.nirs", 10.0)]


def test_a_cancelled_open_does_nothing(
    tab: SessionTab, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "choose_recording", lambda parent, start: "")

    tab.sidebar.open_button.click()

    assert calls.opened == []
