"""Tests for app/main.py: the window shows snapshots, sends commands, updates only the visible tab,
opens sources with the current settings and bundle (also from the Session tab), and stops its
runner on close."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app import main as main_module
from fnirs_analyses.app.main import MainWindow
from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs import session as session_tab
from fnirs_analyses.app.tabs.base import AppFolders, Tab, TabContext
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.classify.bundle import save_bundle
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.factory import FileSpec, SourceSpec, file_session
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import RunState, Snapshot
from fnirs_analyses.sources.file import MAX_SPEED
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt

SETTINGS = SessionSettings(helpers.SYNTHETIC_PROTOCOL, FirstSeconds(20.0))
SOURCE = FileSpec("synthetic.nirs", MAX_SPEED)
TIMEOUT_MS = 5000


class CountingTab(Tab):
    """A tab that counts the snapshots it is shown."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self.context = context
        self.snapshots: list[Snapshot] = []

    def update_snapshot(self, snapshot: Snapshot) -> None:
        self.snapshots.append(snapshot)


class FakeOpener:
    """An opener that records its calls and returns a runner on ``recording``, or raises."""

    def __init__(self, recording: Recording, error: Exception | None = None) -> None:
        self.recording = recording
        self.error = error
        self.calls: list[tuple[SourceSpec, SessionSettings, str | None]] = []

    def __call__(
        self, source: SourceSpec, settings: SessionSettings, *, bundle: str | None = None
    ) -> SessionRunner:
        self.calls.append((source, settings, bundle))
        if self.error is not None:
            raise self.error
        return file_session(self.recording, settings, speed=source.speed, bundle=bundle)


@pytest.fixture
def recording(rng: np.random.Generator) -> Recording:
    return helpers.classify_recording(rng)


def open_window(
    qtbot: QtBot,
    runner: SessionRunner,
    folders: AppFolders,
    opener: FakeOpener | None = None,
) -> MainWindow:
    extra = {} if opener is None else {"opener": opener}
    window = MainWindow(runner, SOURCE, folders, interval_ms=10, **extra)
    qtbot.addWidget(window)
    window.show()
    return window


def wait_finished(qtbot: QtBot, window: MainWindow) -> Snapshot:
    def finished() -> bool:
        latest = window.runner.latest
        return latest is not None and latest.stream.state is RunState.FINISHED

    qtbot.waitUntil(finished, timeout=TIMEOUT_MS)
    return window.runner.latest


def test_the_window_shows_snapshots(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    recording: Recording,
) -> None:
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders)

    qtbot.waitUntil(lambda: window.shown >= 3, timeout=TIMEOUT_MS)

    assert window.header.source_chip.value == "File · synthetic"
    assert window.header.source_chip.details == "8 channels · 4.00 Hz · triggers from file"


def test_a_speed_click_changes_the_speed(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    recording: Recording,
) -> None:
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders)
    qtbot.waitUntil(lambda: window.header.view is not None, timeout=TIMEOUT_MS)

    window.header.speeds.button(1).click()

    qtbot.waitUntil(lambda: window.runner.latest.stream.progress.speed == 2.0, timeout=TIMEOUT_MS)
    qtbot.waitUntil(lambda: window.header.speeds.selected_index == 1, timeout=TIMEOUT_MS)


def test_only_the_visible_tab_gets_snapshots(
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
    folders: AppFolders,
    recording: Recording,
) -> None:
    monkeypatch.setattr(main_module, "TABS", {"First": CountingTab, "Second": CountingTab})
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders)
    first, second = window.tabs.widget(0), window.tabs.widget(1)
    qtbot.waitUntil(lambda: len(first.snapshots) >= 2, timeout=TIMEOUT_MS)
    assert second.snapshots == []

    window.tabs.setCurrentIndex(1)

    assert len(second.snapshots) == 1
    assert first.context.source() == SOURCE


def test_opening_a_source_carries_the_settings_and_bundle(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
    tmp_path: Path,
) -> None:
    save_bundle(helpers.synthetic_bundle(recording), tmp_path / "bundle")
    old = file_session(recording, SETTINGS, speed=MAX_SPEED, bundle=tmp_path / "bundle")
    opener = FakeOpener(recording)
    window = open_window(qtbot, old, folders, opener)
    wait_finished(qtbot, window)

    window.open_source(None)

    assert opener.calls == [(SOURCE, SETTINGS, os.fspath(tmp_path / "bundle"))]
    assert window.runner is not old
    assert not old.running
    snapshot = wait_finished(qtbot, window)
    assert snapshot.model.path == os.fspath(tmp_path / "bundle")


def test_a_source_that_cannot_be_opened_keeps_the_session(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    old = file_session(recording, SETTINGS, speed=MAX_SPEED)
    window = open_window(qtbot, old, folders, FakeOpener(recording, OSError("no such file")))
    wait_finished(qtbot, window)
    shown = window.shown

    window.open_source(FileSpec("other.nirs"))
    qtbot.waitUntil(lambda: window.shown > shown, timeout=TIMEOUT_MS)

    assert window.runner is old
    assert old.running
    assert window.message_bar.text == "Could not open other.nirs: no such file"
    assert window.message_bar.view.status is Status.BAD


def test_closing_the_window_stops_the_runner(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    runner = file_session(recording, SETTINGS, speed=MAX_SPEED)
    window = open_window(qtbot, runner, folders)
    qtbot.waitUntil(lambda: runner.running, timeout=TIMEOUT_MS)

    window.close()

    assert not runner.running


@pytest.mark.data
def test_opening_a_recording_from_the_session_tab_changes_the_source(
    qtbot: QtBot,
    themed: QApplication,
    monkeypatch: pytest.MonkeyPatch,
    folders: AppFolders,
    recording: Recording,
) -> None:
    run = helpers.REFERENCE_FILES[0]
    if not run.is_file():
        pytest.skip("needs S01R1")
    monkeypatch.setattr(session_tab, "choose_recording", lambda parent, start: str(run))
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders)
    window.tabs.setCurrentIndex(list(TABS).index("Session"))
    qtbot.waitUntil(lambda: window.shown >= 1, timeout=TIMEOUT_MS)  # the settings to carry over

    window.tabs.currentWidget().sidebar.open_button.click()

    chip = window.header.source_chip
    qtbot.waitUntil(lambda: chip.value == "File · S01R1_TRIM.nirs", timeout=TIMEOUT_MS)
    assert chip.details == "96 channels · 3.91 Hz · triggers from file"
    assert window.runner.latest.settings == SETTINGS
