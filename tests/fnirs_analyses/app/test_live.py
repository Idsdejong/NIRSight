"""Live app controls: threaded discovery, deliberate connection, montage, recording and freeze."""

from __future__ import annotations

from dataclasses import replace
from threading import Event, get_ident

import pytest
from PySide6.QtCore import QObject, Signal

from fnirs_analyses.app.discovery import StreamDiscovery
from fnirs_analyses.app.main import MainWindow
from fnirs_analyses.app.tabs.base import TabContext
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.header import StreamTransportView, header_view
from fnirs_analyses.app.views.session.streams import Discovery, MarkerMode
from fnirs_analyses.core.montage import save_montage
from fnirs_analyses.recorder import RecordingStatus
from fnirs_analyses.session.commands import SetMontage, StartRecording, StopRecording
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream
from fnirs_analyses.session.snapshot import RunState
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt
DATA = LslStream("data", "NIRS", "data-id", "host", 8, 4.0)
MARKERS = LslStream("events", "Markers", "marker-id", "host", 1, 0.0)


class FakeDiscovery(QObject):
    """A synchronous discovery for widget tests."""

    finished = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def start(self) -> None:
        self.calls += 1
        self.finished.emit(Discovery((DATA, MARKERS)))


class Runner:
    """Mutable snapshots without an engine thread, for deterministic window tests."""

    def __init__(self, latest) -> None:
        self.latest = latest
        self.sequence = 1
        self.error = None
        self.commands = []
        self.running = False

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def submit(self, command) -> None:
        self.commands.append(command)


def snapshot():
    recording = helpers.as_recording(helpers.synthetic_recording())
    first = helpers.session_at(recording, 30.0)
    return replace(
        first,
        source=replace(first.source, kind="lsl", montage=None),
        stream=replace(
            first.stream,
            progress=None,
            state=RunState.RUNNING,
            backlog_seconds=0.0,
            idle_seconds=0.0,
            clock_offset_seconds=0.0004,
        ),
    )


def test_discovery_is_threaded_and_ignores_overlap(qtbot) -> None:
    gate = Event()
    calls = []

    def discover():
        calls.append(get_ident())
        assert gate.wait(3.0)
        return (DATA, MARKERS)

    worker = StreamDiscovery(discover=discover)
    worker.start()
    qtbot.waitUntil(lambda: len(calls) == 1)
    worker.start()
    with qtbot.waitSignal(worker.finished, timeout=3000) as result:
        gate.set()
    assert result.args[0].streams == (DATA, MARKERS)
    assert len(calls) == 1 and calls[0] != get_ident()


def test_stream_choices_connect_recording_and_montage(qtbot, themed, folders, tmp_path) -> None:
    source = FileSpec("source.nirs")
    commands, opened = [], []
    folders = replace(folders, montages=tmp_path / "montages", recordings=tmp_path / "recordings")
    folders.montages.mkdir()
    montage = helpers.as_recording(helpers.synthetic_recording()).montage
    save_montage(montage, folders.montages / "montage.json")
    discovery = FakeDiscovery()
    tab = SessionTab(
        TabContext(commands.append, opened.append, lambda: source, folders), discovery=discovery
    )
    qtbot.addWidget(tab)
    current = snapshot()
    tab.update_snapshot(replace(current, source=replace(current.source, kind="file")))
    tab.show()
    tab.sidebar.kinds.button(1).click()
    assert discovery.calls == 1 and tab.streams.isVisible()
    tab.streams.discover_button.click()
    assert discovery.calls == 2
    tab.sidebar.marker_buttons[MarkerMode.NONE].click()
    tab.streams.table.row_activated.emit(0)
    assert opened == []
    assert tab.recording.checkbox.isChecked()
    tab.streams.connect_button.click()
    assert opened == [LslSpec(DATA, None, str(folders.recordings))]
    source = LslSpec(DATA, MARKERS)
    tab.update_snapshot(current)
    tab.montage.combo.activated.emit(1)
    assert commands[-1] == SetMontage(montage)
    tab.recording.checkbox.click()
    assert commands[-1] == StartRecording(str(folders.recordings))
    active = RecordingStatus(str(folders.recordings), "session-folder", 312.0, 1220, 10)
    tab.update_snapshot(replace(current, recording=active))
    assert tab.recording.checkbox.isChecked()
    tab.recording.checkbox.click()
    assert commands[-1] == StopRecording()
    assert "05:12" in header_view(replace(current, recording=active), None).transport.details


def test_freeze_keeps_analysis_still_session_live_and_reconnects(qtbot, themed, folders) -> None:
    first = snapshot()
    runner = Runner(first)
    opened = []

    def opener(source, settings, *, bundle=None):
        opened.append(source)
        return Runner(runner.latest)

    spec = LslSpec(DATA, MARKERS)
    window = MainWindow(runner, spec, folders, opener=opener, interval_ms=10000)
    qtbot.addWidget(window)
    window.show()
    window.show_tab("Signals")
    window._tick()
    window.header.stream_transport.pause_button.click()
    frozen = window.tabs.currentWidget()._snapshot
    assert frozen is first
    assert window.header.view.transport.frozen
    second = replace(first, stream=replace(first.stream, newest_time=40.0))
    runner.latest, runner.sequence = second, 2
    window._tick()
    assert window.tabs.currentWidget()._snapshot is frozen
    window.show_tab("Session")
    assert window.tabs.currentWidget()._snapshot is second
    window.show_tab("Signals")
    assert window.tabs.currentWidget()._snapshot is frozen
    window.header.stream_transport.pause_button.click()
    assert window.tabs.currentWidget()._snapshot is second
    window.freeze(True)
    window.open_source(None)
    assert opened[-1] == spec and window._frozen is None
    # Recording state on the latest snapshot controls reconnect, rather than the initial spec.
    root = "recordings"
    window.runner.latest = replace(second, recording=RecordingStatus(root, "folder", 40.0, 160, 2))
    window.open_source(None)
    assert opened[-1].record_to == root
    window.freeze(True)
    window.open_source(FileSpec("next.snirf"))
    assert window._frozen is None
    window.close()


def test_stream_header_stalled_failed_frozen_and_recording_error() -> None:
    current = snapshot()
    stalled = replace(
        current, stream=replace(current.stream, state=RunState.STALLED, idle_seconds=7.2)
    )
    view = header_view(stalled, None, 30.0).transport
    assert isinstance(view, StreamTransportView)
    assert "Frozen at 30.0 s" in view.state and "No data for 7.2 s".lower() in view.state.lower()
    assert view.state_status is Status.WARNING
    failed = header_view(current, "device failed").transport
    assert failed.state_status is Status.BAD
    assert failed.state == "Failed: device failed"
    error = RecordingStatus("root", None, 0.0, 0, 0, "disk full")
    view = header_view(replace(current, recording=error), None).transport
    assert view.details == "Recording stopped: disk full" and view.details_status is Status.BAD
    assert view.state_status is None
