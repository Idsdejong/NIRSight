"""Live app controls: threaded discovery, Connect into a new recording, freeze, and Stop and
Discard of the capture."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from threading import Event, get_ident

import numpy as np
import pytest
from PySide6.QtCore import QObject, Signal

from fnirs_analyses.app.discovery import StreamDiscovery
from fnirs_analyses.app.main import MainWindow
from fnirs_analyses.app.tabs.base import TabContext
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.triggers import Triggers
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.header import StreamTransportView, header_view
from fnirs_analyses.app.views.session.streams import Discovery, MarkerMode
from fnirs_analyses.core.stimulus import Phase, RunDesign, StimulusConfig, TrialOrder
from fnirs_analyses.formats.bids.paths import capture_path, recording_path
from fnirs_analyses.session.capture import Capture, CaptureStatus
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream
from fnirs_analyses.session.snapshot import RunState
from fnirs_analyses.session.stimulus import save_designs
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt
DATA = LslStream("data", "NIRS", "data-id", "host", 8, 4.0)
MARKERS = LslStream("events", "Markers", "marker-id", "host", 1, 0.0)
DESIGN = RunDesign("short", Phase(1, 5.0), ((3, 1),), 10.0, None, TrialOrder.LISTED)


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


def snapshot(capture: CaptureStatus | None = None):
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
        capture=capture,
    )


def captured(target: Path) -> CaptureStatus:
    """Write a capture of 30 s of the synthetic recording for ``target``; return its status."""
    recording = helpers.as_recording(helpers.synthetic_recording())
    capture = Capture(capture_path(target), FileSource(recording).info, "01")
    count = int(np.searchsorted(recording.times, 30.0))
    origin = recording.times[0]
    capture.write(
        recording.times[:count] - origin,
        recording.intensities[:count],
        np.array([1.0]),
        np.array(["1"]),
    )
    capture.close()
    return capture.status()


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


def test_connect_captures_into_the_next_run_of_the_subject(qtbot, themed, folders, dataset) -> None:
    source = FileSpec(str(recording_path(dataset, "01", "motor", 1).absolute()))
    opened = []
    discovery = FakeDiscovery()
    tab = SessionTab(
        TabContext(lambda c: None, opened.append, lambda: source, folders), discovery=discovery
    )
    qtbot.addWidget(tab)
    current = snapshot()
    tab.update_snapshot(replace(current, source=replace(current.source, kind="file")))
    tab.show()
    tab.sidebar.kinds.button(1).click()
    assert discovery.calls == 1 and tab.streams.isVisible()
    assert tab.sidebar.datasets.isVisible() and tab.sidebar.datasets.currentText() == "study"
    tab.streams.discover_button.click()
    assert discovery.calls == 2
    tab.sidebar.marker_buttons[MarkerMode.NONE].click()
    tab.streams.table.row_activated.emit(0)
    assert opened == []
    assert not tab.streams.connect_button.isEnabled()  # no subject yet
    tab.streams.fields.subject.textEdited.emit("01")
    assert tab.streams.fields.run.value() == 3
    assert tab.streams.connect_button.isEnabled()

    tab.streams.connect_button.click()

    target = recording_path(dataset, "01", "motor", 3).absolute()
    assert opened == [LslSpec(DATA, None, str(target))]  # sub-01's age is in participants.tsv


class FakeOutlet:
    def __init__(self, name: str) -> None:
        self.name = name
        self.stream = LslStream(name, "Markers", f"nirsight-{name}", "host", 1, 0.0)
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_connect_reads_the_experiment_tabs_triggers_for_a_dataset_with_designs(
    qtbot, themed, folders, dataset
) -> None:
    save_designs(dataset, StimulusConfig("Trigger", (DESIGN,)))
    source = FileSpec(str(recording_path(dataset, "01", "motor", 1).absolute()))
    opened = []
    triggers = Triggers(FakeOutlet)
    tab = SessionTab(
        TabContext(lambda c: None, opened.append, lambda: source, folders, triggers=triggers),
        discovery=FakeDiscovery(),
    )
    qtbot.addWidget(tab)
    current = snapshot()
    tab.update_snapshot(replace(current, source=replace(current.source, kind="file")))
    tab.show()
    assert triggers.outlet is None  # a file source needs no trigger stream

    tab.sidebar.kinds.button(1).click()

    assert tab.sidebar.marker_buttons[MarkerMode.EXPERIMENT].isChecked()
    assert triggers.outlet is not None and triggers.outlet.name == "Trigger"
    tab.streams.table.row_activated.emit(0)
    tab.streams.fields.subject.textEdited.emit("01")
    tab.streams.connect_button.click()
    target = recording_path(dataset, "01", "motor", 3).absolute()
    assert opened == [LslSpec(DATA, triggers.outlet.stream, str(target))]


def test_freeze_keeps_analysis_still_and_session_live(qtbot, themed, folders, dataset) -> None:
    first = snapshot()
    runner = Runner(first)
    spec = LslSpec(DATA, MARKERS, str(recording_path(dataset, "01", "motor", 3)))
    window = MainWindow(
        runner, spec, folders, opener=lambda *a, **k: Runner(first), interval_ms=10000
    )
    qtbot.addWidget(window)
    window.show()
    window.show_tab("Signals")
    window._tick()
    assert window.dataset == dataset.absolute()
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
    window._capture = None  # nothing was captured; closing must not finalize
    window.close()


def capturing_window(qtbot, folders, dataset, opened):
    target = recording_path(dataset, "01", "motor", 3)
    status = captured(target)
    runner = Runner(snapshot(status))

    def opener(source, settings, *, model=None):
        opened.append(source)
        return Runner(snapshot())

    spec = LslSpec(DATA, MARKERS, str(target))
    window = MainWindow(runner, spec, folders, opener=opener, interval_ms=10000)
    qtbot.addWidget(window)
    window._tick()
    return window, runner, target


def test_stop_finalizes_the_capture_and_opens_the_recording_at_its_end(
    qtbot, themed, folders, dataset
) -> None:
    opened = []
    window, runner, target = capturing_window(qtbot, folders, dataset, opened)
    window_status = runner.latest.capture
    transport = window.header.stream_transport
    assert transport.stop_button.isEnabled() and transport.discard_button.isEnabled()
    assert "sub-01_task-motor_run-03" in window.header.view.transport.details

    transport.stop_button.click()

    assert not runner.running
    assert target.is_file() and not capture_path(target).exists()
    assert opened == [FileSpec(str(target), start_seconds=window_status.seconds)]
    assert window.capturing is None
    window.close()


def test_discard_deletes_the_capture_and_ends_it(qtbot, themed, folders, dataset) -> None:
    opened = []
    window, runner, target = capturing_window(qtbot, folders, dataset, opened)

    window.header.stream_transport.discard_button.click()

    assert not runner.running and opened == []
    assert not capture_path(target).exists() and not target.exists()
    assert "discarded" in window.message_bar.view.text
    transport = window.header.view.transport
    assert not transport.capturing and transport.details == "Capture ended"
    assert not window.header.stream_transport.stop_button.isEnabled()
    window.close()


def test_opening_another_source_while_capturing_counts_as_stop(
    qtbot, themed, folders, dataset
) -> None:
    opened = []
    window, runner, target = capturing_window(qtbot, folders, dataset, opened)
    other = FileSpec(str(recording_path(dataset, "01", "motor", 1)))

    window.open_source(other)

    assert opened == [other]
    assert target.is_file() and not capture_path(target).exists()
    assert window.capturing is None
    window.close()


def test_a_finalization_that_fails_keeps_the_capture_and_says_so(
    qtbot, themed, folders, dataset
) -> None:
    opened = []
    window, runner, target = capturing_window(qtbot, folders, dataset, opened)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"")  # the recording appeared meanwhile

    window.stop_capture()

    assert opened == []
    assert capture_path(target).is_file()
    assert "stays in sourcedata/nirsight" in window.message_bar.view.text
    window.close()


def test_stream_header_stalled_failed_frozen_and_capture() -> None:
    current = snapshot(CaptureStatus("x/sub-01_task-motor_run-03_nirs.snirf", 312.0, 1220, 10))
    stalled = replace(
        current, stream=replace(current.stream, state=RunState.STALLED, idle_seconds=7.2)
    )
    view = header_view(stalled, None, 30.0).transport
    assert isinstance(view, StreamTransportView)
    assert "Frozen at 30.0 s" in view.state and "no data for 7.2 s" in view.state.lower()
    assert view.state_status is Status.WARNING
    assert view.details == "Capturing 05:12 · 1 220 samples · 10 markers · sub-01_task-motor_run-03"
    failed = header_view(current, "OSError: disk full").transport
    assert failed.state_status is Status.BAD
    assert failed.state == "Failed: OSError: disk full"
    assert failed.capturing  # Stop and Discard still end a failed capture
    assert header_view(current, None, capturing=False).transport.details == "Capture ended"
