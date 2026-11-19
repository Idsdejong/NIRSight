"""Experiment tab: a fake outlet and clock run a three-step design to completed with its log,
Esc's abort writes an aborted log, and a countdown sends nothing until the run starts."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.tabs.experiment import CUES, SETUP, ExperimentTab
from fnirs_analyses.app.triggers import Triggers
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.json_files import read_json
from fnirs_analyses.core.stimulus import Phase, RunDesign, StimulusConfig, TrialOrder
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.session.dataset import load_config, save_config
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.stimulus import save_designs
from tests.fnirs_analyses.app.tabs.test_tabs import context

pytestmark = pytest.mark.qt

DESIGN = RunDesign(
    "short", Phase(1, 5.0), ((3, 1),), 10.0, None, TrialOrder.LISTED, end=Phase(8, 2.0)
)
MARKERS = MarkerMap(
    (
        MarkerEntry("1", "start", Role.BASELINE),
        MarkerEntry("3", "task a", Role.TASK),
        MarkerEntry("8", "end", Role.IGNORE),
    )
)


class FakeOutlet:
    """Records what is sent, stamping each value with a count."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.sent: list[int] = []
        self.has_consumers = True
        self.closed = False

    def send(self, value: int) -> float:
        self.sent.append(value)
        return 1000.0 + len(self.sent)

    def close(self) -> None:
        self.closed = True


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def ready(dataset: Path) -> Path:
    """Return the dataset with the marker map and the short design."""
    save_config(dataset, replace(load_config(dataset), settings=_settings(dataset)))
    save_designs(dataset, StimulusConfig("Trigger", (DESIGN,)))
    return dataset


def _settings(dataset: Path):
    return replace(load_config(dataset).settings, markers=MARKERS)


def make_tab(qtbot: QtBot, folders: AppFolders, dataset: Path) -> tuple[ExperimentTab, list]:
    outlets: list[FakeOutlet] = []

    def open_outlet(name: str) -> FakeOutlet:
        outlets.append(FakeOutlet(name))
        return outlets[-1]

    spec = FileSpec(str(recording_path(dataset, "01", "motor", 1)))
    clock = Clock()
    tab = ExperimentTab(
        replace(context(folders), source=lambda: spec, triggers=Triggers(open_outlet)),
        clock=clock,
        now=lambda: datetime(2026, 11, 16, 10, 0, tzinfo=UTC),
        tick_ms=10_000,
    )
    tab.clock = clock  # type: ignore[attr-defined]
    qtbot.addWidget(tab)
    tab.show()
    return tab, outlets


def test_a_run_completes_with_its_log(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, ready: Path
) -> None:
    tab, outlets = make_tab(qtbot, folders, ready)

    assert tab.sidebar.dataset.currentText() == "study"
    assert tab.view is not None and tab.view.summary == "3 steps · 0:17 · listed order"
    # the dataset has run designs, so its trigger stream opened without a click
    assert [outlet.name for outlet in outlets] == ["Trigger"]
    assert tab.sidebar.stream_name.text() == "Trigger"
    assert tab.setup.start_button.isEnabled()
    assert tab.sidebar.test.isEnabled()  # no capture runs

    tab.setup.start_button.click()

    assert tab.running and tab.stack.currentIndex() == CUES
    assert outlets[0].sent == [1] and tab.cues.text == "+"
    tab.clock.now = 5.01
    tab.tick()
    assert outlets[0].sent == [1, 3] and tab.cues.text == "TASK A"
    tab.clock.now = 15.5
    tab.tick()
    assert outlets[0].sent == [1, 3, 8]
    assert tab.running
    tab.clock.now = 17.0
    tab.tick()

    assert not tab.running and tab.stack.currentIndex() == SETUP
    logs = list((ready / "sourcedata" / "nirsight").glob("stimulus_*.json"))
    assert [path.name for path in logs] == ["stimulus_20261116T100000Z.json"]
    log = read_json(logs[0])
    assert log["state"] == "completed"
    assert [row["sent_offset_seconds"] for row in log["steps"]] == [0.0, 5.01, 15.5]
    assert [row["lsl_time"] for row in log["steps"]] == [1001.0, 1002.0, 1003.0]
    assert tab.last_run.startswith("Last run completed: 3 of 3 triggers sent")


def test_a_late_tick_sends_every_step_it_missed(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, ready: Path
) -> None:
    tab, outlets = make_tab(qtbot, folders, ready)
    tab.setup.start_button.click()

    tab.clock.now = 16.0
    tab.tick()

    assert outlets[0].sent == [1, 3, 8]
    assert tab.cues.text == "+"


def test_abort_writes_an_aborted_log_and_quitting_closes_the_outlet(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, ready: Path
) -> None:
    tab, outlets = make_tab(qtbot, folders, ready)
    tab.setup.start_button.click()
    tab.clock.now = 6.0
    tab.tick()

    tab.abort()

    log = read_json(next((ready / "sourcedata" / "nirsight").glob("stimulus_*.json")))
    assert log["state"] == "aborted"
    assert log["steps"][2]["sent_offset_seconds"] is None
    assert tab.last_run.startswith("Last run aborted: 2 of 3 triggers sent")
    tab.shut_down()
    assert outlets[0].closed and tab.outlet is None


def test_a_countdown_sends_nothing_until_the_run_starts(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, ready: Path
) -> None:
    tab, outlets = make_tab(qtbot, folders, ready)
    tab.setup.countdown_seconds.setValue(3)
    logs = ready / "sourcedata" / "nirsight"

    tab.setup.start_button.click()

    assert tab.running and tab.stack.currentIndex() == CUES
    assert tab.cues.text == "3" and outlets[0].sent == []
    tab.clock.now = 1.5
    tab.tick()
    assert tab.cues.text == "2" and outlets[0].sent == []
    assert not list(logs.glob("stimulus_*.json"))
    tab.clock.now = 3.0
    tab.tick()
    assert outlets[0].sent == [1] and tab.cues.text == "+"
    tab.clock.now = 8.01
    tab.tick()
    assert outlets[0].sent == [1, 3]  # onsets count from the run's start, after the countdown
    tab.clock.now = 18.0
    tab.tick()
    tab.clock.now = 20.0
    tab.tick()

    assert not tab.running
    log = read_json(next(logs.glob("stimulus_*.json")))
    assert log["state"] == "completed"
    offsets = [row["sent_offset_seconds"] for row in log["steps"]]
    assert offsets == pytest.approx([0.0, 5.01, 15.0])


def test_esc_during_the_countdown_cancels_without_a_log(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, ready: Path
) -> None:
    tab, outlets = make_tab(qtbot, folders, ready)
    tab.setup.countdown_seconds.setValue(5)
    tab.setup.start_button.click()

    tab.cues.abort_requested.emit()  # Esc: nothing was sent, so no question

    assert not tab.running and tab.stack.currentIndex() == SETUP
    tab.clock.now = 10.0
    tab.tick()
    assert outlets[0].sent == []
    assert not list((ready / "sourcedata" / "nirsight").glob("stimulus_*.json"))
    assert tab.last_run == ""


def test_a_dataset_without_designs_says_so(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, dataset: Path
) -> None:
    tab, outlets = make_tab(qtbot, folders, dataset)

    assert tab.view is not None and tab.view.designs == ()
    assert "stimulus.json" in tab.setup.start_note.text()
    assert outlets == [] and tab.outlet is None  # nothing to send, so no trigger stream
