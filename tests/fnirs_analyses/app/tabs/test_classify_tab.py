"""Tests for app/tabs/classify: each state renders, the sidebar sends its commands, and the strip
paints at any width."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.app.tabs.classify import ClassifyTab
from fnirs_analyses.app.views.classify import classify_view
from fnirs_analyses.app.views.classify.now import NowKind
from fnirs_analyses.app.widgets.class_strip import ClassStrip
from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.session.commands import (
    Command,
    LoadModel,
    SetMarkers,
    SetPredictAlways,
    StopModel,
)
from fnirs_analyses.session.dataset import list_recordings, model_path
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt

FIRST_20 = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(1))


@pytest.fixture(scope="module")
def model_file(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    folder = tmp_path_factory.mktemp("models") / "model.json"
    helpers.fixture_model(folder, recording)
    return folder


def snapshots(recording: Recording, model_file: Path) -> dict[str, Snapshot]:
    load = [LoadModel(model_file)]
    return {
        "no model": helpers.session_at(recording, 50.0, FIRST_20),
        "warming up": helpers.session_at(recording, 12.0, FIRST_20, load),
        "running": helpers.session_at(recording, 60.0, FIRST_20, load),
        "blocked": helpers.session_at(
            recording, 60.0, SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers()), load
        ),
        "no marker map": helpers.session_at(recording, 60.0, SessionSettings(), load),
        "no marker stream": helpers.session_at(
            dataclasses.replace(recording, markers=()), 60.0, FIRST_20, load
        ),
    }


@pytest.fixture
def submitted() -> list[Command]:
    return []


@pytest.fixture
def tab(qtbot: QtBot, themed: QApplication, folders: AppFolders, submitted: list) -> ClassifyTab:
    context = TabContext(submitted.append, lambda source: None, lambda: FileSpec("x.nirs"), folders)
    tab = ClassifyTab(context)
    qtbot.addWidget(tab)
    tab.resize(1200, 900)
    return tab


STATES = ["no model", "warming up", "running", "blocked", "no marker map", "no marker stream"]


@pytest.mark.parametrize("state", STATES)
def test_each_state_renders(
    tab: ClassifyTab, recording: Recording, model_file: Path, state: str
) -> None:
    snapshot = snapshots(recording, model_file)[state]

    tab.update_snapshot(snapshot)

    assert tab.view == classify_view(snapshot)
    assert not tab.grab().isNull()
    assert tab.checks.isHidden() == (state == "no model")


def test_a_waiting_model_renders(tab: ClassifyTab, tmp_path: Path, recording: Recording) -> None:
    folder = tmp_path / "markers_model"
    helpers.fixture_model(folder, recording, rule=BaselineMarkers())
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers())
    session = helpers.session_until(recording, 60.0, settings, [LoadModel(folder)])
    session.step([SetMarkers(MarkerMap())])

    tab.update_snapshot(session.snapshot())

    assert tab.view.now.kind is NowKind.WAITING
    assert tab.now.view == tab.view.now
    assert not tab.grab().isNull()


def test_the_running_tab_shows_the_scores(
    tab: ClassifyTab, recording: Recording, model_file: Path
) -> None:
    tab.update_snapshot(snapshots(recording, model_file)["running"])

    assert tab.scores.tiles[0].view.suffix == "chance 0.50"
    assert tab.scores.trials.isVisibleTo(tab.scores)
    assert tab.strip.strip.view.rows[0].label == "Predicted"
    assert tab.checks.lines.view[0].label == "Channels"


def test_without_markers_the_tab_shows_the_behaviour(
    tab: ClassifyTab, recording: Recording, model_file: Path
) -> None:
    tab.update_snapshot(snapshots(recording, model_file)["no marker stream"])

    assert tab.strip.strip.view.rows[0].label == "Predicted"
    assert tab.scores.behaviour.isVisibleTo(tab.scores)
    assert tab.scores.behaviour.tiles[0].view.caption == "switches per minute"
    assert not tab.scores.tiles[0].isVisibleTo(tab.scores)
    assert not tab.scores.trials.isVisibleTo(tab.scores)


@pytest.fixture
def in_dataset(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    submitted: list,
    dataset: Path,
    recording: Recording,
) -> ClassifyTab:
    """The tab on a recording of the ``dataset`` fixture, which has the model ``lda``."""
    helpers.fixture_model(model_path(dataset, "lda"), recording)
    run = list_recordings(dataset)[0]
    context = TabContext(submitted.append, lambda source: None, lambda: FileSpec(run), folders)
    tab = ClassifyTab(context)
    qtbot.addWidget(tab)
    return tab


def test_the_model_combo_lists_the_datasets_models_and_loads_one(
    in_dataset: ClassifyTab, recording: Recording, dataset: Path, submitted: list
) -> None:
    in_dataset.update_snapshot(helpers.session_at(recording, 50.0, FIRST_20))
    combo = in_dataset.sidebar.model_combo

    assert [combo.itemText(i) for i in range(combo.count())] == ["None", "lda"]
    assert combo.currentIndex() == 0
    combo.activated.emit(1)
    assert submitted == [LoadModel(model_path(dataset, "lda"))]


def test_a_live_stream_lists_the_models_of_its_captures_dataset(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    recording: Recording,
    dataset: Path,
) -> None:
    helpers.fixture_model(model_path(dataset, "lda"), recording)
    stream = LslStream("data", "NIRS", "data-id", "host", 8, 4.0)
    capture = str(recording_path(dataset, "01", "motor", 3))
    context = TabContext(
        lambda command: None, lambda source: None, lambda: LslSpec(stream, None, capture), folders
    )
    tab = ClassifyTab(context)
    qtbot.addWidget(tab)

    tab.update_snapshot(helpers.session_at(recording, 50.0, FIRST_20))

    combo = tab.sidebar.model_combo
    assert combo.isEnabled()
    assert [combo.itemText(i) for i in range(combo.count())] == ["None", "lda"]


def test_choosing_none_stops_the_running_model(
    in_dataset: ClassifyTab, recording: Recording, dataset: Path, submitted: list
) -> None:
    load = [LoadModel(model_path(dataset, "lda"))]
    in_dataset.update_snapshot(helpers.session_at(recording, 60.0, FIRST_20, load))
    combo = in_dataset.sidebar.model_combo
    assert combo.currentIndex() == 1

    combo.activated.emit(0)

    assert submitted == [StopModel()]


def test_without_a_dataset_the_model_combo_is_off(
    tab: ClassifyTab, recording: Recording, submitted: list
) -> None:
    tab.update_snapshot(helpers.session_at(recording, 50.0, FIRST_20))

    assert not tab.sidebar.model_combo.isEnabled()
    tab.sidebar.model_combo.activated.emit(0)
    assert submitted == []


def test_stop_sends_stop_model(
    tab: ClassifyTab, recording: Recording, model_file: Path, submitted: list
) -> None:
    tab.update_snapshot(snapshots(recording, model_file)["running"])

    tab.sidebar.stop_button.click()

    assert submitted == [StopModel()]


def test_the_predict_switch_sends_set_predict_always(
    tab: ClassifyTab, recording: Recording, model_file: Path, submitted: list
) -> None:
    tab.update_snapshot(snapshots(recording, model_file)["running"])
    switch = tab.sidebar.predict_switch
    assert switch.isVisibleTo(tab) and switch.selected_index == 0

    switch.button(1).click()
    switch.button(0).click()

    assert submitted == [SetPredictAlways(True), SetPredictAlways(False)]


@pytest.mark.parametrize("width", [400, 1400])
def test_the_strip_paints_at_any_width(
    qtbot: QtBot, themed: QApplication, recording: Recording, model_file: Path, width: int
) -> None:
    view = classify_view(snapshots(recording, model_file)["running"]).strip
    strip = ClassStrip()
    qtbot.addWidget(strip)

    strip.update_view(view)
    strip.resize(width, strip.height())

    assert not strip.grab().isNull()
    assert strip.height() == 120
