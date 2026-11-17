"""Tests for app/main.py: the window shows snapshots, sends commands, updates only the visible tab,
opens sources with the current settings and model (also from the Session tab), keeps the
dataset's nirsight.json, restarts and seeks from the transport row, and stops its runner on
close."""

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
from fnirs_analyses.app.tabs.base import AppFolders, Tab, TabContext
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import import_recording
from fnirs_analyses.session.commands import SetMarkers
from fnirs_analyses.session.dataset import (
    DatasetConfig,
    list_recordings,
    load_config,
    model_path,
    new_dataset,
    save_config,
)
from fnirs_analyses.session.factory import FileSpec, SourceSpec, file_session
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import RunState, Snapshot
from fnirs_analyses.sources.file import MAX_SPEED
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt

SETTINGS = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))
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


class FakeOpener:
    """An opener that records its calls and returns a runner on ``recording``, or raises."""

    def __init__(self, recording: Recording, error: Exception | None = None) -> None:
        self.recording = recording
        self.error = error
        self.calls: list[tuple[SourceSpec, SessionSettings, str | None]] = []

    def __call__(
        self, source: SourceSpec, settings: SessionSettings, *, model: str | None = None
    ) -> SessionRunner:
        self.calls.append((source, settings, model))
        if self.error is not None:
            raise self.error
        return file_session(
            self.recording,
            settings,
            speed=source.speed,
            model=model,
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
    *,
    source: SourceSpec = SOURCE,
) -> MainWindow:
    extra = {} if opener is None else {"opener": opener}
    window = MainWindow(runner, source, folders, interval_ms=10, **extra)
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
    assert window.header.source_chip.details == "8 channels · 4.00 Hz · markers from file"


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


def test_opening_a_source_carries_the_settings_and_model(
    qtbot: QtBot,
    folders: AppFolders,
    recording: Recording,
    tmp_path: Path,
) -> None:
    helpers.fixture_model(tmp_path / "model.json", recording)
    old = file_session(recording, SETTINGS, speed=MAX_SPEED, model=tmp_path / "model.json")
    opener = FakeOpener(recording)
    window = open_window(qtbot, old, folders, opener)
    wait_finished(qtbot, window)

    window.open_source(None)

    assert opener.calls == [(SOURCE, SETTINGS, os.fspath(tmp_path / "model.json"))]
    assert window.runner is not old
    assert not old.running
    snapshot = wait_finished(qtbot, window)
    assert snapshot.model.path == os.fspath(tmp_path / "model.json")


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
    assert all(marker.time < 30.0 for marker in window.runner.latest.markers)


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


def test_opening_a_recording_from_the_session_tab_changes_the_source(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, recording: Recording, dataset: Path
) -> None:
    first, second = list_recordings(dataset)
    runner = file_session(recording, SETTINGS, speed=MAX_SPEED)
    window = open_window(qtbot, runner, folders, source=FileSpec(first, MAX_SPEED))
    window.tabs.setCurrentIndex(list(TABS).index("Session"))
    qtbot.waitUntil(lambda: window.shown >= 1, timeout=TIMEOUT_MS)  # the settings to carry over

    sidebar = window.tabs.currentWidget().sidebar
    sidebar.recordings.setCurrentRow(1)
    sidebar.open_button.click()

    chip = window.header.source_chip
    qtbot.waitUntil(
        lambda: chip.value == "File · study · sub-01_task-motor_run-02", timeout=TIMEOUT_MS
    )
    assert chip.details == "8 channels · 4.00 Hz · markers from file"
    assert window.runner.latest.settings == SETTINGS
    assert window.runner.latest.source.participant_age_years == 30
    window.close()


def test_the_window_starts_blank_on_the_session_tab_and_opens_a_recording(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, recording: Recording, dataset: Path
) -> None:
    save_config(dataset, DatasetConfig("motor", SETTINGS))
    opener = FakeOpener(recording)
    window = MainWindow(None, None, folders, opener=opener, interval_ms=10)
    qtbot.addWidget(window)
    window.show()
    tab = window.tabs.currentWidget()

    assert window.runner is None
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Session"
    assert not tab.cards.isVisible()
    window.open_source(None)  # Restart with nothing open does nothing
    assert opener.calls == []

    tab.sidebar.datasets.setCurrentIndex(0)
    tab.sidebar.recordings.setCurrentRow(0)
    tab.sidebar.open_button.click()

    first = list_recordings(dataset)[0].absolute()
    assert opener.calls == [(FileSpec(str(first), 1.0), SETTINGS, None)]
    assert window.dataset == dataset.absolute()
    qtbot.waitUntil(lambda: window.shown >= 1, timeout=TIMEOUT_MS)
    assert tab.cards.isVisible()
    window.close()


def test_the_dataset_config_follows_the_settings_and_is_saved_on_close(
    qtbot: QtBot, folders: AppFolders, recording: Recording, dataset: Path
) -> None:
    run = list_recordings(dataset)[0]
    runner = file_session(recording, SETTINGS, speed=MAX_SPEED)
    window = open_window(qtbot, runner, folders, source=FileSpec(run, MAX_SPEED))
    qtbot.waitUntil(lambda: window.shown >= 1, timeout=TIMEOUT_MS)
    assert load_config(dataset) == DatasetConfig("motor")  # the loaded settings aren't rewritten

    renamed = MarkerMap((MarkerEntry("1", "start", Role.BASELINE),))
    window.runner.submit(SetMarkers(renamed))

    qtbot.waitUntil(lambda: load_config(dataset).settings.markers == renamed, timeout=TIMEOUT_MS)
    assert load_config(dataset).task == "motor"
    (dataset / "nirsight.json").unlink()
    window.close()
    assert load_config(dataset).settings.markers == renamed


def test_another_datasets_recording_opens_with_that_datasets_settings_and_model(
    qtbot: QtBot, folders: AppFolders, recording: Recording, dataset: Path
) -> None:
    other = new_dataset(folders.bids, "other", "rest")
    target = recording_path(other, "02", "rest", 1)
    import_recording(list_recordings(dataset)[0], target)
    helpers.fixture_model(model_path(other, "lda"), recording)
    theirs = SessionSettings(MarkerMap((MarkerEntry("9", "go", Role.TASK),)), FirstSeconds(5.0))
    save_config(other, DatasetConfig("rest", theirs, "lda"))
    opener = FakeOpener(recording)
    runner = file_session(recording, SETTINGS, speed=MAX_SPEED)
    run = list_recordings(dataset)[0]
    window = open_window(qtbot, runner, folders, opener, source=FileSpec(run, MAX_SPEED))
    qtbot.waitUntil(lambda: window.shown >= 1, timeout=TIMEOUT_MS)

    window.open_source(FileSpec(target, MAX_SPEED))

    assert opener.calls == [(FileSpec(target, MAX_SPEED), theirs, model_path(other, "lda"))]
    assert window.dataset == other.absolute()
    assert load_config(dataset).settings == SETTINGS  # saved once more before switching
    window.close()


@pytest.mark.parametrize("restart", [False, True])
def test_without_a_snapshot_a_dataset_source_opens_with_the_saved_settings(
    qtbot: QtBot, folders: AppFolders, recording: Recording, dataset: Path, restart: bool
) -> None:
    # A session that never made a snapshot (a stream not sending yet, a file that failed) has no
    # settings to carry over: the next one in its dataset gets the saved ones, not the defaults,
    # which the first save would write over them.
    save_config(dataset, DatasetConfig("motor", SETTINGS))
    first, second = list_recordings(dataset)[:2]
    opener = FakeOpener(recording)
    window = MainWindow(None, FileSpec(first, MAX_SPEED), folders, opener=opener, interval_ms=10)
    qtbot.addWidget(window)

    window.open_source(None if restart else FileSpec(second, MAX_SPEED))

    assert opener.calls[0][1] == SETTINGS
    qtbot.waitUntil(lambda: window.shown >= 1, timeout=TIMEOUT_MS)
    assert load_config(dataset).settings == SETTINGS
    window.close()
