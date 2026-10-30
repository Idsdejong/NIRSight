"""Tests for app/main.py: the window shows snapshots, sends commands, updates only the visible tab,
opens sources with the current settings and bundle (also from the Session tab), restarts and
seeks from the transport row, and stops its runner on close."""

from __future__ import annotations

import dataclasses
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app import main as main_module
from fnirs_analyses.app.main import MainWindow
from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs import session as session_tab
from fnirs_analyses.app.tabs.base import AppFolders, Tab, TabContext
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.classify.bundle import save_bundle
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import TS_INSPIRED, Preset, save_preset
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


def test_theme_applies_a_dark_palette(themed: QApplication) -> None:
    palette = themed.palette()
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        for role, expected in (
            (QPalette.ColorRole.Window, TOKENS.bg_page),
            (QPalette.ColorRole.Base, TOKENS.bg_card),
            (QPalette.ColorRole.Text, TOKENS.text),
            (QPalette.ColorRole.ToolTipBase, TOKENS.bg_popup),
            (QPalette.ColorRole.Highlight, TOKENS.bg_selected),
            (QPalette.ColorRole.HighlightedText, TOKENS.text),
            (QPalette.ColorRole.PlaceholderText, TOKENS.text_muted),
        ):
            assert palette.color(group, role).name() == expected
    assert (
        palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text).name()
        == TOKENS.text_muted
    )


class CountingTab(Tab):
    """A tab that counts the snapshots it is shown."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self.context = context
        self.snapshots: list[Snapshot] = []

    def update_snapshot(self, snapshot: Snapshot) -> None:
        self.snapshots.append(snapshot)


class UnsavedTab(Tab):
    """A tab with unsaved changes until ``text`` is cleared."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self.text = "Protocol mine has unsaved changes."

    def unsaved_changes(self) -> str:
        return self.text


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
        return file_session(
            self.recording,
            settings,
            speed=source.speed,
            bundle=bundle,
            start_seconds=source.start_seconds,
            paused=source.paused,
        )


@dataclasses.dataclass(frozen=True)
class StreamSpec:
    """A source spec that is not a file, as an LSL stream's will be."""

    name: str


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


def test_shared_pairs_follow_sources_and_named_tabs(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=8))
    smaller = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))
    opener = FakeOpener(smaller)
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders, opener)
    qtbot.waitUntil(lambda: len(window._pairs.selection.pairs) == 6, timeout=TIMEOUT_MS)
    window._pairs.set(select(PairSelection(), ("S2_D2", "S6_D6")))
    window.open_source(FileSpec("smaller.nirs", MAX_SPEED))
    qtbot.waitUntil(lambda: window._pairs.selection.pairs == ("S2_D2",), timeout=TIMEOUT_MS)
    window.show_tab("Signals")
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Signals"
    window.show_tab("Session")
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Session"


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


def test_saved_presets_reach_the_header_without_a_new_snapshot(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    recording: Recording,
) -> None:
    folders.presets.mkdir()
    save_preset(Preset("Mine", TS_INSPIRED.stages), folders.presets / "mine.json")
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders)
    wait_finished(qtbot, window)
    qtbot.waitUntil(lambda: window.header.view is not None, timeout=TIMEOUT_MS)

    assert (window.header.view.presets[-1].group, window.header.view.presets[-1].name) == (
        "Saved",
        "Mine",
    )
    window.presets.save(Preset("Other", TS_INSPIRED.stages), folders.presets / "other.json")
    assert window.header.view.presets[-1].name == "Other"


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


def test_restart_in_the_header_reopens_the_source_at_the_current_speed(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    old = file_session(recording, SETTINGS, speed=2.0)
    opener = FakeOpener(recording)
    window = open_window(qtbot, old, folders, opener)
    qtbot.waitUntil(lambda: window.header.view is not None, timeout=TIMEOUT_MS)
    assert window.header.restart_button.isVisibleTo(window)

    window.header.restart_button.click()

    assert opener.calls == [(FileSpec(SOURCE.path, 2.0), SETTINGS, None)]
    assert window.runner is not old


def test_the_restart_button_hides_without_a_file_transport(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=MAX_SPEED), folders)
    qtbot.waitUntil(lambda: window.header.view is not None, timeout=TIMEOUT_MS)
    window.close()  # stop the timer, so the next view stays

    window.header.update_view(dataclasses.replace(window.header.view, transport=None))

    assert not window.header.restart_button.isVisibleTo(window)
    assert not window.header.pause_button.isVisibleTo(window)


def test_a_seek_forward_goes_to_the_running_session(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    runner = file_session(recording, SETTINGS, speed=1.0)
    opener = FakeOpener(recording)
    window = open_window(qtbot, runner, folders, opener)
    qtbot.waitUntil(lambda: window.header.view is not None, timeout=TIMEOUT_MS)

    window.header.seek_bar.chosen.emit(0.5)

    qtbot.waitUntil(
        lambda: (window.runner.latest.stream.newest_time or 0.0) >= 59.5, timeout=TIMEOUT_MS
    )
    assert window.runner is runner
    assert opener.calls == []
    assert any(m.text.startswith("Seek to 59.9 s") for m in window.runner.latest.messages)


def test_a_seek_back_replays_up_to_the_position_in_a_new_session(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    old = file_session(recording, SETTINGS, speed=2.0, start_seconds=60.0, paused=True)
    opener = FakeOpener(recording)
    window = open_window(qtbot, old, folders, opener)
    qtbot.waitUntil(
        lambda: (
            window.runner.latest is not None and window.runner.latest.stream.newest_time == 59.75
        ),
        timeout=TIMEOUT_MS,
    )

    window.seek(30.0)

    assert opener.calls == [(FileSpec(SOURCE.path, 2.0, 30.0, True), SETTINGS, None)]
    assert not old.running
    qtbot.waitUntil(
        lambda: (
            window.runner.latest is not None
            and window.runner.latest.stream.state is RunState.PAUSED
            and window.runner.latest.stream.newest_time == 29.75
        ),
        timeout=TIMEOUT_MS,
    )
    assert all(trigger.time < 30.0 for trigger in window.runner.latest.triggers)


def test_a_seek_after_the_session_thread_died_opens_a_new_session(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    old = file_session(recording, SETTINGS, speed=1.0)
    opener = FakeOpener(recording)
    window = open_window(qtbot, old, folders, opener)
    qtbot.waitUntil(lambda: window.runner.latest is not None, timeout=TIMEOUT_MS)
    old.stop()

    window.seek(100.0)

    assert opener.calls == [(FileSpec(SOURCE.path, 1.0, 100.0, False), SETTINGS, None)]


def test_only_a_file_replay_seeks(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    runner = file_session(recording, SETTINGS, speed=1.0)
    opener = FakeOpener(recording)
    window = MainWindow(runner, StreamSpec("Aurora"), folders, opener=opener, interval_ms=10)
    qtbot.addWidget(window)
    qtbot.waitUntil(lambda: runner.latest is not None, timeout=TIMEOUT_MS)

    window.seek(50.0)
    window.seek(0.0)

    assert opener.calls == []
    assert window.runner is runner
    assert all(not m.text.startswith("Seek") for m in runner.latest.messages)


def test_dragging_the_seek_bar_previews_the_position(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
) -> None:
    window = open_window(qtbot, file_session(recording, SETTINGS, speed=1.0), folders)
    qtbot.waitUntil(lambda: window.header.view is not None, timeout=TIMEOUT_MS)
    bar, label = window.header.seek_bar, window.header.position_label

    bar.previewed.emit(0.25)
    shown = window.shown
    qtbot.waitUntil(lambda: window.shown > shown + 2, timeout=TIMEOUT_MS)

    assert label.text() == "→ 29.9 / 119.8 s"
    bar.previewed.emit(None)
    assert label.text() == window.header.view.transport.position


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


def test_closing_with_unsaved_changes_asks_first(
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
    folders: AppFolders,
    recording: Recording,
) -> None:
    monkeypatch.setattr(main_module, "TABS", {"First": UnsavedTab, "Second": CountingTab})
    asked: list[str] = []
    answers = [False, True]

    def confirm_close(parent: object, text: str) -> bool:
        asked.append(text)
        return answers[len(asked) - 1]

    monkeypatch.setattr(main_module, "confirm_close", confirm_close)
    runner = file_session(recording, SETTINGS, speed=MAX_SPEED)
    window = open_window(qtbot, runner, folders)

    window.close()

    assert asked == ["Protocol mine has unsaved changes."]
    assert window.isVisible()
    assert runner.running

    window.close()

    assert len(asked) == 2
    assert not window.isVisible()
    assert not runner.running
    window.tabs.widget(0).text = ""  # nothing left to ask about when the test closes it again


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
