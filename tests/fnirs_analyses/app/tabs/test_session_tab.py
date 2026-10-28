"""Tests for app/tabs/session: the protocol combo and the baseline controls send their commands, a
file that can't be used changes nothing, and Open… and Restart open sources."""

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
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import save_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import Command, SetBaselineRule, SetProtocol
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


# protocol


def test_the_tab_renders_the_session(tab: SessionTab, protocols: Path) -> None:
    assert not tab.grab().isNull()
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json"
    assert tab.sidebar.path == "run.nirs"
    assert len(tab.protocol.table.view.rows) == 3


def test_choosing_a_protocol_file_submits_it(tab: SessionTab, calls: Calls) -> None:
    choose(tab, "synthetic")

    assert calls.commands == [SetProtocol(PROTOCOL)]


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
    monkeypatch.setattr(session_module, "choose_protocol_file", lambda parent, start: str(other))

    choose(tab, "Other file…")
    tab.update_snapshot(first_20)

    assert calls.commands == [SetProtocol(renamed)]
    assert "other · elsewhere/other.json" in [choice.label for choice in tab.view.protocol.choices]


def test_a_cancelled_other_file_changes_nothing(
    tab: SessionTab, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "choose_protocol_file", lambda parent, start: "")

    choose(tab, "Other file…")

    assert calls.commands == []
    assert tab.protocol.combo.currentText() == "synthetic · protocols/a.json"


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


def test_restart_reopens_the_current_source(tab: SessionTab, calls: Calls) -> None:
    tab.restart_button.click()

    assert calls.opened == [None]
